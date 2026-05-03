; Private implementations for the disk, keyboard, and object APIs.
; These routines are based on public nesdev behavior descriptions only.

DiskSignature:
	DB $2A,$4E,$49,$4E,$54,$45,$4E,$44,$4F,$2D,$48,$56,$43,$2A

DiskIdErrors:
	DB WRONG_MAKER_ID,WRONG_GAME,WRONG_GAME,WRONG_GAME,WRONG_GAME
	DB WRONG_GAME_VER,WRONG_SIDE_NUM,WRONG_DISK_NUM
	DB WRONG_ADDL_DISK_ID1,WRONG_ADDL_DISK_ID2

MACRO BEGIN_DISK_API
	PHP
	SEI
	LDA IRQ_ACTION
	PHA
	LDA ZP_PPUCTRL
	PHA
	AND #%01111111
	STA PPUCTRL
	STA ZP_PPUCTRL
ENDM

MACRO RESTORE_DISK_API
	PLA
	STA $0F
	PLA
	STA IRQ_ACTION
	LDA $0F
	STA PPUCTRL
	STA ZP_PPUCTRL
	PLP
ENDM

GetHardCodedPointersImpl:
	PHP
	CMP #$FF
	BEQ @twoPointers
	STA $02
	LDA #2
	BNE @fetch
@twoPointers:
	LDA #4
@fetch:
	STA $04
	TSX
	LDA $104,X
	STA $05
	LDY $105,X
	STY $06
	CLC
	ADC $04
	BCC @storeReturn
	INY
@storeReturn:
	STA $104,X
	TYA
	STA $105,X
	LDY #1
	LDA ($05),Y
	STA $00
	INY
	LDA ($05),Y
	STA $01
	LDA $04
	CMP #4
	BNE @checkDisk
	INY
	LDA ($05),Y
	STA $02
	INY
	LDA ($05),Y
	STA $03
@checkDisk:
	LDA DRIVESTATUS
	AND #%00000001
	BNE @diskMissing
	PLP
	BCC @ok
	LDA DRIVESTATUS
	AND #%00000100
	BNE @writeProtected
@ok:
	LDA #OK
	RTS
@diskMissing:
	PLP
	LDA #DISK_NOT_SET
	BNE @errorReturn
@writeProtected:
	LDA #WRITE_PROTECTED
@errorReturn:
	LDY $0E
	TSX
	INX
	INX
	TXS
	RTS

LoadFilesImpl:
	JSR FetchTwoDirectPointers
	BEGIN_DISK_API
	LDY #0
	LDA ($02),Y
	CMP #$FF
	BEQ @markCountReady
@countMarks:
	INY
	CPY #20
	BEQ @markCountReady
	LDA ($02),Y
	CMP #$FF
	BNE @countMarks
@markCountReady:
	TYA
	TAX
	LDA #0
	CPX #0
	BEQ @loadedMarksPushed
@pushLoadedMarks:
	PHA
	DEX
	BNE @pushLoadedMarks
@loadedMarksPushed:
	TYA
	PHA
	LDA #2
	PHA
	LDA $0A
	PHA
	LDA $0B
	PHA
	LDA $02
	PHA
	LDA $03
	PHA
@attempt:
	TSX
	LDY $106,X
	BEQ @loadedMarksCleared
	LDA #0
	TXA
	CLC
	ADC #7
	TAX
	LDA #0
@clearLoadedMarks:
	STA $100,X
	INX
	DEY
	BNE @clearLoadedMarks
@loadedMarksCleared:
	TSX
	LDA $104,X
	STA $0A
	LDA $103,X
	STA $0B
	LDA $102,X
	STA $02
	LDA $101,X
	STA $03
	JSR LoadFilesAttempt
	BEQ LoadFilesFinish
	TSX
	DEC $105,X
	BEQ LoadFilesFinish
	PHA
	JSR StopMotorImpl
	PLA
	JMP @attempt

LoadFilesFinish:
	STA $09
	JSR StopMotorImpl
	TSX
	TXA
	CLC
	ADC $106,X
	CLC
	ADC #6
	TAX
	TXS
	RESTORE_DISK_API
	LDY $0E
	LDA $09
	RTS

LoadFilesAttempt:
	LDA #0
	STA $0E
	JSR PrepareDiskRead
	BNE @error
	LDA $0A
	STA $00
	LDA $0B
	STA $01
	JSR CheckDiskHeaderImpl
	BNE @error
	JSR GetNumFilesImpl
	BNE @error
@loop:
	LDA $06
	BEQ @verify
	LDA #3
	JSR CheckBlockTypeImpl
	BNE @error
	JSR ReadFileHeaderImpl
	BNE @error
	JSR FileMatchLoadImpl
	LDA #4
	JSR CheckBlockTypeImpl
	BNE @error
	JSR LoadDataForLoadFilesImpl
	BNE @error
	DEC $06
	BNE @loop
@verify:
	JSR VerifyAllRequestedFilesLoaded
	BEQ @error
	LDY #0
	LDA ($02),Y
	CMP #$FF
	BEQ @missing
