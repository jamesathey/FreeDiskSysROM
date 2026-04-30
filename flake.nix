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

      forAllSystems = f:
        nixpkgs.lib.genAttrs systems (
          system:
          f (import nixpkgs {
            inherit system;
          })
        );

      asm6fFor = pkgs:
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

      pythonFor = pkgs:
        pkgs.python3.withPackages (ps: [
          ps.py65
        ]);
    in
    {
      packages = forAllSystems (
        pkgs:
        let
          asm6f = asm6fFor pkgs;
        in
        {
          inherit asm6f;

          default = pkgs.stdenvNoCC.mkDerivation {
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
        }
      );

      checks = forAllSystems (
        pkgs:
        let
          asm6f = asm6fFor pkgs;
          python = pythonFor pkgs;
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
              pkgs.gnumake
              python
            ];

            shellHook = ''
              echo "FreeDiskSysROM dev shell"
              echo "Build ROM: (cd src && asm6f freedisksys.asm)"
              echo "API report: ./apireport.py"
            '';
          };
        }
      );
    };
}
