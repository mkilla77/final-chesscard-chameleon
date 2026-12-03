; EasyFlash loader (runs at $0800): sets up the Chameleon, copies glue and engine, starts the engine, boots the UI.
;
; EasyFlash banks: 1-2 UI, 3-4 engine (card ROM 3.6), 5-6 engine (card ROM 1.5), 7 glue ($7000-$7FFF image at
; ROML $8000) and the two zero-page swap blocks (ROML $9000 ZP->engine, ROMH $A000 ZP->UI).
; Engine memory (Chameleon physical): BASE+$0000 engine RAM page $40, +$1000 page $50, +$2000..$9000 engine image
; $8000-$FFFF, +$A000 / +$B000 the swap blocks. BASE = $0F0000 (inside the 960 KB the manual lists as free) unless
; the cartridge's own ROM slot points into the low megabyte; then BASE = $1F00000 (REU area; the REU stays off).

EF_BANK = $DE00
EF_CTRL = $DE02
CFGENA  = $D0FE
CFGMMU  = $D0FA
CFGTUR  = $D0F3
MMUSLT  = $D0AF
MMUA0   = $D0A0
START   = $702A
MMU_U   = $7F90
MMU_E   = $7FB8
MMU_Z   = $7F00
PSRC    = $FB               ; zero-page pointers (free at boot)
PDST    = $FD
BASE0   = $F0               ; engine base: A0..A3
ENGBANK = $F4
TMPB    = $F5

* = $0800
        LDA #$2F
        STA $00
        LDA #$37
        STA $01
        LDA #$2A                ; Chameleon present?
        STA CFGENA
        LDA CFGENA
        CMP #$FF
        BNE cham_ok
        LDA #2                  ; no Chameleon: red border, stop
        STA $D020
nocham:
        JMP nocham
cham_ok:
        LDA CFGMMU              ; map the MMU registers at $D0A0-$D0AF
        ORA #$02
        STA CFGMMU
; ---- the slots the port moves (4, 5, 6, 8-15) back to the C64's standard map ($k000). A reset (the red button)
; during the engine's turn leaves them on engine memory, and the MMU keeps its state through a reset.
        LDY #0
id_l:
        LDA mmu_slots,Y
        JSR slot_std
        INY
        CPY #10
        BNE id_l
        LDA #6
        JSR slot_std

; ---- which engine: card ROM 1.5 if "1" is held, else 3.6
        LDA #$FF
        STA $DC02
        LDA #$00
        STA $DC03
        LDA #$7F                ; column 7
        STA $DC00
        LDA $DC01
        LDX #3
        AND #$01                ; row 0 = "1"
        BNE eng_set
        LDX #5
eng_set:
        STX ENGBANK
        LDA #$FF
        STA $DC00

; ---- glue: EasyFlash bank 7 ($8000-$8FFF) -> $7000-$7FFF
        LDA #7
        STA EF_BANK
        LDA #$07
        STA EF_CTRL
        LDA #$80
        LDX #$70
        LDY #16
        JSR copy_pages

; ---- MMU tables: UI view = current offsets of slots 4,5,8..15
        LDX #0
        LDY #0
rd_l:
        LDA mmu_slots,Y
        STA MMUSLT
        LDA MMUA0
        STA MMU_U,X
        LDA MMUA0+1
        STA MMU_U+1,X
        LDA MMUA0+2
        STA MMU_U+2,X
        LDA MMUA0+3
        STA MMU_U+3,X
        INX
        INX
        INX
        INX
        INY
        CPY #10
        BNE rd_l

; ---- engine base: $0F6000, or $1F00000 if the cartridge ROM slot ($13) lies in the low megabyte
        LDA #0
        STA BASE0
        LDA #$00
        STA BASE0+1
        LDA #$0F
        STA BASE0+2
        LDA #$00
        STA BASE0+3
        LDA #$13
        STA MMUSLT
        LDA MMUA0+3
        BNE base_ok
        LDA MMUA0+2
        CMP #$10
        BCS base_ok
        LDA #$00                ; cartridge image in the low megabyte: use the REU area
        STA BASE0+1
        LDA #$F0
        STA BASE0+2
        LDA #$01
        STA BASE0+3
base_ok:

; ---- MMU table for the engine view: slot 4 -> BASE, 5 -> BASE+$1000, 8..15 -> BASE+$2000..$9000
        LDX #0
        LDY #0
me_l:
        LDA BASE0               ; A0 (always 0 here)
        STA MMU_E,X
        TYA                     ; page number in the engine area: 0,1 for slots 4,5; 2..9 for slots 8..15
        ASL A
        ASL A
        ASL A
        ASL A
        CLC
        ADC BASE0+1
        STA MMU_E+1,X
        LDA BASE0+2
        ADC #0
        STA MMU_E+2,X
        LDA BASE0+3
        ADC #0
        STA MMU_E+3,X
        INX
        INX
        INX
        INX
        INY
        CPY #10
        BNE me_l