@hiddenLoop:
; Public disk-format notes document valid block-3/block-4 pairs beyond
; block-2's reported file count. Preserve normal LoadFiles semantics for boot
; lists, but allow explicit file lists to satisfy still-missing IDs from those
; hidden pairs.
	LDA #3
	JSR CheckBlockTypeImpl
	BEQ @hiddenHeader
	CMP #DISK_NOT_SET
	BEQ @error
	JMP @missing
@hiddenHeader:
	JSR ReadFileHeaderImpl
	BNE @error
	JSR FileMatchLoadImpl
	LDA #4
	JSR CheckBlockTypeImpl
	BNE @error
	JSR LoadDataForLoadFilesImpl
	BNE @error
	JSR VerifyAllRequestedFilesLoaded
	BEQ @error
	JMP @hiddenLoop
@missing:
	LDA #FILE_NOT_FOUND
@error:
	RTS

AppendFileImpl:
	JSR FetchTwoDirectPointers
	BEGIN_DISK_API
	JSR PrepareDiskRead
	BEQ @driveReady
	JMP WriteFinish
@driveReady:
	LDA $0A
	STA $00
	LDA $0B
	STA $01
	JSR CheckDiskHeaderImpl
	BEQ @headerOk
	JMP WriteFinish
@headerOk:
	JSR GetNumFilesImpl
	BEQ @countOk
	JMP WriteFinish
@countOk:
	LDA $06
	STA $0C
	CLC
	ADC #1
	STA $0E
	JMP WriteFileSavedPointers

WriteFileImpl:
	CMP #$FF
	BEQ AppendFileImpl
	STA $0C
	CLC
	ADC #1
	STA $0E
	JSR FetchTwoDirectPointers
	BEGIN_DISK_API
	JMP WriteFileSavedPointers

CheckFileCountImpl:
	STA $0C
	JSR FetchDirectPtr
	BEGIN_DISK_API
	LDA $00
	STA $0A
	LDA $01
	STA $0B
	JSR ReadSavedDiskFileCount
	BEQ @readOk
	JMP WriteFinish
@readOk:
	LDA $06
	CMP $0C
	BCC @tooLarge
	JMP SetSavedDiskFileCount
@tooLarge:
	LDA #FILE_COUNT_TOO_LARGE
	JMP WriteFinish

AdjustFileCountImpl:
	STA $0C
	JSR FetchDirectPtr
	BEGIN_DISK_API
	LDA $00
	STA $0A
	LDA $01
	STA $0B
	JSR ReadSavedDiskFileCount
	BEQ @readOk
	JMP WriteFinish
@readOk:
	LDA $06
	CMP $0C
	BCC @tooLarge
	SEC
	SBC $0C
	STA $0C
	JMP SetSavedDiskFileCount
@tooLarge:
	LDA #FILE_COUNT_TOO_LARGE
	JMP WriteFinish

SetFileCount1Impl:
	CLC
	ADC #1
SetFileCountImpl:
	STA $0C
	JSR FetchDirectPtr
	BEGIN_DISK_API
	LDA $00
	STA $0A
	LDA $01
	STA $0B
SetSavedDiskFileCount:
	JSR PrepareDiskRead
	BEQ @driveReady
	JMP WriteFinish
@driveReady:
	LDA $0A
	STA $00
	LDA $0B
	STA $01
	JSR CheckDiskHeaderImpl
	BEQ @headerOk
	JMP WriteFinish
@headerOk:
	LDA $0C
	JSR SetNumFilesImpl
	JMP WriteFinish

GetDiskInfoImpl:
	JSR FetchDirectPtr
	BEGIN_DISK_API
	LDA $00
	STA $0A
	LDA $01
	STA $0B
	LDA #0
	STA $0C
	STA $0D
	JSR PrepareDiskRead
	BEQ @driveReady
	JMP GetDiskInfoFinish
@driveReady:
	LDA #1
	JSR CheckBlockTypeImpl
	BEQ @block1Ok
	JMP GetDiskInfoFinish
@block1Ok:
	JSR ReadAndVerifySignature
	BEQ @signatureOk
	JMP GetDiskInfoFinish
@signatureOk:
	LDX #10
@diskId:
	JSR XferByteImpl
	JSR StoreInfoByte
	DEX
	BNE @diskId
	JSR XferByteImpl
	STA $08
	LDX #30
	JSR SkipXBytes
	JSR EndOfBlockReadImpl
	BEQ @block1Done
	JMP GetDiskInfoFinish
@block1Done:
	JSR GetNumFilesImpl
	BEQ @countOk
	JMP GetDiskInfoFinish
@countOk:
	LDA $06
	JSR StoreInfoByte
@files:
	LDA $06
	BEQ @size
	LDA #3
	JSR CheckBlockTypeImpl
	BEQ @headerBlockOk
	JMP GetDiskInfoFinish
@headerBlockOk:
	JSR XferByteImpl
	JSR XferByteImpl
	JSR StoreInfoByte
	LDX #8
