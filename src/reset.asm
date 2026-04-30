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

;[$0102]/[$0103]: PC action on reset
;($DFFC):         disk game reset vector     (if [$0102] = $35, and [$0103] = $53 or $AC)
RESET_ACTION_1 EQU $0102
RESET_ACTION_2 EQU $0103
DISK_RESET_VEC EQU $DFFC


RESET:
    SEI ; disable interrupts
    CLD ; clear decimal mode flag, which doesn't work on the 2A03 anyway
    LDX #$FF
    TXS

    LDA #$C0
    STA JOYPAD2

    ; don't allow NMIs until we're ready
    LDY #$00
    STY ZP_PPUCTRL
    STY PPUCTRL

    ; disable rendering, but enable left 8 pixels
    LDA #$06
    STA ZP_PPUMASK
    STA PPUMASK

    ; clear disk I/O and IRQs, then enable disk/sound I/O for BIOS services
    STY IRQCTRL
    STY MASTERIO
    LDA #$83
    STA MASTERIO

    ; the PPU takes a while to warm up. Wait for at least 2 VBlanks before
    ; trying to set the scroll registers
    LDX #2
@waitForVBL:
    LDA PPUSTATUS
    BPL @waitForVBL
    DEX
    BNE @waitForVBL

    ; clear the scroll registers
    LDA #0
    STA ZP_PPUSCROLL1
    STA PPUSCROLL
    STA ZP_PPUSCROLL2
    STA PPUSCROLL

    ; nothing has been written to the joypads or expansion port
    STA ZP_JOYPAD1

    LDA #$2E
    STA ZP_FDSCTRL
    STA FDSCTRL

    LDA #$FF
    STA ZP_EXTCONN
    STA EXTCONNWR

    LDA #$C0
    STA NMI_ACTION

    ; prepare the VRAM buffer
    LDA #$7D ; initial write buffer found at $302-$37F
    STA $300
    LDA #0
    STA $301
    LDA #$80 ; "end" opcode for the write buffer
    STA $302

    LDA RESET_ACTION_1
    CMP #$35
    BNE @coldBoot
    LDA RESET_ACTION_2
    CMP #$53
    BEQ @gameReset
    CMP #$AC
    BEQ @gameReset

@coldBoot:
@waitForDisk:
    LDA DRIVESTATUS
    AND #DISK_NOT_SET
    BNE @waitForDisk

    JSR LoadFiles
    DW BootDiskID
    DW BootFileList
    BEQ @bootLoaded
@bootError:
    JMP @bootError

@bootLoaded:
    LDA #$35
    STA RESET_ACTION_1
    LDA #$AC
    STA RESET_ACTION_2

@gameReset:
    ; Keep NMIs disabled while boot files install the game's vectors at
    ; $DFF6-$DFFF. Some boot loaders deliberately enable NMI by loading a byte
    ; into PPUCTRL after those vectors are in place.
    LDA #$80
    STA ZP_PPUCTRL
    STA PPUCTRL
    CLI
    JMP (DISK_RESET_VEC)

BootDiskID:
    DB $FF,$FF,$FF,$FF,$FF,$FF,$00,$00,$FF,$FF
BootFileList:
    DB $FF
