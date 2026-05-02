# AGENTS.md

## Development Policy

- Use test-driven development. Start by writing or updating tests that describe
  the expected behavior, confirm they fail for the missing behavior, then
  implement the smallest practical change and verify the tests pass.
- Preserve clean-room implementation boundaries. Use only nesdev analysis
  reports and independently written documentation as compatibility references.
- Use all CLI tools through Nix.
- Temporary tools needed for code analysis may be used through a Nix temporary
  shell.
- Do not inspect, disassemble, diff, checksum, trace, or otherwise use any
  original Famicom Disk System BIOS binary or derivative binary artifact.
- Do not copy code, data, graphics, music, animation, or byte sequences from
  proprietary BIOS images or disassemblies.
- Keep byte sequences in tests synthetic; do not add sequences copied from,
  diffed against, traced from, or otherwise derived from original/proprietary
  FDS BIOS binaries or disassemblies.
- Keep changes narrowly scoped and document any compatibility assumption that
  comes from interpretation rather than direct source evidence.
