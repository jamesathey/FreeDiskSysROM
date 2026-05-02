; FreeDiskSysROM
; Copyright (c) 2018 James Athey
;
; This program is free software: you can redistribute it and/or modify it under
; the terms of the GNU Lesser General Public License version 3 as published by
; the Free Software Foundation.
;
; This program is distributed in the hope that it will be useful, but WITHOUT
; ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
; FOR A PARTICULAR PURPOSE. See the GNU Lesser General Public License for more
; details.
;
; You should have received a copy of the GNU Lesser General Public License
; along with this program. If not, see <https://www.gnu.org/licenses/>.

; zero-page registers
ZP_PPUCTRL		EQU $FF; value last written to $2000   $10 on reset.
ZP_PPUMASK		EQU $FE; value last written to $2001   $06 on reset
ZP_PPUSCROLL1	EQU $FD; value last written to $2005/1 $00 on reset.
ZP_PPUSCROLL2	EQU $FC; value last written to $2005/2 $00 on reset.
ZP_JOYPAD1		EQU $FB; value last written to $4016   $00 on reset.
ZP_FDSCTRL		EQU $FA; value last written to $4025 $2E on reset.
ZP_EXTCONN		EQU $F9; value last written to $4026 $FF on reset.

; [$0102]/[$0103]: PC action on reset

; PPU registers
PPUCTRL		EQU $2000
PPUMASK		EQU $2001
PPUSTATUS	EQU $2002
OAMADDR		EQU $2003
OAMDATA		EQU $2004
PPUSCROLL	EQU $2005
PPUADDR		EQU $2006
PPUDATA		EQU $2007
OAMDMA		EQU $4014

; undocumented instructions not explicitly supported by asm6f
; TOP (abs)
MACRO TOP address
	DB $0C
	DW #address
ENDM

; Input registers
JOYPAD1 EQU $4016
JOYPAD2 EQU $4017
DMC_FREQ EQU $4010
APUSTATUS EQU $4015

; FDS registers
IRQLOW		EQU $4020
IRQHIGH		EQU $4021
IRQCTRL		EQU $4022
MASTERIO	EQU $4023
WRITEDATA	EQU $4024
FDSCTRL		EQU $4025
EXTCONNWR	EQU $4026
DISKSTATUS	EQU $4030
READDATA	EQU $4031
DRIVESTATUS	EQU $4032
EXTCONNRD	EQU $4033
FDS_VOLENV	EQU $4080
FDS_ENVSPEED	EQU $408A

; Error codes:
OK EQU $00 ; no error
DISK_NOT_SET EQU $01 ; disk set, ($4032.0) disk not set
POWER_SUPPLY_FAILURE EQU $02 ; battery, ($4033.7) power supply failure
WRITE_PROTECTED EQU $03 ; ($4032.2) disk is write protected
WRONG_MAKER_ID EQU $04 ; Wrong maker ID
WRONG_GAME EQU $05 ; Wrong game
WRONG_GAME_VER EQU $06 ; Wrong game version
WRONG_SIDE_NUM EQU $07 ; a,b side, wrong side number
WRONG_DISK_NUM EQU $08 ; disk no., wrong disk number
WRONG_ADDL_DISK_ID1 EQU $09 ; wrong additional disk ID 1
WRONG_ADDL_DISK_ID2 EQU $10 ; wrong unknown disk ID field
APPROVAL_CHECK_FAILED EQU $20 ; disk trouble, approval check failed
WRONG_SIGNATURE EQU $21 ; disk trouble, '*NINTENDO-HVC*' string in block 1 doesn't match
BLOCK_TYPE_1_EXPECTED EQU $22 ; disk trouble, block type 1 expected
BLOCK_TYPE_2_EXPECTED EQU $23 ; disk trouble, block type 2 expected
BLOCK_TYPE_3_EXPECTED EQU $24 ; disk trouble, block type 3 expected
BLOCK_TYPE_4_EXPECTED EQU $25 ; disk trouble, block type 4 expected
READBACK_FAILED EQU $26 ; disk trouble, readback verification failed
BLOCK_FAILED_CRC EQU $27 ;	disk trouble, ($4030.4) block failed CRC
EOF_READ EQU $28 ; disk trouble, ($4030.6) file ends prematurely during read
EOF_WRITE EQU $29 ; disk trouble, ($4030.6) file ends prematurely during write
DISK_FULL EQU $30 ; disk trouble, ($4032.1) disk is full
FILE_COUNT_TOO_LARGE EQU $31 ; disk trouble, requested file count is too large
FILE_NOT_FOUND EQU $40 ; LoadFiles couldn't load all requested files

