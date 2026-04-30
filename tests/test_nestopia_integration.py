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

    def test_gitmodules_declares_nesert_golfing_fds_submodule(self):
        gitmodules = (ROOT / ".gitmodules").read_text()

        self.assertIn('[submodule "third_party/nesertgolfing"]', gitmodules)
        self.assertIn("path = third_party/nesertgolfing", gitmodules)
        self.assertIn("url = https://github.com/bbbradsmith/NESertGolfing", gitmodules)
        self.assertIn("branch = fds", gitmodules)

    def test_flake_exposes_nestopia_builds(self):
        flake = (ROOT / "flake.nix").read_text()

        self.assertRegex(flake, r"\bnestopia\s*=")
        self.assertRegex(flake, r"\bnestopiaWithFreeDiskSysRom\s*=")
        self.assertRegex(flake, r"\bdebugNestopiaFdsRom\s*=")
        self.assertIn("self.submodules = true;", flake)
        self.assertIn("third_party/nestopia", flake)
        self.assertIn("patches/nestopia-auto-exit.patch", flake)

    def test_flake_exposes_nesert_golfing_fds_builds(self):
        flake = (ROOT / "flake.nix").read_text()

        self.assertRegex(flake, r"\bnesertGolfingFds\s*=")
        self.assertRegex(flake, r"\bsmokeTestNesertGolfingFds\s*=")
        self.assertIn("self.submodules = true;", flake)
        self.assertIn("third_party/nesertgolfing", flake)

    def test_third_party_notice_covers_nesert_golfing_fds(self):
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text()

        self.assertIn("NESert Golfing FDS", notices)
        self.assertIn("Brad Smith", notices)
        self.assertIn("CC BY 4.0", notices)
        self.assertIn("third_party/nesertgolfing", notices)

    def test_readme_documents_submodule_build_and_verification(self):
        readme = (ROOT / "README.md").read_text()

        self.assertIn("git submodule update --init --recursive", readme)
        self.assertIn("nix build .#nestopiaWithFreeDiskSysRom", readme)
        self.assertIn("nix run .#verifyNestopiaFdsBios", readme)
        self.assertIn("nix run .#debugNestopiaFdsRom -- /absolute/path/to/game.fds", readme)

    def test_readme_documents_nesert_golfing_fds_smoke_flow(self):
        readme = (ROOT / "README.md").read_text()

        self.assertIn("nix build .#nesertGolfingFds", readme)
        self.assertIn("nix run .#smokeTestNesertGolfingFds", readme)
        self.assertIn("NESTOPIA_SMOKE_FRAMES", readme)
        self.assertIn("third_party/nesertgolfing", readme)

    def test_smoke_test_timeout_does_not_require_closing_gui_window(self):
        flake = (ROOT / "flake.nix").read_text()
        patch = ROOT / "patches" / "nestopia-auto-exit.patch"

        self.assertIn("timeout --kill-after=2s", flake)
        self.assertNotIn("timeout --foreground", flake)
        self.assertIn('"$run_rc" -eq 137', flake)
        self.assertIn("NESTOPIA_QUIT_AFTER_FRAMES", flake)
        self.assertTrue(patch.exists())
        self.assertIn("NESTOPIA_STATE", patch.read_text())

    def test_smoke_test_defaults_to_timeout_window_instead_of_frame_exit(self):
        flake = (ROOT / "flake.nix").read_text()

        self.assertIn('smoke_frames="\'\'${NESTOPIA_SMOKE_FRAMES:-}"', flake)
        self.assertIn('echo "Frames: \'\'${smoke_frames:-disabled}"', flake)
        self.assertIn('if [[ -n "$smoke_frames" ]]; then', flake)
        self.assertIn('NESTOPIA_QUIT_AFTER_FRAMES="$smoke_frames"', flake)


if __name__ == "__main__":
    unittest.main()