@name:
	JSR XferByteImpl
	JSR StoreInfoByte
	DEX
	BNE @name
	JSR XferByteImpl
	JSR XferByteImpl
	JSR XferByteImpl
	STA $04
	JSR XferByteImpl
	STA $05
	JSR AddFileSizeToInfoTotal
	JSR XferByteImpl
	JSR EndOfBlockReadImpl
	BEQ @headerDone
	JMP GetDiskInfoFinish
@headerDone:
	LDA #4
	JSR CheckBlockTypeImpl
	BEQ @dataBlockOk
	JMP GetDiskInfoFinish
@dataBlockOk:
	JSR SkipDataImpl
	BEQ @dataDone
	JMP GetDiskInfoFinish
@dataDone:
	DEC $06
	JMP @files
@size:
	LDA $0D
	JSR StoreInfoByte
	LDA $0C
	JSR StoreInfoByte
	LDA #0
	JSR StoreInfoByte
	LDA #OK
GetDiskInfoFinish:
	STA $0C
	JSR StopMotorImpl
	RESTORE_DISK_API
	LDA $0C
	RTS

CheckDiskHeaderImpl:
	JSR StartMotorImpl
	JSR WaitForDriveReadyImpl
	BNE @done
	LDA #1
	JSR CheckBlockTypeImpl
	BNE @done
	JSR ReadAndVerifySignature
	BNE @done
	LDX #0
@id:
	JSR XferByteImpl
	BCS @done
	STA $0C
	TXA
	TAY
	LDA ($00),Y
	CMP #$FF
	BEQ @nextId
	CMP $0C
	BEQ @nextId
	LDA DiskIdErrors,X
	RTS
@nextId:
	INX
	CPX #10
	BNE @id
	JSR XferByteImpl
	BCS @done
	STA $08
	LDX #30
	JSR SkipXBytes
	JMP EndOfBlockReadImpl
@done:
	RTS

GetNumFilesImpl:
	LDA #2
	JSR CheckBlockTypeImpl
	BNE @done
	JSR XferByteImpl
	BCS @done
	STA $06
	JMP EndOfBlockReadImpl
@done:
	RTS

SetNumFilesImpl:
	PHA
	LDA #2
	JSR WriteBlockTypeImpl
	PLA
	JSR XferByteImpl
	JMP EndOfBlkWriteImpl

FileMatchTestImpl:
	JSR ReadFileHeaderImpl
	BNE @done
	JSR FileMatchOnlyImpl
@done:
	RTS

FileMatchOnlyImpl:
	LDA #$FF
	STA $09
	LDY #0
	LDA ($02),Y
	CMP #$FF
	BEQ @bootList
	LDX #20
@list:
	CMP #$FF
	BEQ @done
	CMP $07
	BEQ @match
	INY
	DEX
	BEQ @done
	LDA ($02),Y
	JMP @list
@bootList:
	LDA $07
	CMP $08
	BEQ @match
	BCC @match
	RTS
@match:
	LDA #0
	STA $09
	INC $0E
@done:
	RTS

FileMatchLoadImpl:
	LDA #$FF
	STA $09
	LDY #0
	LDA ($02),Y
	CMP #$FF
	BEQ @bootList
	LDX #20
@list:
	CMP #$FF
	BEQ @done
	CMP $07
	BEQ @match
	INY
	DEX
	BEQ @done
	LDA ($02),Y
	JMP @list
@bootList:
	LDA $07
	CMP $08
	BEQ @bootMatch
	BCC @bootMatch
	RTS
@bootMatch:
	LDA #0
	STA $09
	INC $0E
	RTS
@match:
	LDA #0
	STA $09
	INC $0E
	TSX
	STX $0F
	LDY #0
@mark:
	LDA ($02),Y
	CMP #$FF
	BEQ @done
	CMP $07
	BNE @nextMark
	TYA
	CLC
	ADC $0F
	TAX
	LDA $10B,X
	BNE @nextMark
	LDA #1
	STA $10B,X
	RTS
@nextMark:
	INY
	CPY #20
	BNE @mark
@done:
	RTS

VerifyAllRequestedFilesLoaded:
	LDY #0
	LDA ($02),Y
	CMP #$FF
	BEQ @ok
	TSX
	STX $0F
	LDY #0
@verify:
	LDA ($02),Y
	CMP #$FF
	BEQ @ok
	TYA
	CLC
	ADC $0F
	TAX
	LDA $10B,X
	BEQ @missing
	INY
	CPY #20
	BNE @verify
@ok:
	LDA #OK
	RTS
@missing:
	LDA #FILE_NOT_FOUND
	RTS

SkipFilesImpl:
	LDA $06
	BEQ @done
@loop:
	LDA #3
	JSR CheckBlockTypeImpl
	BNE @done
	JSR ReadFileHeaderImpl
	BNE @done
	LDA #4
	JSR CheckBlockTypeImpl
	BNE @done
	JSR SkipDataImpl
	BNE @done
	DEC $06
	BNE @loop
	LDA #OK
@done:
	RTS

