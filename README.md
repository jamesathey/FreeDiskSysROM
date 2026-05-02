# FreeDiskSysROM

This project has one goal - a compatible re-implementation of the Famicom Disk System BIOS under an OSS license. Unlike the Famicom console itself, which has no program ROM built-in, the Famicom Disk System includes an 8 KiB PRG-ROM containing disk I/O routines, VRAM transfer routines, joypad reading code, an animation featuring Mario and Luigi when no disk is present in the drive, and more. The code, data, graphics, music, and animation contained in the original BIOS are copyrighted by Nintendo.

FreeDiskSysROM aims to provide a replacement for the original FDS BIOS that can be freely redistributed and that is capable of running all published FDS software.

# Audience

## Emulators

Famicom and NES emulators historically require a dump of the Famicom Disk System BIOS to be able to emulate FDS titles. Emulators can ship FreeDiskSysROM with their installers instead of requiring end-users to either copy the ROM out of their own FDS hardware or breaking copyright law by downloading a BIOS rip from elsewhere on the Internet.

## Clone hardware

Modern hardware clones of the FDS RAM Adapter or FPGA re-implementations of the entire Famicom Disk System also need a BIOS.

# Status

## APIs

| Address | Name | # of Games | Implemented |
| ------- | ---- | ------- | ----------- |
| $e149 | Delay131 | | :white_check_mark: |
| $e153 | Delayms | | :white_check_mark: |
| $e161 | DisPFObj | | :white_check_mark: |
| $e16b | EnPFObj | | :white_check_mark: |
| $e171 | DisObj | | :white_check_mark: |
| $e178 | EnObj | | :white_check_mark: |
| $e17e | DisPF | | :white_check_mark: |
| $e185 | EnPF | | :white_check_mark: |
| $e18b | NMI | | :white_check_mark: |
| $e1b2 | VINTWait | | :white_check_mark: |
| $e1c7 | IRQ | | :white_check_mark: |
| $e1f8 | LoadFiles | | :white_check_mark: |
| $e237 | AppendFile | | :white_check_mark: |
| $e239 | WriteFile | | :white_check_mark: |
| $e2b7 | CheckFileCount | | :white_check_mark: |
| $e2bb | AdjustFileCount | | :white_check_mark: |
| $e301 | SetFileCount1 | | :white_check_mark: |
| $e305 | SetFileCount | | :white_check_mark: |
| $e32a | GetDiskInfo | | :white_check_mark: |
| $e3da | AddYtoPtr0A | | :white_check_mark: |
| $e3e7 | GetHardCodedPointers | | :white_check_mark: |
| $e3ea | GetHardCodedPointersWriteProtected | | :white_check_mark: |
| $e445 | CheckDiskHeader | | :white_check_mark: |
| $e484 | GetNumFiles | | :white_check_mark: |
| $e492 | SetNumFiles | | :white_check_mark: |
| $e4a0 | FileMatchTest | 0 | :white_check_mark: |
| $e4da | SkipFiles | 0 | :white_check_mark: |
| $e4f9 | LoadData | | :white_check_mark: |
| $e506 | ReadData | | :white_check_mark: |
| $e5b5 | SaveData | | :white_check_mark: |
| $e64d | WaitForDriveReady | | :white_check_mark: |
| $e685 | StopMotor | | :white_check_mark: |
| $e68f | CheckBlockType | | :white_check_mark: |
| $e6b0 | WriteBlockType | | :white_check_mark: |
| $e6e3 | StartXfer | | :white_check_mark: |
| $e706 | EndOfBlockRead | | :white_check_mark: |
| $e729 | EndOfBlkWrite | | :white_check_mark: |
| $e778 | XferDone | | :white_check_mark: |
| $e794 | Xfer1stByte | | :white_check_mark: |
| $e7a3 | XferByte | | :white_check_mark: |
| $e7bb | VRAMStructWrite | | :white_check_mark: |
| $e844 | FetchDirectPtr | | :white_check_mark: |
| $e86a | WriteVRAMBuffers | | :white_check_mark: |
| $e8b3 | ReadIndividualVRAMBytes | | :white_check_mark: |
| $e8d2 | PrepareVRAMString | | :white_check_mark: |
| $e8e1 | PrepareVRAMStrings | | :white_check_mark: |
| $e94f | GetVRAMBufferByte | | :white_check_mark: |
| $e97d | Pixel2NamConv | | :white_check_mark: |
| $e997 | Nam2PixelConv | | :white_check_mark: |
| $e9b1 | Random | | :white_check_mark: |
| $e9c8 | SpriteDMA | | :white_check_mark: |
| $e9d3 | CounterLogic | | :white_check_mark: |
| $e9eb | ReadPads | | :white_check_mark: |
| $ea1a | ReadDownPads | | :white_check_mark: |
| $ea1f | ReadOrDownPads | | :white_check_mark: |
| $ea36 | ReadDownVerifyPads | | :white_check_mark: |
| $ea4c | ReadOrDownVerifyPads | | :white_check_mark: |
| $ea68 | ReadDownExpPads | | :white_check_mark: |
| $ea84 | VRAMFill | | :white_check_mark: |
| $ead2 | MemFill | | :white_check_mark: |
| $eaea | SetScroll | | :white_check_mark: |
| $eafd | JumpEngine | | :white_check_mark: |
| $eb13 | ReadKeyboard | 0 | :white_check_mark: |
| $ebaf | LoadTileset | | :white_check_mark: |
| $ec22 | UploadObject | | :white_check_mark: |
| $ee17 | StartMotor | | :white_check_mark: |