; ---- zero-page swap blocks: slot 6 offsets for UI memory and the two blocks (BASE+$A000, +$B000)
        LDA #6
        STA MMUSLT
        LDX #0
z6_l:
        LDA MMUA0,X
        STA MMU_Z,X
        INX
        CPX #4
        BNE z6_l
        LDA BASE0
        STA MMU_Z+4
        STA MMU_Z+8
        LDA BASE0+1
        CLC
        ADC #$A0
        STA MMU_Z+5
        LDA BASE0+2
        ADC #0
        STA MMU_Z+6
        LDA BASE0+3
        ADC #0
        STA MMU_Z+7
        LDA BASE0+1
        CLC
        ADC #$B0
        STA MMU_Z+9
        LDA BASE0+2
        ADC #0
        STA MMU_Z+10
        LDA BASE0+3
        ADC #0
        STA MMU_Z+11
        LDA #7                  ; copy the blocks from EasyFlash bank 7
        STA EF_BANK
        LDY #10
        JSR win_engine
        LDA #$90
        LDX #$40
        LDY #16
        JSR copy_pages
        LDY #11
        JSR win_engine
        LDA #$A0
        LDX #$40
        LDY #16
        JSR copy_pages

; ---- engine RAM pages: zero (window: slot 4)
        LDY #0
        JSR win_engine          ; slot 4 -> engine page 0
        JSR zero_4k
        LDY #1
        JSR win_engine
        JSR zero_4k
; ---- engine image: 8 pages from EasyFlash banks ENGBANK, ENGBANK+1
        LDA #0
        STA TMPB                ; image page 0..7
img_l:
        LDA TMPB
        LSR A
        LSR A
        CLC
        ADC ENGBANK
        STA EF_BANK
        LDA TMPB
        CLC
        ADC #2
        TAY
        JSR win_engine          ; slot 4 -> engine page TMPB+2
        LDA TMPB
        AND #$03
        ASL A
        ASL A
        ASL A
        ASL A
        CLC
        ADC #$80                ; source page in the cartridge window
        LDX #$40
        LDY #16
        JSR copy_pages
        INC TMPB
        LDA TMPB
        CMP #8
        BNE img_l
        JSR win_ui              ; slot 4 back to UI memory

; ---- start the engine (runs its reset code until it waits for the UI), then turbo on and boot the UI
        LDA #$04
        STA EF_CTRL
        JSR START
        LDA #$80                ; turbo on, no speed limit, auto speed (slow on IEC access) on
        STA CFGTUR
        LDA #1
        STA EF_BANK
        LDA #$07
        STA EF_CTRL
        LDA #$37
        STA $01
        JMP ($FFFC)             ; KERNAL reset: finds the UI's CBM80 at $8004

; ---- helpers
copy_pages:                     ; A = source page, X = destination page, Y = pages
        STA PSRC+1
        STX PDST+1
        STY TMPB+1
        LDA #0
        STA PSRC
        STA PDST
        TAY
cp_l:
        LDA (PSRC),Y
        STA (PDST),Y
        INY
        BNE cp_l
        INC PSRC+1
        INC PDST+1
        DEC TMPB+1
        BNE cp_l
        RTS
zero_4k:
        LDA #$40
        STA PDST+1
        LDA #0
        STA PDST
        LDX #16
        TAY
z_l:
        STA (PDST),Y
        INY
        BNE z_l
        INC PDST+1
        DEX
        BNE z_l
        RTS
win_engine:                     ; slot 4 -> engine area page Y (offset BASE + Y*$1000)
        LDA #4
        STA MMUSLT
        LDA BASE0
        STA MMUA0
        TYA
        ASL A
        ASL A
        ASL A
        ASL A
        CLC
        ADC BASE0+1
        STA MMUA0+1
        LDA BASE0+2
        ADC #0
        STA MMUA0+2
        LDA BASE0+3
        ADC #0
        STA MMUA0+3
        RTS
win_ui:
        LDA #4
        STA MMUSLT
        LDA MMU_U
        STA MMUA0
        LDA MMU_U+1
        STA MMUA0+1
        LDA MMU_U+2
        STA MMUA0+2
        LDA MMU_U+3
        STA MMUA0+3
        RTS
slot_std:                       ; MMU slot A -> offset A * $1000 (the C64's own RAM)
        STA MMUSLT
        PHA
        LDA #0
        STA MMUA0
        PLA
        ASL A
        ASL A
        ASL A
        ASL A
        STA MMUA0+1
        LDA #0
        STA MMUA0+2
        STA MMUA0+3
        RTS
mmu_slots:
        .byte 4, 5, 8, 9, 10, 11, 12, 13, 14, 15
