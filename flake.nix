{
  description = "Development environment for FreeDiskSysROM";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs =
    { self, nixpkgs }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];

      forAllSystems =
        f:
        nixpkgs.lib.genAttrs systems (
          system:
          f (
            import nixpkgs {
              inherit system;
            }
          )
        );

      asm6fFor =
        pkgs:
        pkgs.stdenv.mkDerivation {
          pname = "asm6f";
          version = "unstable-2026-04-07";

          src = pkgs.fetchFromGitHub {
            owner = "freem";
            repo = "asm6f";
            rev = "fd03633e7bf2612d7485280b291f9089197ae74b";
            hash = "sha256-+/Di0ctewtJEiXyRB9ZN3yxz39qk3lKxb0j+Q6tktBY=";
          };

          installPhase = ''
            runHook preInstall
            install -Dm755 asm6f "$out/bin/asm6f"
            runHook postInstall
          '';

          meta = {
            description = "ASM6-compatible 6502 assembler with FCEUX output support";
            homepage = "https://github.com/freem/asm6f";
            license = pkgs.lib.licenses.gpl3Only;
            mainProgram = "asm6f";
            platforms = pkgs.lib.platforms.unix;
          };
        };

      pythonFor =
        pkgs:
        pkgs.python3.withPackages (ps: [
          ps.py65
        ]);

      freeDiskSysRomFor =
        pkgs:
        let
          asm6f = asm6fFor pkgs;
        in
        pkgs.stdenvNoCC.mkDerivation {
          pname = "freedisksysrom";
          version = "0-unstable";
          src = self;

          nativeBuildInputs = [ asm6f ];

          buildPhase = ''
            runHook preBuild
            ( cd src && asm6f freedisksys.asm )
            runHook postBuild
          '';

          installPhase = ''
            runHook preInstall
            install -Dm644 src/freedisksys.bin "$out/share/freedisksysrom/freedisksys.bin"
            runHook postInstall
          '';
        };

      nestopiaSrc = builtins.path {
        path = ./third_party/nestopia;
        name = "nestopia-src";
      };

      nestopiaFor =
        pkgs:
        pkgs.stdenv.mkDerivation {
          pname = "nestopia";
          version = "1.53.2-freedisksysrom";
          src = nestopiaSrc;

          nativeBuildInputs = [
            pkgs.autoreconfHook
            pkgs.autoconf-archive
            pkgs.pkg-config
          ];

          buildInputs = [
            pkgs.fltk_1_4
            pkgs.libarchive
            pkgs.libepoxy
            pkgs.libsamplerate
            pkgs.SDL2
            pkgs.zlib
          ]
          ++ pkgs.lib.optionals pkgs.stdenv.hostPlatform.isDarwin [
            pkgs.libiconv
          ];

          postPatch = ''
            sed -i 's/\r$//' source/core/NstFds.cpp source/fltkui/jg.cpp

            biosPathReplacement=$'            std::string fdspath{};\n\n            if (const char *bios_path = std::getenv("NESTOPIA_FDS_BIOS"); bios_path && bios_path[0] != \'\\0\') {\n                fdspath = bios_path;\n            }\n            else {\n                const char *bios_dir = std::getenv("NESTOPIA_FDS_BIOS_DIR");\n                fdspath = std::string(\n                    bios_dir && bios_dir[0] != \'\\0\' ? bios_dir : pathinfo.bios\n                ) + "/disksys.rom";\n            }'
            cpuJamReplacement=$'\t\t\t\tstatic char cpuJamContext[64];\n\t\t\t\tstd::snprintf( cpuJamContext, sizeof(cpuJamContext), "Cpu: Jammed at PC=$%04X opcode=$%02X", pc, map.Peek8(pc) );\n\t\t\t\tApi::User::eventCallback( Api::User::EVENT_CPU_JAM, cpuJamContext );'
            jgCpuJamReplacement=$'            if (data) {\n                jg_cb_log(JG_LOG_ERR, "%s\\n", static_cast<const char*>(data));\n                jg_cb_log(JG_LOG_SCR, static_cast<const char*>(data));\n            }\n            else {\n                jg_cb_log(JG_LOG_ERR, "Cpu: Jammed.\\n");\n                jg_cb_log(JG_LOG_SCR, "Cpu: Jammed.");\n            }'

            substituteInPlace source/core/NstCpu.cpp \
              --replace-fail '#include <cstdlib>' $'#include <cstdlib>\n#include <cstdio>' \
              --replace-fail 'Api::User::eventCallback( Api::User::EVENT_CPU_JAM );' "$cpuJamReplacement"

            substituteInPlace source/core/NstFds.cpp \
              --replace-fail 'Log::Flush( "Fds: warning, unknown BIOS ROM!" NST_LINEBREAK );' \
                             'Log::Flush( "Fds: custom BIOS ROM loaded" NST_LINEBREAK );'

            substituteInPlace source/fltkui/jg.cpp \
              --replace-fail '            jg_cb_log(JG_LOG_SCR, "Cpu: Jammed.");' "$jgCpuJamReplacement" \
              --replace-fail '        else { // Load the BIOS from the default path' '        else {' \
              --replace-fail '            // Set up the path to the FDS BIOS' "" \
              --replace-fail '            std::string fdspath = std::string(pathinfo.bios) + "/disksys.rom";' "$biosPathReplacement"
          '';

          doCheck = true;

          checkPhase = ''
            runHook preCheck
            ./nestopia --version | grep -q "Nestopia UE"
            runHook postCheck
          '';

          meta = {
            description = "Nestopia patched to accept a bundled FreeDiskSysROM FDS BIOS path";
            homepage = "https://github.com/0ldsk00l/nestopia";
            license = pkgs.lib.licenses.gpl2Plus;
            mainProgram = "nestopia";
            platforms = pkgs.lib.platforms.unix;
          };
        };

      nestopiaWithFreeDiskSysRomFor =
        pkgs:
        let
          freeDiskSysRom = freeDiskSysRomFor pkgs;
          nestopia = nestopiaFor pkgs;
        in
        pkgs.runCommand "nestopia-with-freedisksysrom-${nestopia.version}"
          {
            nativeBuildInputs = [ pkgs.makeWrapper ];
            meta = nestopia.meta // {
              description = "Nestopia with FreeDiskSysROM bundled as disksys.rom";
              mainProgram = "nestopia";
            };
            passthru = {
              inherit freeDiskSysRom nestopia;
            };
          }
          ''
            mkdir -p "$out"
            cp -a ${nestopia}/. "$out/"
            chmod -R u+w "$out"
            rm -f "$out/bin/nestopia"
            mkdir -p "$out/share/nestopia/bios"
            ln -s ${freeDiskSysRom}/share/freedisksysrom/freedisksys.bin "$out/share/nestopia/bios/disksys.rom"
            makeWrapper ${nestopia}/bin/nestopia "$out/bin/nestopia" \
              --set-default NESTOPIA_FDS_BIOS_DIR "$out/share/nestopia/bios"
          '';

      verifyNestopiaFdsBiosFor =
        pkgs:
        let
          nestopiaWithFreeDiskSysRom = nestopiaWithFreeDiskSysRomFor pkgs;
        in
        pkgs.writeShellApplication {
          name = "verifyNestopiaFdsBios";
          runtimeInputs = [
            pkgs.coreutils
            pkgs.gnugrep
            nestopiaWithFreeDiskSysRom
          ];
          text = ''
            bios_path="${nestopiaWithFreeDiskSysRom}/share/nestopia/bios/disksys.rom"
            wrapper="${nestopiaWithFreeDiskSysRom}/bin/nestopia"

            if [[ ! -f "$bios_path" ]]; then
              echo "Bundled disksys.rom was not created" >&2
              exit 1
            fi

            if ! grep -q 'NESTOPIA_FDS_BIOS_DIR' "$wrapper"; then
              echo "Nestopia wrapper does not export the bundled BIOS path" >&2
              exit 1
            fi

            "$wrapper" --version >/dev/null

            echo "Nestopia wrapper and bundled FreeDiskSysROM BIOS verified."
            echo "BIOS: $bios_path"
          '';
        };

      debugNestopiaFdsRomFor =
        pkgs:
        let
          nestopiaWithFreeDiskSysRom = nestopiaWithFreeDiskSysRomFor pkgs;
        in
        pkgs.writeShellApplication {
          name = "debugNestopiaFdsRom";
          runtimeInputs = [
            pkgs.coreutils
            nestopiaWithFreeDiskSysRom
          ];
          text = ''
            if [[ $# -ne 1 ]]; then
              echo "Usage: debugNestopiaFdsRom /absolute/path/to/game.fds" >&2
              exit 1
            fi

            rom_path="$1"
            bios_path="${nestopiaWithFreeDiskSysRom}/share/nestopia/bios/disksys.rom"

            if [[ ! -f "$rom_path" ]]; then
              echo "ROM not found: $rom_path" >&2
              exit 1
            fi

            echo "ROM: $rom_path"
            echo "BIOS: $bios_path"
            echo "If the emulator jams, inspect the terminal log for the PC/opcode line."

            exec ${nestopiaWithFreeDiskSysRom}/bin/nestopia "$rom_path"
          '';
        };
    in
    {
      packages = forAllSystems (
        pkgs:
        let
          asm6f = asm6fFor pkgs;
          freeDiskSysRom = freeDiskSysRomFor pkgs;
          nestopia = nestopiaFor pkgs;
          nestopiaWithFreeDiskSysRom = nestopiaWithFreeDiskSysRomFor pkgs;
          debugNestopiaFdsRom = debugNestopiaFdsRomFor pkgs;
          verifyNestopiaFdsBios = verifyNestopiaFdsBiosFor pkgs;
        in
        {
          inherit asm6f;
          inherit
            debugNestopiaFdsRom
            freeDiskSysRom
            nestopia
            nestopiaWithFreeDiskSysRom
            verifyNestopiaFdsBios
            ;

          default = freeDiskSysRom;
        }
      );

      checks = forAllSystems (
        pkgs:
        let
          asm6f = asm6fFor pkgs;
          python = pythonFor pkgs;
          verifyNestopiaFdsBios = verifyNestopiaFdsBiosFor pkgs;
        in
        {
          default = pkgs.stdenvNoCC.mkDerivation {
            pname = "freedisksysrom-tests";
            version = "0-unstable";
            src = self;

            nativeBuildInputs = [
              asm6f
              python
            ];

            buildPhase = ''
              runHook preBuild
              python -m unittest discover -s tests
              runHook postBuild
            '';

            installPhase = ''
              runHook preInstall
              touch "$out"
              runHook postInstall
            '';
          };

          verifyNestopiaFdsBios =
            pkgs.runCommand "verify-nestopia-fds-bios"
              {
                nativeBuildInputs = [ verifyNestopiaFdsBios ];
              }
              ''
                verifyNestopiaFdsBios
                touch "$out"
              '';
        }
      );

      devShells = forAllSystems (
        pkgs:
        let
          asm6f = asm6fFor pkgs;
          python = pythonFor pkgs;
        in
        {
          default = pkgs.mkShell {
            packages = [
              asm6f
              pkgs.autoconf
              pkgs.autoconf-archive
              pkgs.automake
              pkgs.fltk_1_4
              pkgs.gnumake
              pkgs.libarchive
              pkgs.libepoxy
              pkgs.libsamplerate
              pkgs.pkg-config
              pkgs.SDL2
              python
            ];

            shellHook = ''
              echo "FreeDiskSysROM dev shell"
              echo "Build ROM: (cd src && asm6f freedisksys.asm)"
              echo "Build Nestopia: nix build path:$PWD#nestopiaWithFreeDiskSysRom"
              echo "Run debug ROM flow: nix run path:$PWD#debugNestopiaFdsRom -- /absolute/path/to/game.fds"
              echo "Verify Nestopia BIOS wiring: nix run path:$PWD#verifyNestopiaFdsBios"
              echo "API report: ./apireport.py"
            '';
          };
        }
      );
    };
}