## Initialization

On cold boot, the replacement reset handler initializes the CPU/PPU-facing BIOS
state, loads boot files from disk 0 side 0 using a wildcard Disk ID, marks the
game reset vector as ready, and jumps through `$DFFC`. Soft reset jumps through
`$DFFC` when `$0102` is `$35` and `$0103` is `$53` or `$AC`.

The original BIOS approval-screen data is not included. This project keeps a
clean-room boundary and does not copy proprietary BIOS text, graphics, music,
animation, or byte sequences.

## Compatibility Target

The compatibility reference is nesdev and independently written hardware
documentation. For practical execution testing, this repository currently treats
the bundled Nestopia build as the primary emulator target.

Mesen2 is useful as a secondary diagnostic target, but it currently has known
FDS behavior differences around disk transfer status, write CRC finalization,
and some side-switch/read synchronization cases. Changes that only satisfy
Mesen2 should not override nesdev-backed behavior or regress Nestopia unless the
behavior is also supported by independent documentation.

Open compatibility work is tracked in
[`COMPATIBILITY_TODO.md`](COMPATIBILITY_TODO.md).

# Building

To build the standalone BIOS artifact with Nix:

```sh
nix build .#freeDiskSysRom
```

The BIOS is written to:

```sh
./result/share/freedisksysrom/freedisksys.bin
```

`freeDiskSysRom` is also the default flake package, so `nix build .` builds the
same artifact. If you are iterating on local uncommitted changes, use the
working tree path form:

```sh
nix build path:$PWD#freeDiskSysRom
```