LoadDataImpl:
; Low-level LoadData callers are expected to already be positioned at the
; matching file's data block. Still check for block type 4 here rather than
; blindly entering ReadDataImpl:
;
; - The high-level LoadFiles path reaches the same data reader after matching or
;   skipping a file header, but custom game loaders can call FileMatchTest,
;   CheckBlockType, LoadData, and XferDone directly.
; - Hidden-file loaders, including the publicly documented Doki Doki Panic
;   side-B loader, may keep scanning block-3/block-4 pairs beyond the block-2
;   file count. Treating a missing/misaligned block 4 as "just skip" would hide
;   the real stream position error and can turn copy-protection probes into
;   later EOF failures.
; - This routine therefore preserves the strict public API contract: if the
;   caller asks to load data, the next block must be a data block.
	LDA #4
	JSR CheckBlockTypeImpl
	BNE @done
@blockOk:
	JSR ReadDataImpl
@done:
	RTS

LoadDataForLoadFilesImpl:
	LDA $09
	BEQ @matched
	JMP SkipDataImpl
@matched:
	LDA $0D
	BNE @vram
	JMP ReadDataToRam
@vram:
	CLC
	BCC ReadDataToVram

ReadDataImpl:
	LDA $09
	BEQ @matched
	JMP SkipDataImpl
@matched:
	LDA $0D
	BNE ReadDataImplVram
ReadDataToRam:
	JSR IsPrgLoadAllowed
	BCS @ramLoop
	JMP SkipDataImpl
@ramLoop:
	JSR FileSizeRemaining
	BEQ @ramDone
	JSR XferByteImpl
	BCS @ramError
	LDY #0
	STA ($0A),Y
	JSR IncPtr0A
	JSR DecFileSize
	JMP @ramLoop
@ramDone:
	JMP EndOfBlockReadImpl
@ramError:
	JSR RestoreXferStatus
	RTS
ReadDataImplVram:
	SEC

ReadDataToVram:
; Read a disk file's block-4 payload directly into PPU address space.
;
; Entry paths intentionally communicate different restoration requirements via
; carry:
;
; - ReadDataImplVram enters with carry set. This is the public low-level
;   ReadData/LoadData path. The caller did not go through the high-level disk
;   API wrapper, so this routine must leave PPU rendering state coherent before
;   returning.
; - LoadDataForLoadFilesImpl enters with carry clear. The high-level LoadFiles
;   wrapper owns the larger disk transaction and can leave rendering disabled
;   until its normal restore path.
;
; The disk-specific carry-set restore below deliberately does NOT call
; RestorePpuStateAfterVram. That generic VRAM helper waits for VBlank before
; restoring scroll/rendering state, which is correct for ordinary VRAM helpers
; but wrong while the FDS drive is still scanning a disk side.
;
; Public hardware notes describe the FDS as a serial Quick Disk-style stream:
; servicing $4030/$4031 acknowledges transfer state, it does not pause the head.
; The nesdev emulation notes also document that disk position advances even
; when disk IRQs are disabled, normally crossing CRC bytes, gaps, and the next
; block-start mark. Open emulator cores model the same constraint: Nestopia
; catches its FDS unit up to the current CPU cycle before register accesses,
; while Mesen2 and puNES advance disk position from their CPU-cycle hooks.
;
; Consequence: a one-frame VBlank wait after a VRAM disk load can let the drive
; pass hundreds of disk-byte times. Public Doki Doki Panic hidden-file reports
; describe a custom loader that resumes immediately at the next block-3/block-4
; pair beyond block-2's file count. If we wait for VBlank here, the next
; CheckBlockType/FileMatchTest probe can see the wrong byte or end-of-head and
; report ERR 28.
;
; Keep CPU IRQs masked until after EndOfBlockReadCore and the PPU register
; restore. A disk IRQ/NMI observing half-restored PPUCTRL/PPUMASK/scroll state
; would be a separate race. RestoreXferStatus performs the final public status
; restore after A has been set to the disk error/result code.
	PHP
	LDA ZP_PPUCTRL
	PHA
	AND #%01111011
	STA PPUCTRL
	STA ZP_PPUCTRL
	LDA ZP_PPUMASK
	PHA
	AND #%11100111
	STA PPUMASK
	STA ZP_PPUMASK
	LDA PPUSTATUS
	LDA $0B
	STA PPUADDR
	LDA $0A
	STA PPUADDR
@loop:
	JSR FileSizeRemaining
	BEQ @done
	JSR XferByteImpl
	BCS @readError
	STA PPUDATA
	JSR DecFileSize
	JMP @loop
@done:
	PLA
	STA $0D
; Consume the CRC/trailer for the just-read data block before exposing any
; caller-visible state. Low-level callers may keep transfer IRQs armed between
; blocks without the public API wrapper, so CPU IRQs stay masked until the PPU
; state is coherent again.
	JSR EndOfBlockReadCore
	STA $0C
	JMP @restore
@readError:
	STA $0C
	PLA
	STA $0D
@restore:
	LDX $0F
	PLA
	STA $0F
	PLP
	TXA
	PHA
	BCC @leaveRenderingDisabled
