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

VRAMStructWriteImpl:
	LDA PPUSTATUS ; clear PPUADDR latch
	JSR FetchDirectPtr ; start of the buffer is now in ($00)
	LDA #0
	STA $05 ; count display-list call frames kept on the CPU stack
@buffer:
	LDY #0
@structure:
	LDA ($00),Y ; load high byte of destination PPU Address
	BPL @opcode ; >= $80 is the finish opcode
	JMP @done
@opcode:
	CMP #$4C    ; "call" opcode
	BEQ @jumpCall
	CMP #$60    ; "return" opcode
	BEQ @jumpReturn
	STA $03     ; save the high byte of the address (little endian)
	STA PPUADDR ; set the high byte of the initial address
	INY
	BNE @readLowAddr
	INC $01
@readLowAddr:

	LDA ($00),Y ; load low byte of destination PPU address
	STA $02     ; save the low byte of the address (little endian)
	STA PPUADDR ; set the low byte of the initial address
	INY
	BNE @readLength
	INC $01
@readLength:

	LDA ($00),Y ; load buffer length and flags from third byte
	TAX
	AND #%00111111 ; if bits 0-5 are all zero (length of 0), then the length is really 64
	BNE @savelength
	LDA #64
@savelength:
	STA $04     ; save the length so we can check later for PPUADDR in the palette
	INY
	BNE @setMode
	INC $01
@setMode:
	TXA
	BMI @incr32 ; if bit 7 set, increment mode is 32
	LDA ZP_PPUCTRL
	AND #%11111011 ; Address increment of 1
	JMP @setincr
@incr32:
	LDA ZP_PPUCTRL
	ORA #%00000100 ; Address increment of 32
@setincr:
	STA PPUCTRL
	STA ZP_PPUCTRL
	TXA
	AND #%01000000 ; check the mode flag
	BEQ @copy
	; must be fill then

@fill:
	LDX $04
	LDA ($00),Y
	INY
	BNE @fillloop
	INC $01
@fillloop:
	STA PPUDATA
	DEX
	BNE @fillloop
	BEQ @structure ; this structure is done, so move onto the next one

@copy:
	LDX $04
@copyloop:
	LDA ($00),Y
	STA PPUDATA
	INY
	BNE @copyContinue
	INC $01
@copyContinue:
	DEX
	BNE @copyloop
	BEQ @structure ; this structure is done, so move onto the next one

@jumpCall:
	JMP @call

@jumpReturn:
	JMP @return

@call:
	INY
	BNE @readCallLow
	INC $01
@readCallLow:
	LDA ($00),Y ; get low address byte of substructure
	TAX ; hold onto that low byte
	INY
	BNE @readCallHigh
	INC $01
@readCallHigh:
	LDA ($00),Y ; get high address byte of substructure
	STA $02 ; temporarily save the high address byte of the substructure
	INY
	BNE @pushreturn
	INC $01
@pushreturn:
	LDA $01
	PHA ; preserve the high address byte on the stack
	LDA $00
	PHA ; preserve the low address byte on the stack
	TYA
	PHA ; push the Y index onto the stack
	INC $05
	STX $00 ; write the address of the substructure
	LDA $02
	STA $01
	JMP @buffer

@return:
	LDA $05
	BEQ @done
	PLA ; restore the Y index
	TAY
	PLA ; restore the low address byte
	STA $00
	PLA ; restore the high address byte
	STA $01
	DEC $05
	JMP @structure

@done:
	LDA $05
	BEQ @finish
@unwind:
	PLA
	PLA
	PLA
	DEC $05
	BNE @unwind
@finish:
	JSR PreventPalettePpuAddr
	RTS