To build, use [asm6f](https://github.com/freem/asm6f).

```sh
cd src
asm6f freedisksys.asm
```

The `-l` flag is very useful for development - it shows the addresses assigned
to each instruction, so you can easily see how much room remains for a given
subroutine.

## Release Automation

The current project version is tracked in [`VERSION`](VERSION), currently
`1.0.0`.

CI runs unit tests, builds the BIOS ROM, and creates a preview of the release
assets. Releases are intentionally manual: use the `Release` GitHub Actions
workflow from the `master` branch and provide the desired tag, for example
`v1.0.0`. The workflow refuses to run from other branches and creates a GitHub
Release with the generated ROM assets attached.

Release assets can also be built locally:

```sh
nix develop path:$PWD --command bash scripts/build-release-assets.sh v1.0.0
```

The generated `dist/` directory contains raw `freedisksysrom-vX.Y.Z.bin` and
`disksys-vX.Y.Z.rom` files, zip/tar archives with documentation and license
files, and `SHA256SUMS`.

## Nestopia on macOS

This repository vendors [Nestopia](https://github.com/0ldsk00l/nestopia) as a
git submodule under `third_party/nestopia`, pinned to the upstream `1.53.2`
release commit. The Nix packaging builds Nestopia against `fltk_1_4` on macOS
and bundles `freedisksys.bin` as `disksys.rom` for FDS loading.

Upstream Nestopia does not hard-reject unknown FDS BIOS hashes. Its core only
logs that the BIOS is unknown. The local Nix build keeps that permissive
behavior, rewrites the log message to reflect that custom BIOSes are expected,
and patches the FLTK frontend to honor `NESTOPIA_FDS_BIOS` and
`NESTOPIA_FDS_BIOS_DIR` before falling back to the default `disksys.rom`
location.

Initialize the vendored emulator source first:

```sh
git submodule update --init --recursive
```

Build the bundled macOS-ready Nestopia package:

```sh
nix build .#nestopiaWithFreeDiskSysRom
./result/bin/nestopia /path/to/game.fds
```

If you are iterating on local uncommitted changes, use the working tree path
form so Nix evaluates the current checkout directly:

```sh
nix build path:$PWD#nestopiaWithFreeDiskSysRom
./result/bin/nestopia /path/to/game.fds
```

Verify that the wrapped Nestopia binary exposes the bundled FreeDiskSysROM BIOS:

```sh
nix run .#verifyNestopiaFdsBios
```

For worktree-local validation during development, the equivalent command is:

```sh
nix run path:$PWD#verifyNestopiaFdsBios
```

For ROM-by-ROM debugging, use the dedicated runner so the bundled BIOS path is
fixed and the terminal stays attached to Nestopia's logs:

```sh
nix run .#debugNestopiaFdsRom -- /absolute/path/to/game.fds
```

On `CPU Jammed`, the patched Nestopia build prints the jam site to the terminal
as `Cpu: Jammed at PC=$xxxx opcode=$yy`. That gives you the first address to
map back either to the assembled BIOS listing (`src/freedisksys.lst`) or to the
loaded game's own code.

## NESert Golfing FDS Smoke Test

This repository also vendors Brad Smith's `NESert Golfing` FDS branch as the
`third_party/nesertgolfing` git submodule. Upstream publishes that source under
CC BY 4.0, so this repository keeps attribution in `THIRD_PARTY_NOTICES.md`
instead of relicensing the upstream work.

Build the FDS image with the packaged CC65 toolchain:

```sh
nix build .#nesertGolfingFds
```

For worktree-local iteration, use:

```sh
nix build path:$PWD#nesertGolfingFds
```

Run the bundled FDS image under the wrapped Nestopia build for a short smoke
test. The command exits non-zero if Nestopia logs `Cpu: Jammed` while booting
the game:

```sh
nix run .#smokeTestNesertGolfingFds
```

For local iteration, the equivalent command is:

```sh
nix run path:$PWD#smokeTestNesertGolfingFds
```

By default the smoke test leaves Nestopia running until the timeout kills it
after 8 seconds. Override that window with `NESTOPIA_SMOKE_SECONDS`, for
example:

```sh
NESTOPIA_SMOKE_SECONDS=12 nix run .#smokeTestNesertGolfingFds
```

If you want the older frame-limited behavior for quick debugging, set
`NESTOPIA_SMOKE_FRAMES` explicitly:

```sh
NESTOPIA_SMOKE_FRAMES=10 nix run .#smokeTestNesertGolfingFds
```

# Contributing

Rules:

1. Do not even look at a disassembly of the original FDS BIOS.
1. Only contribute code to which you hold the copyright or which is already under a compatible license.

# License

FreeDiskSysROM is licensed under the GNU LGPL v3. The intent in using this license is to allow anyone to replace the 8 KiB official FDS BIOS with FreeDiskSysROM, whether for commerical or non-commercial purposes, so long as the source of FreeDiskSysROM (including any modifications) is made available to the end-user under the same license.

Although the Famicom does not have an OS or any concept of dynamic linking, the FDS BIOS is analogous to a system library in practice. FDS titles, FDS emulators, and FDS clone systems are all permitted to utilize FreeDiskSysROM without regard to or changes to the licenses of their own code.