; Public low-level VRAM disk read: restore rendering immediately, without a
; VBlank wait, so the caller can continue consuming the live disk stream.
	JSR RestorePpuStateAfterDiskVram
	PLA
	STA $0F
	LDA $0C
	JSR RestoreXferStatus
	RTS
@leaveRenderingDisabled:
; High-level LoadFiles VRAM path: restore the scroll/control latches needed by
; the wrapper but leave rendering disabled for the outer disk API restore.
	JSR RestorePpuScrollAndCtrlAfterVram
	PLA
	STA $0F
	LDA $0C
	JSR RestoreXferStatus
	RTS

SaveDataImpl:
	LDY #$0B
	LDA ($02),Y
	STA $04
	INY
	LDA ($02),Y
	STA $05
	LDY #$0E
	LDA ($02),Y
	STA $0A
	INY
	LDA ($02),Y
	STA $0B
	INY
	LDA ($02),Y
	STA $0D
	BEQ @ram
	LDA ZP_PPUCTRL
	PHA
	AND #%11111011
	STA PPUCTRL
	STA ZP_PPUCTRL
	LDA PPUSTATUS
	LDA $0B
	STA PPUADDR
	LDA $0A
	STA PPUADDR
	LDA PPUDATA
@vramLoop:
	JSR FileSizeRemaining
	BEQ @vramDone
	LDA PPUDATA
	JSR XferByteImpl
	JSR DecFileSize
	JMP @vramLoop
@vramDone:
	PLA
	STA PPUCTRL
	STA ZP_PPUCTRL
	JMP @done
@ram:
	JSR FileSizeRemaining
	BEQ @done
	LDY #0
	LDA ($0A),Y
	JSR XferByteImpl
	JSR IncPtr0A
	JSR DecFileSize
	JMP @ram
@done:
	JMP EndOfBlkWriteImpl

WaitForDriveReadyImpl:
	LDA DRIVESTATUS
	AND #1
	BNE @diskMissing
	LDA EXTCONNRD
	BPL @battery
	LDA DRIVESTATUS
	AND #2
	BNE WaitForDriveReadyImpl
	LDA #OK
	RTS
@diskMissing:
	LDA #DISK_NOT_SET
	RTS
@battery:
	LDA #POWER_SUPPLY_FAILURE
	RTS

StopMotorImpl:
	LDA ZP_FDSCTRL
	ORA #%00100010
	AND #%00111111
	STA ZP_FDSCTRL
	STA FDSCTRL
	RTS

StartMotorImpl:
	LDA ZP_FDSCTRL
	AND #%10111101
	ORA #%00100101
	STA ZP_FDSCTRL
	STA FDSCTRL
	RTS

CheckBlockTypeImpl:
	STA $0F
	PHP
	SEI
	JSR StartXferImpl
@seek:
	JSR XferByteImpl
	BCS @done
	BEQ @seek
	CMP #$80
	BEQ @seek
	CMP $0F
	BEQ @ok
	LDA $0F
	CLC
	ADC #$21
@done:
	TAX
	PLA
	PHA
	PLP
	TXA
	RTS
@ok:
	PLA
	STA $0F
	LDA #OK
	RTS

WriteBlockTypeImpl:
	STA $0F
	PHP
	SEI
	LDA ZP_FDSCTRL
	AND #%11111011
	ORA #%00100000
	STA ZP_FDSCTRL
	STA FDSCTRL
	JSR StartXferImpl
	LDA $0F
	JSR XferByteImpl
	TAX
	PLA
	STA $0F
	TXA
	BCS @error
	LDA #OK
@done:
	RTS
@error:
	JMP RestoreXferStatus

StartXferImpl:
	LDA ZP_FDSCTRL
	ORA #%10100001
	AND #%10111101
	STA ZP_FDSCTRL
	STA FDSCTRL
; $4025.6 enables CRC; toggle it low first so each block starts fresh.
	ORA #%01000000
	STA ZP_FDSCTRL
	STA FDSCTRL
	RTS

EndOfBlockReadImpl:
	JSR EndOfBlockReadCore
	JMP RestoreXferStatus

EndOfBlockReadCore:
	LDA ZP_FDSCTRL
	ORA #%00010000
	STA ZP_FDSCTRL
	STA FDSCTRL
	JSR XferByteImpl
	BCS @done
	JSR XferByteImpl
	BCS @done
	LDA ZP_FDSCTRL
	AND #%11101111
	STA ZP_FDSCTRL
	STA FDSCTRL
	JMP XferDoneImpl
@done:
	PHA
	LDA ZP_FDSCTRL
	AND #%11101111
	STA ZP_FDSCTRL
	STA FDSCTRL
	PLA
	RTS

EndOfBlkWriteImpl:
	LDA ZP_FDSCTRL
	ORA #%00010000
	STA ZP_FDSCTRL
	STA FDSCTRL
; While CRC transfer control is set, the adapter emits the CRC bytes itself.
; Some emulators do not expose CPU byte-transfer status during this phase.
	JSR Delay131
	JSR Delay131
	LDA ZP_FDSCTRL
	AND #%11101111
	STA ZP_FDSCTRL
	STA FDSCTRL
	JSR XferDoneImpl
	JMP RestoreXferStatus

