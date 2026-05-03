# Compatibility TODO

This project keeps nesdev and independent hardware research as the
compatibility reference. Emulator behavior is useful only as an execution
target and as evidence of practical compatibility gaps. Do not inspect,
disassemble, diff, checksum-match, trace, or otherwise use proprietary FDS BIOS
binaries or disassemblies to resolve these TODOs.

## Current Target Policy

- Primary execution target: Nestopia, as packaged by this repository.
- Secondary diagnostic target: Mesen2.
- Specification reference: nesdev documentation and independently written
  hardware notes.

Nestopia currently runs the bundled FreeDiskSysROM BIOS through boot and save
flows that Mesen2 does not. Mesen2 should not be treated as the primary
compatibility oracle until its FDS core differences are understood against
nesdev and independent hardware notes.

## TODO: Avoid Polling Transfer-Bit Layout Directly

`XferByteImpl` currently accepts both `$4030.7` and `$4030.1` as byte-transfer
ready signals. `$4030.7` matches current nesdev hardware research, while
`$4030.1` is needed for compatibility with Nestopia/Mesen-style legacy FDS
models.

This is a pragmatic compatibility alias, not a hardware conclusion. A better
long-term implementation should avoid depending on this bit-layout difference
for normal transfers.

nesdev findings:

- `Family Computer Disk System` documents `$4025.7` as byte-transfer IRQ enable
  and `$4030.7` as the byte-transfer flag. The flag is reset when `$4024`,
  `$4031`, or `$4030` is serviced, and reading `$4030` acknowledges timer and
  disk IRQs.
- `Programming the FDS` documents `$4030.1` as the DRAM refresh watchdog IRQ,
  not the byte-transfer flag. Treating D1 as transfer-ready is therefore only a
  legacy-emulator compatibility alias.
- `FDS BIOS` documents that disk API callers should disable non-disk IRQ
  sources and should also disable NMIs, for example by calling `VINTWait`, to
  avoid races during disk access. It also documents that the BIOS preserves
  `$0101` on entry/exit of the high-level disk routines.
- The `FDS emulation attempt and questions` forum thread documents that disk
  position advances even when disk IRQs are disabled, and that the bytes usually
  consumed with disk IRQ disabled are CRC, gaps, and the one-bit block start.

Planned direction:

1. Rework normal `XferByte`/`Xfer1stByte` transfers around the existing disk
   IRQ path in `src/irq.asm`.
2. Let the disk IRQ handler perform the `$4024` write and `$4031` read, then
   return to the caller by stack manipulation as the public API already
   documents.
3. Keep `$4032.0` and `$4032.1` polling only for disk-missing and not-ready
   failure detection while waiting for an IRQ.
4. Preserve the current `$4030.7 | $4030.1` polling path until the IRQ-driven
   replacement has tests and emulator smoke coverage.

Acceptance criteria:

- Unit tests cover read and write transfers through the IRQ-driven path.
- Existing API entry addresses remain fixed.
- Nestopia smoke tests still boot and save.
- The implementation no longer needs to choose between `$4030.7` and `$4030.1`
  during ordinary byte transfers.

## Implemented: Handle Write CRC Without Requiring Transfer-Complete Status

Zelda save failures in Mesen2 point at write-block finalization. In
`EndOfBlkWriteImpl`, the BIOS previously set `$4025.4` for CRC output and then
called `XferByteImpl` twice for the two CRC bytes. Nestopia exposes transfer
completion for that phase; Mesen2 writes CRC data internally but does not expose
a CPU-visible transfer-complete signal while CRC control is set.

The long-term implementation should model CRC output as a drive-side phase
rather than as two ordinary CPU data bytes when that is compatible with nesdev
and Nestopia behavior.

nesdev findings:

- `Family Computer Disk System` documents `$4025.4` as CRC transfer control and
  `$4025.6` as CRC enable/reset. Disabling CRC resets its state; the BIOS
  disables CRC between file blocks and enables it before each block.
- The `FDS emulation attempt and questions` forum thread describes `$4025.4`
  during reads as verifying the two CRC bytes, and during writes as causing the
  CRC accumulator contents to be written to disk. It also warns that after CRC
  has been read/written, the adapter continues transferring data bytes even
  inside the gap.
- The `FDS disk format` page documents that CRCs are physically stored after
  each block but omitted from common `.FDS` images, and that the RAM adapter,
  not 6502 software, calculates/verifies CRC.

Implemented direction:

1. Focused tests for `EndOfBlkWriteImpl` distinguish normal data-byte writes
   from CRC-output finalization.
2. Write finalization waits two byte periods after setting `$4025.4`, then
   clears `$4025.4` and checks `XferDoneImpl`, without requiring `$4030`
   transfer-complete status for those two CRC bytes.