MACRO API_ENTRYPOINT address
	IF $ > #address
		ERROR "Previous function overflowed into following public API"
	ELSE
		PAD #address
	ENDIF
ENDM

; Fill with a KIL opcode, so we die immediately if we jump into crazytown
FILLVALUE $72

; Start assembling at the beginning of the FDS ROM area
ORG $E000
DB $00

INCLUDE font.asm
INCLUDE delay.asm
INCLUDE ppumask.asm
INCLUDE nmi.asm
INCLUDE irq.asm

; Loads files specified by DiskID into memory from disk. Load addresses are
; decided by the file's header.
; Parameters: Pointer to Disk ID, Pointer to File List
; Returns: A = error #, Y = # of files loaded
API_ENTRYPOINT $e1f8
LoadFiles:
	JMP LoadFilesImpl

; Appends the file data given by DiskID to the disk. This means that the file
; is tacked onto the end of the disk, and the disk file count is incremented.
; The file is then read back to verify the write. If an error occurs during
; verification, the disk's file count is decremented (logically hiding the
; written file).
; Parameters: Pointer to Disk ID, Pointer to File Header
; Returns: A = error #
API_ENTRYPOINT $e237
AppendFile:
	LDA #$FF

; Same as "Append File", but instead of writing the file to the end of the
; disk, A specifies the sequential position on the disk to write the file (0
; is the first). This also has the effect of setting the disk's file count to
; the A value, therefore logically hiding any other files that may reside after
; the written one.
; Parameters: Pointer to Disk ID, Pointer to File Header, A = file #
; Returns: A = error #
API_ENTRYPOINT $e239
WriteFile:
	JMP WriteFileImpl

; Reads in disk's file count, compares it to A, then sets the disk's file count
; to A.
; Parameters: Pointer to Disk ID, A = # to set file count to
; Returns: A = error #
API_ENTRYPOINT $e2b7
CheckFileCount:
	JMP CheckFileCountImpl

; Reads in disk's file count, decrements it by A, then writes the new value
; back.
; Parameters: Pointer to Disk ID, A = number to reduce current file count by
; Returns: A = error #
API_ENTRYPOINT $e2bb
AdjustFileCount:
	JMP AdjustFileCountImpl

; Set the file count to A + 1
; Parameters: Pointer to Disk ID, A = file count minus one = # of the last file
; Returns: A = error #
API_ENTRYPOINT $e301
SetFileCount1:
	JMP SetFileCount1Impl

; Set the file count to A
; Parameters: Pointer to Disk ID, A = file count
; Returns: A = error #
API_ENTRYPOINT $e305
SetFileCount:
	JMP SetFileCountImpl

; Fills provided DiskInfo structure with data read off the current disk.
; Parameters: Pointer to Disk Info
; Returns: A = error #
API_ENTRYPOINT $e32a
GetDiskInfo:
	JMP GetDiskInfoImpl

API_ENTRYPOINT $e3da
AddYtoPtr0A:
	TYA
	CLC
	ADC $0A
	STA $0A
	BCC @done
	INC $0B
@done:
	RTS

INCLUDE gethardcodedpointers.asm

; Compares the first 10 bytes on the disk coming after the FDS string, to 10
; bytes pointed to by Ptr($00). To bypass the checking of any byte, a -1 can be
; placed in the equivelant place in the compare string. Otherwise, if the
; comparison fails, an appropriate error will be generated.
; Parameters: Pointer to 10 byte string at $00
API_ENTRYPOINT $e445
CheckDiskHeader:
	JMP CheckDiskHeaderImpl

; Reads number of files stored on disk, stores the result in $06
API_ENTRYPOINT $e484
GetNumFiles:
	JMP GetNumFilesImpl

; Writes new number of files to disk header.
; Parameters: A = number of files
API_ENTRYPOINT $e492
SetNumFiles:
	JMP SetNumFilesImpl

; Uses a byte string pointed at by Ptr($02) to tell the disk system which files
; to load. The file ID's number is searched for in the string. If an exact
; match is found, [$09] is 0'd, and [$0E] is incremented. If no matches are
; found after 20 bytes, or a -1 entry is encountered, [$09] is set to -1. If
; the first byte in the string is -1, the BootID number is used for matching
; files (any FileID that is not greater than the BootID qualifies as a match).
; Parameters: Pointer to FileID list at $02
API_ENTRYPOINT $e4a0
FileMatchTest:
	JMP FileMatchTestImpl