RestoreXferStatus:
	TAX
	LDA $0F
	PHA
	PLP
	TXA
	RTS

XferDoneImpl:
	LDA DISKSTATUS
	AND #%00010000
	BNE @crc
	LDA #OK
	RTS
@crc:
	LDA #BLOCK_FAILED_CRC
	RTS

XferByteImpl:
	PHP
	SEI
	PHA
	LDA ZP_FDSCTRL
	AND #%00000100
	BEQ @write
	PLA
; References: nesdev documents $4030.7 as byte-transfer, $4030.6 as
; end-of-head, $4032.0 as disk-not-inserted, and $4032.1 as not-ready/head at
; end of disk. BIOS error list maps these paths to $01, $28/$29, and $30.
; Compatibility assumption: after head end, no further byte-transfer flag may
; arrive, so surface the documented error instead of polling forever.
; Why not poll only $4030.7?
; Current nesdev hardware research identifies D7 as the byte-transfer flag,
; but Mesen/Nestopia-style legacy FDS models expose transfer completion on
; D1 instead. D7-only polling waits until the drive becomes unready in those
; models, so boot-time disk loads fail even though their data stream is ready.
;
; Why not treat $4030.1 as the real transfer flag?
; The same hardware research identifies D1 as a separate IRQ source, likely
; the DRAM refresh watchdog, and D7 is the bit tied to byte-transfer IRQ
; enable/polling behavior. D1 is therefore not a clean-room hardware source
; for transfer readiness. It is accepted here only as an emulator-compatibility
; alias, while D7 remains the documented hardware path.
;
; Why is accepting D1 tolerable here?
; XferByte runs from BIOS ROM and repeatedly touches MMIO/system RAM, which is
; not the long DRAM-only execution pattern associated with the watchdog. If
; future hardware tests show D1 can assert in this loop, this alias should move
; behind an emulator-compatibility build option instead of being unconditional.
@readWait:
	LDA #%10000010
	BIT DISKSTATUS
	BNE @readReady
	BVS @readEof
	LDA DRIVESTATUS
	AND #%00000001
	BNE @readDiskMissing
	LDA DRIVESTATUS
	AND #%00000010
	BEQ @readWait
@readEof:
	LDA #EOF_READ
	PLP
	SEC
	ORA #0
	RTS
@readDiskMissing:
	LDA #DISK_NOT_SET
	PLP
	SEC
	ORA #0
	RTS
@readReady:
	LDA READDATA
	PLP
	CLC
	ORA #0
	RTS
@write:
@writeWait:
	LDA #%10000010
	BIT DISKSTATUS
	BNE @writeReady
	BVS @writeEof
	LDA DRIVESTATUS
	AND #%00000001
	BNE @writeDiskMissing
	LDA DRIVESTATUS
	AND #%00000010
	BEQ @writeWait
@writeFull:
	PLA
	LDA #DISK_FULL
	PLP
	SEC
	ORA #0
	RTS
@writeEof:
	PLA
	LDA #EOF_WRITE
	PLP
	SEC
	ORA #0
	RTS
@writeDiskMissing:
	PLA
	LDA #DISK_NOT_SET
	PLP
	SEC
	ORA #0
	RTS
@writeReady:
	PLA
	STA WRITEDATA
	PLP
	CLC
	ORA #0
	RTS

ReadKeyboardImpl:
	LDA #$05
	STA JOYPAD1
	STA ZP_JOYPAD1
	NOP
	NOP
	NOP
	NOP
	NOP
	NOP
	LDX #8
@row:
	LDA #$04
	STA JOYPAD1
	STA ZP_JOYPAD1
	JSR KeyboardDelay
	LDA JOYPAD2
	AND #$1E
	BEQ @missing
	EOR #$1E
	LSR A
	STA $09
	LDA #$06
	STA JOYPAD1
	STA ZP_JOYPAD1
	JSR KeyboardDelay
	LDA JOYPAD2
	AND #$1E
	EOR #$1E
	ASL A
	ASL A
	ASL A
	ORA $09
	STA $00,X
	DEX
	BPL @row
	LDA #0
	STA JOYPAD1
	STA ZP_JOYPAD1
	LDA #$FF
	RTS
@missing:
	LDA #0
	STA JOYPAD1
	STA ZP_JOYPAD1
	RTS

KeyboardDelay:
	LDY #9
@loop:
	DEY
	BNE @loop
	RTS

UploadObjectImpl:
	LDY #0
	LDA ($00),Y
	BPL @notHide
	JMP @hide
@notHide:
	BEQ @render
	RTS
@render:
	INY
	LDA ($00),Y
	STA $02
	INY
	INY
	LDA ($00),Y
	STA $03
	INY
	INY
	LDA ($00),Y
	STA $04
	INY
	LDA ($00),Y
	STA $06
	INY
	LDA ($00),Y
	STA $05
	INY
	LDA ($00),Y
	STA $07
	INY
	LDA ($00),Y
	AND #3
	STA $08
	LDA $07
	AND #$10
	BEQ @noXFlip
	LDA $08
	ORA #$40
	STA $08