3. Keep behavior documented as an emulator compatibility workaround unless
   independent hardware notes confirm the exact CPU-visible CRC timing.

Acceptance criteria:

- Nestopia write/save behavior remains working.
- Read-side CRC/error tests continue to pass.
- Mesen2 no longer reaches `ERR 30` solely because CRC-output transfer-complete
  status is not exposed.

## TODO: Track Mesen2 FDS Read-Side Divergence Separately

Zelda read-side behavior in Mesen2 differs from Nestopia around side-switch
and block/gap/CRC handling. Treat that as separate from FreeDiskSysROM's write
CRC issue unless an independently documented compatibility reason points back
to this implementation.

Do not bend FreeDiskSysROM behavior around this until there is an independently
documented compatibility reason. Track it as an emulator-core issue or as a
separate diagnostic fixture.

Acceptance criteria:

- Any FreeDiskSysROM change motivated by Mesen2 read-side behavior must also be
  defensible from nesdev or independent hardware notes.
- Nestopia behavior must not regress to match Mesen2-only failures.

## Research Note: Doki Doki Panic Hidden Files

Public nesdev material documents the relevant Doki Doki Panic compatibility
facts:

- `FDS disk format` documents hidden files: files can exist after the block-2
  file count, and games may use a custom loader that hard-codes a larger file
  count to read them.
- The `Copy protection methods on FDS disks` forum thread names `Yume Koujou
  Doki Doki Panic` as a hidden-file user and says proper disk parsing should
  check for valid block-3/block-4 pairs beyond the block-2 count.
- A public nesdev discussion of Yume Kojo Doki Doki Panic compatibility
  describes the side-B file count as short by one file and says the earlier
  loader supplies the larger count explicitly. Its load lists include the
  hidden file and treat loading one fewer file as the copy-protection failure
  path.

Compatibility implication:

- `FileMatchTest`, `LoadData`, `CheckBlockType`, `EndOfBlockRead`, and the IRQ
  acknowledge behavior must remain usable as low-level building blocks outside
  the high-level `LoadFiles` wrapper. Games can and do bypass block-2 file
  count semantics.
- High-level `LoadFiles` preserves block-2 count semantics for boot lists, but
  explicit file-ID lists may continue scanning valid block-3/block-4 pairs past
  the reported count until all requested IDs are found or the physical stream
  ends. This is an implementation compatibility assumption derived from public
  hidden-file reports rather than direct BIOS evidence.
- Explicit file-ID tracking treats list entries as individually satisfiable
  requests. A matching physical file marks one still-unloaded matching list
  entry, so duplicate requested IDs do not make hidden-file scanning terminate
  early. Matching physical files still load whenever their ID appears in the
  request list. The mark array is sized to the explicit request list rather
  than a fixed 20 bytes. Public API docs allow shorter `$FF`-terminated lists,
  and the stack-page vector controls make unnecessary stack writes
  compatibility-sensitive.
- Doki compatibility still primarily comes from preserving the low-level
  building blocks that a custom loader can combine with an explicit count
  including hidden files.
- A custom loader may call `XferDone` after consuming its explicit file count.
  If the head has naturally reached end-of-side by then, `$4030.6` must not be
  turned into `ERR 28`; premature EOF is handled while bytes are still being
  read, not by the final cleanup call.

## Research Note: Doki Doki Panic Side-B Stream Timing

The side-B failure is not just a hidden-file-count issue. Public hardware notes
and open emulator implementations both point at the same timing constraint:
once the disk motor is running and the drive is scanning, CPU-side waiting can
let the stream advance past the next block boundary.

Direct public evidence:

- `Family Computer Disk System` describes the drive as a Quick Disk-style
  serial medium with no random access and no intelligent tracking. Data is read
  by spinning the disk and waiting until the desired file passes under the
  head; a full side takes about seven seconds.
- `Family Computer Disk System` documents `$4030.7` as the byte-transfer flag,
  set every 8 transferred bits and cleared by servicing `$4024`, `$4031`, or
  `$4030`. It also documents `$4025.7` as the disk IRQ enable for those byte
  transfers. Servicing status/data acknowledges IRQs; it is not documented as a
  way to stop disk motion.
- The `FDS emulation attempt and questions` thread states that disk reading
  position advances even when disk IRQs are disabled. The bytes normally
  crossed during that disabled interval are CRC bytes, gap bytes, and the
  one-bit block-start mark.
- The same thread gives typical byte timing around 149 CPU cycles, describes
  gap-end detection via a single one bit, and notes that after CRC handling the
  adapter continues transferring bytes even inside the gap.
- `FDS disk format` documents physical gaps and CRCs that are absent from
  common `.FDS` images. Emulators therefore have to reconstruct timing-visible
  gap/CRC phases around the 65500-byte archival image.