; Skips over specified number of files.
; Parameters: Number of files to skip in $06
API_ENTRYPOINT $e4da
SkipFiles:
	JMP SkipFilesImpl

API_ENTRYPOINT $e4f9
LoadData:
	JMP LoadDataImpl

API_ENTRYPOINT $e506
ReadData:
	JMP ReadDataImpl

API_ENTRYPOINT $e5b5
SaveData:
	JMP SaveDataImpl

API_ENTRYPOINT $e64d
WaitForDriveReady:
	JMP WaitForDriveReadyImpl

API_ENTRYPOINT $e685
StopMotor:
	JMP StopMotorImpl

API_ENTRYPOINT $e68f
CheckBlockType:
	JMP CheckBlockTypeImpl

API_ENTRYPOINT $e6b0
WriteBlockType:
	JMP WriteBlockTypeImpl

API_ENTRYPOINT $e6e3
StartXfer:
	JMP StartXferImpl

API_ENTRYPOINT $e706
EndOfBlockRead:
	JMP EndOfBlockReadImpl

API_ENTRYPOINT $e729
EndOfBlkWrite:
	JMP EndOfBlkWriteImpl

API_ENTRYPOINT $e778
XferDone:
	JMP XferDoneImpl

; Waits for the first byte to be transferred between the drive and RAM adapter.
; Does not know or care whether it's a read or write. An interrupt is involved,
; but the stack is manipulated in the ISR such that control returns to the
; caller of this function as if it were a simple subroutine.
; Parameters: A = byte to write to disk (if this is a write)
; Affects: X, $101, $FA
; Returns: A = byte read from disk (if this is a read)
API_ENTRYPOINT $e794
Xfer1stByte:
	JMP XferByteImpl

; Waits for a byte to be transferred between the drive and the RAM adapter.
; Does not know or care whether it's a read or write. An interrupt is involved,
; but the stack is manipulated in the ISR such that control returns to the
; caller of this function as if it were a simple subroutine.
; Parameters: A = byte to write to disk (if this is a write)
; Affects: X
; Returns: A = byte read from disk (if this is a read)
API_ENTRYPOINT $e7a3
XferByte:
	JMP XferByteImpl