@noXFlip:
	LDA $07
	AND #$01
	BEQ @noYFlip
	LDA $08
	ORA #$80
	STA $08
@noYFlip:
	INY
	LDA ($00),Y
	STA $09
	AND #$0F
	STA $0A
	LDA $09
	LSR A
	LSR A
	LSR A
	LSR A
	STA $0B
	INY
	LDA ($00),Y
	TAX
	JSR ComputeSpritesPerFrame
	LDA $06
	BNE @pointerTiles
	LDA $05
	CLC
	ADC $0C
	STA $0F
	LDA #0
	STA $07
	JMP @draw
@pointerTiles:
	LDA $05
	CLC
	ADC $0C
	STA $05
	BCC @ptrOk
	INC $06
@ptrOk:
	LDA #1
	STA $07
	LDA #0
	STA $0F
@draw:
	LDA #0
	STA $0C
@colLoop:
	LDA $0C
	CMP $0A
	BEQ @done
	LDA #0
	STA $0D
@rowLoop:
	LDA $0D
	CMP $0B
	BEQ @nextCol
	JSR StoreObjectSprite
	INC $0D
	JMP @rowLoop
@nextCol:
	INC $0C
	JMP @colLoop
@done:
	RTS
@hide:
	LDY #10
	LDA ($00),Y
	AND #$0F
	STA $0A
	LDA ($00),Y
	LSR A
	LSR A
	LSR A
	LSR A
	STA $0B
	INY
	LDA ($00),Y
	TAX
	LDA #1
	STA $04
	JSR ComputeSpritesPerFrame
	LDY $0C
	LDA #$F8
@hideLoop:
	STA $0200,X
	INX
	INX
	INX
	INX
	DEY
	BNE @hideLoop
	RTS

ComputeSpritesPerFrame:
	LDA #0
	STA $0E
	LDY $0B
	BEQ @done
@loop:
	CLC
	ADC $0A
	STA $0E
	DEY
	BNE @loop
	LDA #0
	STA $0C
	LDY $04
	BEQ @done
@frame:
	CLC
	LDA $0C
	ADC $0E
	STA $0C
	DEY
	BNE @frame
@done:
	RTS

StoreObjectSprite:
	LDA $0D
	JSR MaybeFlipRow
	ASL A
	ASL A
	ASL A
	CLC
	ADC $02
	STA $0200,X
	LDA $07
	BEQ @direct
	LDY $0F
	LDA ($05),Y
	INC $0F
	JMP @tile
@direct:
	LDA $0F
	INC $0F
@tile:
	STA $0201,X
	LDA $08
	STA $0202,X
	LDA $0C
	JSR MaybeFlipCol
	ASL A
	ASL A
	ASL A
	CLC
	ADC $03
	STA $0203,X
	TXA
	CLC
	ADC #4
	TAX
	RTS

MaybeFlipRow:
	PHA
	LDA $08
	AND #$80
	BEQ @no
	PLA
	EOR #$FF
	CLC
	ADC $0B
	RTS
@no:
	PLA
	RTS

MaybeFlipCol:
	PHA
	LDA $08
	AND #$40
	BEQ @no
	PLA
	EOR #$FF
	CLC
	ADC $0A
	RTS
@no:
	PLA
	RTS

FetchTwoDirectPointers:
	TSX
	LDA $103,X
	STA $05
	LDY $104,X
	STY $06
	CLC
	ADC #4
	BCC @storeReturn
	INY
@storeReturn:
	STA $103,X
	TYA
	STA $104,X
	LDY #1
	LDA ($05),Y
	STA $0A
	INY
	LDA ($05),Y
	STA $0B
	INY
	LDA ($05),Y
	STA $02
	INY
	LDA ($05),Y
	STA $03
	RTS

PrepareDiskRead:
	LDA ZP_FDSCTRL
	AND #%00111110
	STA ZP_FDSCTRL
	STA FDSCTRL
	JSR StartMotorImpl
	JSR WaitForDriveReadyImpl
	RTS

ReadSavedDiskFileCount:
	JSR PrepareDiskRead
	BNE @done
	LDA $0A
	STA $00
	LDA $0B
	STA $01
	JSR CheckDiskHeaderImpl
	BNE @done
	JSR GetNumFilesImpl
@done:
	PHA
	JSR StopMotorImpl
	PLA
	RTS

WriteFileSavedPointers:
	JSR PrepareDiskRead
	BNE WriteFinish
	LDA $0A
	STA $00
	LDA $0B
	STA $01
	JSR CheckDiskHeaderImpl
	BNE WriteFinish
	LDA $0E
	JSR SetNumFilesImpl
	BNE WriteFinish
; $4025.2 selects read mode; scan preserved files instead of overwriting them.
	LDA ZP_FDSCTRL
	ORA #%00000100
	STA ZP_FDSCTRL
	STA FDSCTRL
	LDA $0E
	SEC
	SBC #1
	PHA
	STA $06
	JSR SkipFilesImpl
	STA $0F
	PLA
	STA $0C
	LDA $0F
	BNE WriteFinish
	LDA #3
	JSR WriteBlockTypeImpl
	LDA $0C
	JSR XferByteImpl
	LDY #0