- `FDS BIOS` recommends that programs disable NMIs before disk access, for
  example by calling `VINTWait`, to avoid races during disk accesses. This is
  guidance for callers around a disk transaction, not proof that every
  low-level data transfer routine can safely add an extra VBlank wait before
  returning to a custom loader.

Open emulator implementation evidence:

- Nestopia models FDS as an M2-clocked unit. `Timer::M2::Update()` catches the
  FDS unit up to the current CPU cycle count; FDS register handlers call
  `Update()` before acting on `$4024`, `$4025`, `$4030`, `$4031`, and `$4032`.
  `Fds::Unit::Drive::Advance()` advances the head and disk data position before
  deciding whether a disk IRQ should be generated. The IRQ enable bit controls
  signalling, not stream movement.
- Nestopia's drive model gives the initial gap, inter-block gap, byte period,
  motor delay, and rewind delay explicit timing constants, and it infers the
  next block length from block type 1/2/3/4 as the stream passes through the
  reconstructed side.
- Mesen2 models FDS in `Fds::ProcessCpuClock()`: every CPU clock it advances
  delay counters; when the byte delay reaches zero, it reads or writes the
  current disk byte, updates CRC/gap state, optionally sets transfer-complete
  and IRQ status, then increments `_diskPosition`. Reads from `$4030` or `$4031`
  clear transfer/IRQ state; they do not rewind or pause `_diskPosition`.
- Mesen2's `FdsLoader::AddGaps()` reconstructs a 28300-bit initial gap, a
  976-bit inter-block gap, and CRC bytes around ordinary `.FDS` block data.
- puNES uses an every-cycle FDS hook and a `cycles_8bit_delay` derived from a
  96400 bit/s disk rate, with comments citing roughly 147-150 CPU cycles per
  byte. Its scan loop reads `data[disk_position]`, sets transfer/IRQ state when
  appropriate, increments `disk_position`, and reloads the byte delay.
- FCEUX is less useful as a timing oracle because its current FDS core is a
  block-oriented compatibility model: `$4031` reads advance an abstract
  block-relative address and `$4025` transitions between block phases. Treat it
  as corroborating block/file semantics, not as evidence against the
  cycle-driven stream model used by Nestopia, Mesen2, and puNES.

Compatibility implication:

- A public low-level VRAM `LoadData`/`ReadData` path must not add a VBlank wait
  after consuming a disk data block if the caller may immediately continue
  scanning the next block header. One NTSC frame is long enough for the
  emulated drive to advance by hundreds of disk bytes, easily past CRC/gap and
  into or beyond the next block.
- The implementation may restore PPUCTRL/PPUSCROLL/PPUMASK state after a VRAM
  disk transfer, but that restoration must be a direct register restore rather
  than a `VINTWait`-style delay. This is an interpretation from public hardware
  notes plus emulator source, and should remain documented as such.
- The public Doki side-B reports describe a custom loader continuing across
  consecutive block-3/block-4 pairs, including a hidden file. Losing stream
  alignment after a VRAM file turns the next block probe into a premature
  end/misalignment error (`ERR 28`).

## Research Note: Other Reported Title-Specific Disk Behaviors

The Doki Doki Panic case is not the only public report of FDS software relying
on behavior outside the simple high-level `LoadFiles` model. The following list
keeps the same clean-room boundary as the Doki notes: it records public nesdev
and emulator-issue findings only, without using proprietary BIOS binaries or
game binaries as implementation references.

Documented hidden-file users:

- `Tobidase Daisakusen` (`SQF-TDS`) is reported alongside Doki as a hidden-file
  user. The compatibility implication should be the same class as Doki: disk
  parsing and low-level loaders must not assume that block-2 file count is the
  physical end of useful block-3/block-4 pairs.
- Venus Game Converter disks are also reported to expect hidden block-3/block-4
  pairs beyond the block-2 file count. These are hardware/device-format cases,
  not ordinary licensed game loads, but they exercise the same parser rule.
- `Bubble Bobble` and `Patlabor` are weaker candidates. A public nesdev reply
  recalls Side-B failures after CHR edits and suggests a similar file-count
  protection, but the exact disk layouts were not confirmed in that thread.
  FreeDiskSysROM now handles this class generically by letting explicit
  `LoadFiles` requests keep scanning valid hidden file pairs beyond the
  reported count; this remains documented as a compatibility assumption.

Oversized files:

- `Super Lode Runner`, `Super Lode Runner II`, `The Monitor Puzzle: Kinetic
  Connection`, `The Monitor Puzzle: Kinetic Connection Vol. 2`, and `Mahjong
  Kazoku` are reported to have a main first-disk file larger than 32768 bytes.
  Their initial boot load reads a smaller stub, and that stub uses a custom
  loader that skips the excess bytes before loading the part that fits.
