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

## TODO: Handle Write CRC Without Requiring Transfer-Complete Status

Zelda save failures in Mesen2 point at write-block finalization. In
`EndOfBlkWriteImpl`, the BIOS currently sets `$4025.4` for CRC output and then
calls `XferByteImpl` twice for the two CRC bytes. Nestopia exposes transfer
completion for that phase; Mesen2 writes CRC data internally but does not expose
a CPU-visible transfer-complete signal while CRC control is set.

The long-term implementation should model CRC output as a drive-side phase
rather than as two ordinary CPU data bytes when that is compatible with nesdev
and Nestopia behavior.

Planned direction:

1. Add focused tests for `EndOfBlkWriteImpl` that distinguish normal data-byte
   writes from CRC-output finalization.
2. Investigate a two-byte-period wait after setting `$4025.4`, followed by
   clearing `$4025.4` and checking `XferDoneImpl`, without requiring
   `$4030` transfer-complete status for those two CRC bytes.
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