@header:
	LDA ($02),Y
	JSR XferByteImpl
	INY
	CPY #14
	BNE @header
	JSR EndOfBlkWriteImpl
	BNE WriteFinish
	LDA #4
	JSR WriteBlockTypeImpl
	JSR SaveDataImpl
WriteFinish:
	STA $0C
	JSR StopMotorImpl
	RESTORE_DISK_API
	LDA $0C
	RTS

ReadAndVerifySignature:
	LDX #0
@loop:
	JSR XferByteImpl
	BCS @done
	CMP DiskSignature,X
	BNE @bad
	INX
	CPX #14
	BNE @loop
	LDA #OK
@done:
	RTS
@bad:
	LDA #WRONG_SIGNATURE
	RTS

ReadFileHeaderImpl:
	JSR XferByteImpl
	STA $0C
	JSR XferByteImpl
	STA $07
	LDX #8
@name:
	JSR XferByteImpl
	DEX
	BNE @name
	JSR XferByteImpl
	STA $0A
	JSR XferByteImpl
	STA $0B
	JSR XferByteImpl
	STA $04
	JSR XferByteImpl
	STA $05
	JSR XferByteImpl
	STA $0D
	JMP EndOfBlockReadImpl

SkipDataImpl:
	JSR FileSizeRemaining
	BEQ @done
	JSR XferByteImpl
	BCS @error
	JSR DecFileSize
	JMP SkipDataImpl
@done:
	JMP EndOfBlockReadImpl
@error:
	JSR RestoreXferStatus
	RTS

SkipXBytes:
	TXA
	BEQ @done
@loop:
	JSR XferByteImpl
	DEX
	BNE @loop
@done:
	LDA #OK
	RTS

StoreInfoByte:
	LDY #0
	STA ($0A),Y
	INC $0A
	BNE @done
	INC $0B
@done:
	RTS

AddFileSizeToInfoTotal:
	CLC
	LDA $0C
	ADC $04
	STA $0C
	LDA $0D
	ADC $05
	STA $0D
	CLC
	LDA $0C
	ADC #5
	STA $0C
	LDA $0D
	ADC #1
	STA $0D
	RTS

IsPrgLoadAllowed:
	LDA $0A
	CLC
	ADC $04
	LDA $0B
	ADC $05
	BCS @no
	LDA $0B
	CMP #$20
	BCS @yes
	AND #$07
	CMP #2
	BCC @no
@yes:
	SEC
	RTS
@no:
	CLC
	RTS

FileSizeRemaining:
	LDA $04
	ORA $05
	RTS

DecFileSize:
	LDA $04
	BNE @low
	DEC $05
@low:
	DEC $04
	RTS

IncPtr0A:
	INC $0A
	BNE @done
	INC $0B
@done:
	RTS

NMIImpl:
	BIT NMI_ACTION
	BPL @notVecs2and3
	BIT ZP_PPUCTRL
	BPL @diskApiGuard
	PHA
	TXA
	PHA
	TSX
	LDA $105,X
	CMP #>XferByteImpl
	BEQ @checkStart23
	CMP #>ReadKeyboardImpl
	BEQ @checkEnd23
@dispatch23Saved:
	PLA
	TAX
	PLA
	BIT NMI_ACTION
	BVS @vec3
	JMP (NMI_VEC2)
@checkStart23:
	LDA $104,X
	CMP #<XferByteImpl
	BCS @guardSaved
	BCC @dispatch23Saved
@checkEnd23:
	LDA $104,X
	CMP #<ReadKeyboardImpl
	BCC @guardSaved
	BCS @dispatch23Saved
@notVecs2and3:
	BVS @vec1
	LDA PPUSTATUS
	LDA ZP_PPUCTRL
	AND #%01111111
	STA PPUCTRL
	STA ZP_PPUCTRL
	PLA
	PLA
	PLA
	PLA
	STA NMI_ACTION
	PLA
	RTS
@vec1:
	BIT ZP_PPUCTRL
	BPL @diskApiGuard
	PHA
	TXA
	PHA
	TSX
	LDA $105,X
	CMP #>XferByteImpl
	BEQ @checkStart1
	CMP #>ReadKeyboardImpl
	BEQ @checkEnd1
@dispatch1Saved:
	PLA
	TAX
	PLA
	JMP (NMI_VEC1)
@checkStart1:
	LDA $104,X
	CMP #<XferByteImpl
	BCS @guardSaved
	BCC @dispatch1Saved
@checkEnd1:
	LDA $104,X
	CMP #<ReadKeyboardImpl
	BCC @guardSaved
	BCS @dispatch1Saved
@vec3:
	JMP (NMI_VEC3)
@guardSaved:
	PLA
	TAX
	PLA
@diskApiGuard:
	PHA
	LDA PPUSTATUS
	PLA
	RTI