- For FreeDiskSysROM this is mostly a low-level stream/skip concern. The high
  level BIOS does not need to fit those oversized files in RAM during boot if
  the boot file IDs exclude them, but `SkipData`/`XferByte` behavior must remain
  correct for large skip counts and end-of-side conditions.

Invalid file sizes or custom block formats:

- `Graphic Editor Hokusai` and `Jingorou` are reported to use fake file
  header/data blocks with actual data much larger than the size recorded in the
  file header. Public reports describe custom/interleaved/encrypted formats
  loaded by an initial stub.
- Front Fareast Magic Card bootleg disks are reported to use deliberately wrong
  file sizes after a device header, and some Magic Card formats use block type
  5 for trainer data. These require the middleman device or replacement BIOS
  semantics, so they are mainly out-of-scope for a normal FDS BIOS replacement.
- `Quick Hunter` is reported to load an encrypted main program from block type
  0 through low-level disk I/O routines; common dumps may omit the required
  block-type byte. A strict `CheckBlockType`-only file loader is not sufficient
  for this software's own loader, but the public low-level transfer primitives
  still need to be usable.

IRQ-stream users and CRC-sensitive candidates:

- `Kosodate Gokko` is reported to load its main program data from after the last
  real file without file block indicators, using the BIOS disk IRQ handler. A
  public puNES issue gives the concrete failure mode: missing this stream makes
  the software enter its copy-protection minigame path.
- `Tonkachi Editor` has a tentative public report that one file block may expect
  an incorrect CRC, but later discussion says no disk is currently known to rely
  on a bad CRC. Treat this as a watch item, not as a compatibility requirement.
- Hacker International-related software is reported to include copier checks
  around licensee code 0, and some later software uses an oversized-file
  strategy similar to licensed titles.

Non-BIOS environment requirements:

- Some FDS disks and tools rely on arbitrary disk swaps, extra peripherals, or
  middleman devices rather than just BIOS behavior. Public examples include
  Disk BASIC tools, Sunsoft development disks, Tonkachi Editor, disk copiers,
  FDS file listers, Famicom 3D System titles such as `Falsion` and `Famicom
  Grand Prix II: 3D Hot Rally`, `Putt Putt Golf` with HORI Track, `Doremikko`
  keyboard software, Game Doctor disks, and Souseiki Fammy/ROM-QD disks.
  These should be tracked separately from FreeDiskSysROM's BIOS API behavior.

Compatibility implication:

- The Doki fix generalizes to the confirmed hidden-file class: preserve the
  distinction between boot-list `LoadFiles` count semantics, explicit-list
  hidden-file scanning, and low-level stream primitives that custom loaders can
  combine with explicit counts.
- The next likely FreeDiskSysROM-specific risk is the documented BIOS IRQ
  handler behavior. `Kosodate Gokko` is the clearest public title/tool report
  that exercises disk data through IRQ handling rather than the polling path.
- Oversized/custom-format disks mostly stress `SkipData`, `XferByte`,
  `XferDone`, error propagation, and the ability of custom game code to keep
  scanning the physical stream. They do not imply that `LoadFiles` should accept
  non-standard block types or ignore file header sizes.
- Device-specific formats and arbitrary disk-swap requirements should not drive
  BIOS changes unless a normal FDS BIOS API behavior can be isolated from the
  external hardware requirement.

## Sources

- https://www.nesdev.org/wiki/FDS_BIOS
- https://www.nesdev.org/wiki/Family_Computer_Disk_System
- https://www.nesdev.org/wiki/FDS_disk_format
- https://www.nesdev.org/wiki/Game_Doctor/Magic_Card_FDS_Format
- https://www.nesdev.org/wiki/User:TakuikaNinja/Programming_the_FDS
- https://forums.nesdev.org/viewtopic.php?t=8712
- https://forums.nesdev.org/viewtopic.php?t=18777
- https://forums.nesdev.org/viewtopic.php?t=24894
- https://forums.nesdev.org/viewtopic.php?t=25695
- https://forums.nesdev.org/viewtopic.php?t=26187
- https://github.com/punesemu/puNES/issues/396
- https://github.com/0ldsk00l/nestopia/blob/4470a2e99199d8010322eef4bf680fb3760f6eda/source/core/NstFds.cpp
- https://github.com/0ldsk00l/nestopia/blob/4470a2e99199d8010322eef4bf680fb3760f6eda/source/core/NstTimer.hpp
- https://github.com/SourMesen/Mesen2/blob/master/Core/NES/Mappers/FDS/Fds.cpp
- https://github.com/SourMesen/Mesen2/blob/master/Core/NES/Loaders/FdsLoader.cpp
- https://github.com/punesemu/puNES/blob/master/src/core/mappers/mapper_FDS.c
- https://github.com/punesemu/puNES/blob/master/src/core/fds.h
- https://github.com/TASEmulators/fceux/blob/master/src/fds.cpp
