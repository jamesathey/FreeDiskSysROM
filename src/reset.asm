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

LOADING_FONT_TILE_COUNT EQU 37
LOADING_TILE_A EQU 10
LOADING_TILE_D EQU 13
LOADING_TILE_G EQU 16
LOADING_TILE_I EQU 18
LOADING_TILE_L EQU 21
LOADING_TILE_N EQU 23
LOADING_TILE_O EQU 24
LOADING_TILE_W EQU 32
LOADING_TILE_SPACE EQU 36
LOADING_TEXT_LEN EQU 11
LOADING_TEXT_VRAM_HI EQU $21
LOADING_TEXT_VRAM_LO EQU $CA


RESET:
    SEI ; disable interrupts
    CLD ; clear decimal mode flag, which doesn't work on the 2A03 anyway
    LDX #$FF
    TXS

    ; Compatibility assumption: cold boot clears the program work areas while
    ; leaving BIOS-owned reset/NMI control bytes intact.
    LDA #0
    TAX
@clearZeroPage:
    STA $00,X
    INX
    CPX #$F9
    BCC @clearZeroPage

    LDX #$04
@clearStackPage:
    STA $0100,X
    INX
    BNE @clearStackPage

    LDA #$FF
@clearOamBuffer:
    STA $0200,X
    INX
    BNE @clearOamBuffer

    LDA #0
@clearWorkRam:
    STA $0300,X
    STA $0400,X
    STA $0500,X
    STA $0600,X
    STA $0700,X
    INX
    BNE @clearWorkRam

    LDA #0
    STA DMC_FREQ

    LDA #$C0
    STA JOYPAD2
    LDA #$0F
    STA APUSTATUS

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

    ; Match the documented BIOS audio reset state before the game starts
    LDA #$80
    STA FDS_VOLENV
    LDA #$E8
    STA FDS_ENVSPEED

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

    LDA #$80
    STA IRQ_ACTION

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
    JSR DrawLoadingScreen
    LDA #0
    LDX #$04
@clearStackAfterLoadingScreen:
    STA $0100,X
    INX
    BNE @clearStackAfterLoadingScreen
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
    JSR HideLoadingScreen
    LDA #$35
    STA RESET_ACTION_1
    LDA #$AC
    STA RESET_ACTION_2

@gameReset:
    ; Set documented PPUCTRL reset state: sprite CHR at $1000, BG CHR at $0000,
    ; increment +1, 8x8 sprites, NMI disabled. NesdevWiki: "$FF = $10 on reset".
    LDA #$10
    STA ZP_PPUCTRL
    STA PPUCTRL
    ; Leave NMI disabled until the game reset handler finishes its own early
    ; PPU and RAM initialization.
    CLI
    JMP (DISK_RESET_VEC)

BootDiskID:
    DB $FF,$FF,$FF,$FF,$FF,$FF,$00,$00,$FF,$FF
BootFileList:
    DB $FF

DrawLoadingScreen:
    ; FreeDiskSysROM-original boot affordance, not original BIOS behavior.
    ; Compatibility assumption: boot files do not depend on the pre-load VRAM
    ; contents, and the handoff restores the documented PPUMASK reset state.
    JSR WriteLoadingPalette
    JSR LoadLoadingFont
    JSR ClearLoadingNametable
    JSR WriteLoadingText
    JSR ResetLoadingScroll
    LDA #$0E ; black/white background text, rendering enabled, sprites off
    STA ZP_PPUMASK
    STA PPUMASK
    LDA #0
    STA $00
    STA $01
    STA $02
    RTS

HideLoadingScreen:
    LDA #$06
    STA ZP_PPUMASK
    STA PPUMASK
    JMP ClearPpuAddr

LoadLoadingFont:
    LDA ZP_PPUCTRL
    AND #%11111011
    STA ZP_PPUCTRL
    STA PPUCTRL
    LDA PPUSTATUS
    LDA #$00
    STA PPUADDR
    STA PPUADDR
    LDA #<Font1bpp
    STA $00
    LDA #>Font1bpp
    STA $01
    LDX #LOADING_FONT_TILE_COUNT
@tile:
    LDY #0
@lowPlane:
    LDA ($00),Y
    STA PPUDATA
    INY
    CPY #8
    BNE @lowPlane
    LDY #0
@highPlane:
    LDA ($00),Y
    STA PPUDATA
    INY
    CPY #8
    BNE @highPlane
    CLC
    LDA $00
    ADC #8
    STA $00
    BCC @nextTile
    INC $01
@nextTile:
    DEX
    BNE @tile
    RTS

ClearLoadingNametable:
    LDA #$20
    LDX #LOADING_TILE_SPACE
    LDY #$00
    JSR VRAMFill
    RTS

WriteLoadingPalette:
    LDA PPUSTATUS
    LDA #$3F
    STA PPUADDR
    LDA #$00
    STA PPUADDR
    LDX #0
@palette:
    LDA LoadingPalette,X
    STA PPUDATA
    INX
    CPX #4
    BNE @palette
    JMP ClearPpuAddr

WriteLoadingText:
    LDA PPUSTATUS
    LDA #LOADING_TEXT_VRAM_HI
    STA PPUADDR
    LDA #LOADING_TEXT_VRAM_LO
    STA PPUADDR
    LDX #0
@text:
    LDA LoadingText,X
    STA PPUDATA
    INX
    CPX #LOADING_TEXT_LEN
    BNE @text
    JMP ClearPpuAddr

ResetLoadingScroll:
    LDA PPUSTATUS
    LDA #0
    STA ZP_PPUSCROLL1
    STA PPUSCROLL
    STA ZP_PPUSCROLL2
    STA PPUSCROLL
    STA PPUCTRL
    STA ZP_PPUCTRL
    RTS

ClearPpuAddr:
    LDA PPUSTATUS
    LDA #0
    STA PPUADDR
    STA PPUADDR
    RTS

LoadingPalette:
    DB $0F,$30,$30,$30

LoadingText:
    DB LOADING_TILE_N,LOADING_TILE_O,LOADING_TILE_W,LOADING_TILE_SPACE,LOADING_TILE_L,LOADING_TILE_O
    DB LOADING_TILE_A,LOADING_TILE_D,LOADING_TILE_I,LOADING_TILE_N,LOADING_TILE_G
