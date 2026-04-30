import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class NestopiaIntegrationTests(unittest.TestCase):
    def test_gitmodules_declares_nestopia_submodule(self):
        gitmodules = (ROOT / ".gitmodules").read_text()

        self.assertIn('[submodule "third_party/nestopia"]', gitmodules)
        self.assertIn("path = third_party/nestopia", gitmodules)
        self.assertIn("url = https://github.com/0ldsk00l/nestopia", gitmodules)

    def test_flake_exposes_nestopia_builds(self):
        flake = (ROOT / "flake.nix").read_text()

        self.assertRegex(flake, r"\bnestopia\s*=")
        self.assertRegex(flake, r"\bnestopiaWithFreeDiskSysRom\s*=")
        self.assertRegex(flake, r"\bdebugNestopiaFdsRom\s*=")
        self.assertIn("third_party/nestopia", flake)

    def test_readme_documents_submodule_build_and_verification(self):
        readme = (ROOT / "README.md").read_text()

        self.assertIn("git submodule update --init --recursive", readme)
        self.assertIn("nix build .#nestopiaWithFreeDiskSysRom", readme)
        self.assertIn("nix run .#verifyNestopiaFdsBios", readme)
        self.assertIn("nix run .#debugNestopiaFdsRom -- /absolute/path/to/game.fds", readme)


if __name__ == "__main__":
    unittest.main()
