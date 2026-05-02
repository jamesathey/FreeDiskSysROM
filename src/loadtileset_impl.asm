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

LoadTilesetImpl:
    STA $02       ; store flags until we need them
    STY $03       ; preserve high VRAM address across FetchDirectPtr
    STX $04       ; preserve tile count across FetchDirectPtr
    JSR FetchDirectPtr

    LDA ZP_PPUCTRL
    PHA
    AND #%01111011 ; disable NMIs and set increment mode to 1
    STA ZP_PPUCTRL
    STA PPUCTRL

    LDA ZP_PPUMASK
    PHA
    AND #%11100111 ; disable rendering so PPUDATA writes are accepted
    STA ZP_PPUMASK
    STA PPUMASK

    LDA PPUSTATUS ; clear PPU address latch
    LDA $03
    STA PPUADDR   ; set high byte of PPU address
    LDA $02
    AND #$F0
    STA PPUADDR   ; set low byte of VRAM address
    LDA $04
    STA $03       ; store length

    LDA #0
    TAY            ; Y = 0, start at beginning of buffer
    LSR $02
    BCC @fillClear
    LDA #$FF
@fillClear:
    STA $04        ; save fill byte

    LSR $02        ; shift the transfer direction into the carry flag
    BCC @writeMode
    LDA PPUDATA    ; read and throw away a byte, to prime the PPU read buffer
@writeMode:
    LDA #%00000011 ; mask the lowest two bits, where the mode has been shifted to
    AND $02
    BEQ @mode0
    PHP            ; mode selection uses carry, so preserve the direction
    CMP #2
    BEQ @mode2 ; if (mode == 2)
    BCC @mode1 ; if (mode < 2)

@mode3:
    PLP
@mode3loop:
    JSR Write8XOR
    LDY #0         ; Read the same data
    JSR Copy8
    JSR AdvanceTileBy8
    BNE @mode3loop
    BEQ @done

@mode0:
@mode0loop:
    JSR Copy8
    JSR Copy8
    LDA #16
    JSR AdvanceTileByA
    BNE @mode0loop
    BEQ @done

@mode1:
    PLP
@mode1loop:
    JSR Copy8
    JSR Fill8
    JSR AdvanceTileBy8
    BNE @mode1loop
    BEQ @done

@mode2:
    PLP
@mode2loop:
    JSR Fill8
    JSR Copy8
    JSR AdvanceTileBy8
    BNE @mode2loop
@done:
    PLA
    STA ZP_PPUMASK
    STA PPUMASK
    PLA
    STA ZP_PPUCTRL
    STA PPUCTRL
    RTS
