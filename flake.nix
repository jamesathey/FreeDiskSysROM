{
  description = "Development environment for FreeDiskSysROM";

  inputs = {
    self.submodules = true;
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs =
    { self, nixpkgs }:
    let
      version = builtins.replaceStrings [ "\n" "\r" ] [ "" "" ] (builtins.readFile ./VERSION);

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
          inherit version;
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

      nesertGolfingSrc = builtins.path {
        path = ./third_party/nesertgolfing;
        name = "nesertgolfing-src";
      };

      nesertGolfingFdsFor =
        pkgs:
        pkgs.stdenvNoCC.mkDerivation {
          pname = "nesert-golfing-fds";
          version = "fds-unstable";
          src = nesertGolfingSrc;

          nativeBuildInputs = [ pkgs.cc65 ];

          buildPhase = ''
            runHook preBuild
            rm -f temp/*.s temp/*.o temp/dgolf.fds temp/dgolf.dbg temp/dgolf.map
            cc65 -o temp/dgolf.c.s -O -T -g dgolf.c
            ca65 -o temp/dgolf.c.o -g temp/dgolf.c.s
            ca65 -o temp/dgolf.o -g dgolf.s
            ca65 -o temp/blend.o -g blend.s
            ld65 -o temp/dgolf.fds -m temp/dgolf.map --dbgfile temp/dgolf.dbg -C dgolf.cfg \
              temp/blend.o temp/dgolf.o temp/dgolf.c.o temp/runtime.lib
            runHook postBuild
          '';

          installPhase = ''
            runHook preInstall
            install -Dm644 temp/dgolf.fds "$out/share/nesertgolfing/dgolf.fds"
            install -Dm644 temp/dgolf.dbg "$out/share/nesertgolfing/dgolf.dbg"
            install -Dm644 temp/dgolf.map "$out/share/nesertgolfing/dgolf.map"
            install -Dm644 readme.md "$out/share/doc/nesertgolfing/readme.md"
            runHook postInstall
          '';

          meta = {
            description = "NESert Golfing FDS homebrew test ROM";
            homepage = "https://github.com/bbbradsmith/NESertGolfing/tree/fds";
            license = pkgs.lib.licenses."cc-by-40";
            platforms = pkgs.lib.platforms.unix;
          };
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

          patches = [ ./patches/nestopia-auto-exit.patch ];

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

      smokeTestNesertGolfingFdsFor =
        pkgs:
        let
          nestopiaWithFreeDiskSysRom = nestopiaWithFreeDiskSysRomFor pkgs;
          nesertGolfingFds = nesertGolfingFdsFor pkgs;
        in
        pkgs.writeShellApplication {
          name = "smokeTestNesertGolfingFds";
          runtimeInputs = [
            pkgs.coreutils
            pkgs.gnugrep
            nestopiaWithFreeDiskSysRom
            nesertGolfingFds
          ];
          text = ''
            if [[ $# -ne 0 ]]; then
              echo "Usage: smokeTestNesertGolfingFds" >&2
              exit 1
            fi

            smoke_seconds="''${NESTOPIA_SMOKE_SECONDS:-8}"
            smoke_frames="''${NESTOPIA_SMOKE_FRAMES:-}"
            rom_path="${nesertGolfingFds}/share/nesertgolfing/dgolf.fds"
            bios_path="${nestopiaWithFreeDiskSysRom}/share/nestopia/bios/disksys.rom"
            log_file="$(mktemp)"

            trap 'rm -f "$log_file"' EXIT

            echo "ROM: $rom_path"
            echo "BIOS: $bios_path"
            echo "Timeout: $smoke_seconds s"
            echo "Frames: ''${smoke_frames:-disabled}"

            set +e
            if [[ -n "$smoke_frames" ]]; then
              timeout --kill-after=2s "$smoke_seconds"s \
                env NESTOPIA_QUIT_AFTER_FRAMES="$smoke_frames" \
                ${nestopiaWithFreeDiskSysRom}/bin/nestopia "$rom_path" >"$log_file" 2>&1
            else
              timeout --kill-after=2s "$smoke_seconds"s \
                ${nestopiaWithFreeDiskSysRom}/bin/nestopia "$rom_path" >"$log_file" 2>&1
            fi
            run_rc=$?
            set -e

            cat "$log_file"

            if grep -q 'Cpu: Jammed' "$log_file"; then
              echo "NESert Golfing FDS triggered a CPU jam under FreeDiskSysROM." >&2
              exit 1
            fi

            if [[ "$run_rc" -eq 124 || "$run_rc" -eq 137 ]]; then
              echo "No CPU jam observed within $smoke_seconds s."
              exit 0
            fi

            if [[ "$run_rc" -eq 0 ]]; then
              echo "Nestopia exited without a CPU jam."
              exit 0
            fi

            echo "Nestopia exited unexpectedly with status $run_rc" >&2
            exit "$run_rc"
          '';
        };
    in
    {
      packages = forAllSystems (
        pkgs:
        let
          asm6f = asm6fFor pkgs;
          freeDiskSysRom = freeDiskSysRomFor pkgs;
          nesertGolfingFds = nesertGolfingFdsFor pkgs;
          nestopia = nestopiaFor pkgs;
          nestopiaWithFreeDiskSysRom = nestopiaWithFreeDiskSysRomFor pkgs;
          debugNestopiaFdsRom = debugNestopiaFdsRomFor pkgs;
          smokeTestNesertGolfingFds = smokeTestNesertGolfingFdsFor pkgs;
          verifyNestopiaFdsBios = verifyNestopiaFdsBiosFor pkgs;
        in
        {
          inherit asm6f;
          inherit
            debugNestopiaFdsRom
            freeDiskSysRom
            nesertGolfingFds
            nestopia
            nestopiaWithFreeDiskSysRom
            smokeTestNesertGolfingFds
            verifyNestopiaFdsBios
            ;

          default = freeDiskSysRom;
        }
      );

      checks = forAllSystems (
        pkgs:
        let
          asm6f = asm6fFor pkgs;
          nesertGolfingFds = nesertGolfingFdsFor pkgs;
          python = pythonFor pkgs;
          verifyNestopiaFdsBios = verifyNestopiaFdsBiosFor pkgs;
        in
        {
          default = pkgs.stdenvNoCC.mkDerivation {
            pname = "freedisksysrom-tests";
            inherit version;
            src = self;

            nativeBuildInputs = [
              asm6f
              pkgs.git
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

          inherit nesertGolfingFds;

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
              pkgs.cc65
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
              pkgs.zip
              python
            ];

            shellHook = ''
              echo "FreeDiskSysROM dev shell"
              echo "Build BIOS: nix build path:$PWD#freeDiskSysRom"
              echo "Build ROM manually: (cd src && asm6f freedisksys.asm)"
              echo "Build NESert Golfing FDS: nix build path:$PWD#nesertGolfingFds"
              echo "Build Nestopia: nix build path:$PWD#nestopiaWithFreeDiskSysRom"
              echo "Run debug ROM flow: nix run path:$PWD#debugNestopiaFdsRom -- /absolute/path/to/game.fds"
              echo "Run NESert Golfing FDS smoke test: nix run path:$PWD#smokeTestNesertGolfingFds"
              echo "Verify Nestopia BIOS wiring: nix run path:$PWD#verifyNestopiaFdsBios"
              echo "API report: ./apireport.py"
            '';
          };
        }
      );
    };
}