; VRAM Buffers
;  The structure of VRAM buffers are as follows:
;
; SIZE   CONTENTS
; 2      VRAM Address (big endian)
; 1      bit 0-5 length of data ($0 means a length of 64)
;        bit 6 : 0 = copy, 1 = fill
;        bit 7 : 0 = increment by 1, 1 = increment by 32
; n      Data to copy to VRAM
; .....  repeated as many times as needed
; 1      $ff
;
; * The main structure is terminated by a byte >= $80 (High address is always
;   supposed to be in $00..$3f range)
; * $4c is a "call" command. The 2 bytes that follow is the address of a sub-
;   VRAM structure. The sub-structure can call another sub-structure and so on.
; * $60 is a "return" command. It will terminate a sub-structure.
; * If Fill mode is used, the routine takes only 1 byte of data which is
;   repeated.
;
; The VRAM buffer is located at $300-$3xx. $300 holds the size of the buffer
; (maximum), and $301 holds the end index of the buffer. The actual buffer lies
; at $302-$3xx, and is of variable length.
;
; * $300 is initialized to the value $7d, effectively making the buffer lie at
;   $300-$37f. It's possible to change the value here to make it bigger or
;   smaller, but the biggest possible value is $fd, making the buffer lie at
;   $300-$3ff.
; * Format of the buffer is equivalent to the VRAM structure above, except that
;   there are no sub-structures, no increment by 32 flag and no fill flag.
; * For this reason, the VRAM buffer at $302 can be used as a sub-structure.
; * A call to WriteVRAMBuffers will execute faster than a call to
;   VRAMStructWrite with $302 as an argument, but both will have the same
;   effect.
;
; The structure of the VRAM read buffer itself is trivial - only single bytes
; are read (there's no runs of data). All reads are mapped to a structure of 3
; bytes in the read buffer:
;
; SIZE   CONTENTS
; 2      VRAM Address (big endian)
; 1      data
;
; Therfore, for each byte which is read from VRAM, 3 bytes have to be reserved
; in the read buffer. Once data from VRAM has been read, if it must be written
; back after a modification, the user need to copy it to the write buffer
; manually.

INCLUDE vramstructwrite.asm
INCLUDE fetchdirectptr.asm
INCLUDE vrambuffers.asm
INCLUDE vramstrings.asm
INCLUDE getvrambufferbyte.asm
INCLUDE nametable.asm
INCLUDE random.asm

; Run Sprite DMA from RAM $200-$2FF
; Affects: A
API_ENTRYPOINT $e9c8
SpriteDMA:
	LDA #0
	STA OAMADDR
	LDA #$02
	STA OAMDMA
	RTS

INCLUDE counterlogic.asm
INCLUDE gamepads.asm
INCLUDE vramfill.asm

; Fill RAM pages with specified value.
; Parameters: A = fill value, X = first page #, Y = last page #
; Affects: A, X, Y, $00, $01
API_ENTRYPOINT $ead2
MemFill:
	; Start from the high end and count down
	; The address of the start of the last page is just the Y register in the high byte of the pointer and 0 in the low byte
	STY $01
@outerloop:
	LDY #0
	STY $00
@loop:
	STA ($00),Y
	INY
	BNE @loop
	DEC $01 ; work on the next page down
	CPX $01
	BMI @outerloop ; cover the X < $01 case
	BEQ @outerloop ; cover the X == $01 case
	RTS

; Set scroll registers according to values in $FC, $FD and $FF.
; Should typically be called in VBlank after VRAM updates
; Parameters: $FC, $FD, $FF
; Affects: A
API_ENTRYPOINT $eaea
SetScroll:
	LDA PPUSTATUS ; reset PPU's "w" register to 0
	LDA ZP_PPUSCROLL1
	STA PPUSCROLL
	LDA ZP_PPUSCROLL2
	STA PPUSCROLL
	LDA ZP_PPUCTRL
	STA PPUCTRL
	RTS

; The instruction calling this is supposed to be followed by a jump table
; (16-bit pointers little endian, up to 128 pointers). A is the entry # to jump
; to, return address on stack is used to get jump table entries.
; Parameters: A = Jump table entry
; Affects: A, X, Y, $00, $01
API_ENTRYPOINT $eafd
JumpEngine:
	; the top of the stack is 1 less than the address of the table
	SEC   ; to rotate a 1 into the LSB, set the carry
	ROL A ; Each entry is 2 bytes, so multiply A by two to get the offset
	TAY   ; now A is freed up and Y has the offset, which will be useful later
; get the address of the jump table
	PLA ; low byte of the jump table address
	STA $00
	PLA ; high byte of the jump table address
	STA $01
; post-indexed indirect load of the entry in the jump table
	LDA ($00),Y
	TAX
	INY
	LDA ($00),Y
	STX $00
	STA $01
; (indirect) jump!
	JMP ($00)

; Read Family Basic Keyboard expansion
API_ENTRYPOINT $eb13
ReadKeyboard:
	JMP ReadKeyboardImpl

INCLUDE loadtileset.asm

; Some kind of logic that some games use. (detail is under analysis)
; Parameters: $00-$01 Pointer to structure... ?
; Affects: A, X, Y, $02, $03, $04, $05, $06, $07, $08, $09
API_ENTRYPOINT $ec22
UploadObject:
	JMP UploadObjectImpl

API_ENTRYPOINT $ee17
StartMotor:
	JMP StartMotorImpl

; private functions

INCLUDE vramstructwrite_impl.asm
INCLUDE loadtileset_impl.asm

; Restore full PPU state after ordinary RAM<->VRAM helper routines.
;
; This helper intentionally waits for VBlank before rewriting scroll and
; rendering state. For non-disk VRAM APIs that is the conservative choice:
; restoring PPUSCROLL/PPUCTRL/PPUMASK mid-frame can produce visible tearing, and
; there is no moving external data stream that can be lost while waiting.
;
; Do not reuse this helper for disk block reads into VRAM. While the CPU waits
; for VBlank, the FDS drive can continue moving through CRC bytes, gaps, and the
; next block-start mark. See RestorePpuStateAfterDiskVram below.
RestorePpuStateAfterVram:
	LDA $0F
	STA ZP_PPUCTRL
@waitForVblank:
	LDA PPUSTATUS ; wait for a safe point and reset PPU's "w" register to 0
	BPL @waitForVblank
	LDA ZP_PPUSCROLL1
	STA PPUSCROLL
	LDA ZP_PPUSCROLL2
	STA PPUSCROLL
	LDA $0F
	STA PPUCTRL
	LDA $0D
	STA ZP_PPUMASK
	STA PPUMASK
	RTS

; Restore full PPU state after a disk data block was loaded into VRAM.
;
; This is deliberately almost the same register sequence as
; RestorePpuStateAfterVram, but without the VBlank polling loop. The difference
; is essential for low-level disk loaders:
;
; - Reading PPUSTATUS once is still required because it resets the PPU write
;   latch ("w") before the two PPUSCROLL writes.
; - Waiting for PPUSTATUS.7 would add up to one full frame of delay.
; - During that delay the disk adapter/drive stream is not paused by the CPU.
;   $4030/$4031 service transfer flags and IRQ state; they do not rewind or
;   hold the disk head at the next block.
; - Games can chain low-level FileMatchTest/LoadData/CheckBlockType calls while
;   the motor is running. Doki Doki Panic side B is the publicly documented
;   compatibility case: its loader continues past the declared file count to
;   include the hidden DUMMY-DT block pair. If this routine waits for VBlank,
;   the stream can advance past the next block header and the game reports
;   ERR 28.
;
; The caller keeps CPU IRQs masked while this runs. This routine only restores
; the mirrored PPU state:
;
; - $0F contains the caller-visible PPUCTRL value saved by ReadDataToVram.
; - $0D contains the caller-visible PPUMASK value saved by ReadDataToVram.
; - ZP_PPUSCROLL1/ZP_PPUSCROLL2 hold the scroll pair to rewrite after
;   PPUSTATUS resets the latch.
;
; Tradeoff: rendering can be re-enabled outside VBlank. That is preferable for
; this path because a brief visual timing difference is less harmful than
; losing disk-stream alignment and failing the load.
RestorePpuStateAfterDiskVram:
	LDA $0F
	STA ZP_PPUCTRL
	LDA PPUSTATUS ; reset PPU's "w" register to 0 without waiting
	LDA ZP_PPUSCROLL1
	STA PPUSCROLL
	LDA ZP_PPUSCROLL2
	STA PPUSCROLL
	LDA $0F
	STA PPUCTRL
	LDA $0D
	STA ZP_PPUMASK
	STA PPUMASK
	RTS

RestorePpuScrollAndCtrlAfterVram:
	LDA $0F
	STA ZP_PPUCTRL
	LDA PPUSTATUS ; reset PPU's "w" register to 0
	LDA ZP_PPUSCROLL1
	STA PPUSCROLL
	LDA ZP_PPUSCROLL2
	STA PPUSCROLL
	LDA $0F
	STA PPUCTRL
	RTS

; Checks whether the little-endian address provided in ($02) plus the offset in
; $04 is in the range $3Fxx (or one of its mirrors). Checks the current PPU
; increment mode to do the correct arithmetic. If the current PPU address is in
; the palette, reset to $0000. Assumes that the PPUADDR latch is currently
; clear.
; Parameters: $00-$01 = PPU address, $02 = offset
; Affects: A, X, Y
PreventPalettePpuAddr:
	LDA #%00000100 ; increment mode flag bit test
	AND ZP_PPUCTRL
	BEQ @incr1
	LDA $02 ; low address byte
	LDY $03 ; high address byte
	LDX $04 ; offset
	BEQ @check ; if the offset is 0, jump straight to the check
@incr32:
	CLC
	ADC #32 ; for (X = $04; X != 0; X--) $02,$03 += 32;
	BCC @nextiter
	INY
@nextiter:
	DEX
	BNE @incr32
	BEQ @check
@incr1:
	LDA $02  ; low address byte
	LDY $03  ; high address byte
	CLC
	ADC $04  ; add length to low address byte
	BCC @check
	INY ; add C to high address byte
@check:
	TYA
	AND #$3F ; we might be in the mirror $7Fxx range instead of $3Fxx
	CMP #$3F ; now check for exactly $3F
	BNE @done
	LDA #0 ; reset PPUADDR to 0 to get it out of the palette area
	STA PPUADDR
	STA PPUADDR
@done:
	RTS

; Increment the write position in X and check if that would overflow the VRAM
; write buffer. Used by PrepareVRAMString(s).
IncrementWriteIndex:
	INX
	CPX $300
	BCC @doneIncrementWriteIndex
	PLA
	PLA
	LDX $301
	LDA #$FF
	STA $302,X
	LDA #1
@doneIncrementWriteIndex:
	RTS

INCLUDE reset.asm
INCLUDE diskio_private.asm

; the hard-coded interrupt vectors at the end of ROM
API_ENTRYPOINT $fffa
	DW NMI
	DW RESET
	DW IRQ
