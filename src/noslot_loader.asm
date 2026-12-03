; Final ChessCard port, no-slot version (NOSLOT_PLAN.md, design A): loader program, started from the Chameleon's
; file browser (RETURN on the .prg, usually inside a .d64). No cartridge slot is used: the loader builds the
; cartridge image itself in Chameleon memory and switches the Chameleon's EasyFlash emulation on for it (CFGCRT
; $D0F0 = $20, MMU slot $13 = cartridge ROM, slot $12 = cartridge RAM), as the probe (probe_ef.asm) showed works.
; From then on everything runs exactly as with the .crt (glue, UI patches unchanged).
;
; Chameleon memory (all inside the 960 KB the manual lists as free for programs):
;   CART  $0C0000  EasyFlash image, banks 0-8 (bank n: ROML at +n*$4000, ROMH at +$2000); used: bank 0 (empty,
;                  Ultimax vectors), banks 1-2 (UI), bank 8 (settings log, empty)
;   CRAM  $0E8000  EasyFlash RAM ($DF00-$DFFF)
;   BASE  $0F0000  engine RAM pages (+$0000, +$1000), engine image (+$2000..+$9FFF), swap blocks (+$A000, +$B000),
;                  private page for G_SAVE (+$C000), as the .crt loader sets them up
;
; The packed parts follow this code in the .prg (up to $CFFF). Each part is unpacked by unlz (format: tools/lz.py)
; through an 8 KB window at $E000 (MMU slots 14, 15) straight into Chameleon memory; the glue page is the last part
; and goes directly to $7000 (its packed bytes lie above $8000, so everything it overwrites is already used).
; The loader runs with $01 = $35 (I/O, RAM at $A000-$BFFF and $E000-$FFFF) and interrupts off, turbo on. All of it
; stays below $1000: the EasyFlash starts in Ultimax mode, where only $0000-$0FFF of the C64 RAM is visible.
;
; tools/build_noslot.py fills in the part table (marker below) and appends the packed data.

CFGENA  = $D0FE
CFGMMU  = $D0FA
CFGTUR  = $D0F3
CFGCRT  = $D0F0
MMUSLT  = $D0AF
MMUA0   = $D0A0
EF_BANK = $DE00
EF_CTRL = $DE02
START   = $702A
MMU_U   = $7F90
MMU_E   = $7FB8
MMU_Z   = $7F00
CART2   = $0C               ; CART = $0C0000 (A2 byte)
CRAM1   = $80               ; CRAM = $0E8000
CRAM2   = $0E
BASE2   = $0F               ; BASE = $0F0000

SRC     = $F0               ; zero page (free at this point)
DST     = $F2
END     = $F4
LEN     = $F6
CP      = $F8
BITS    = $FA
OFFL    = $FB
OFFH    = $FC
TBL     = $FD
TG1     = $E0               ; window target A1, A2, A3 (A0 = 0)
TG2     = $E1
TG3     = $E2
KIND    = $E3
PLEN    = $E4
P6      = $E6
P7      = $E7

* = $0801
        .byte $0B, $08, $0A, $00, $9E, $32, $30, $36, $31, $00, $00, $00   ; 10 SYS2061
* = $080D
start:
        SEI
        CLD
        LDX #$FF
        TXS
        LDA #$2F
        STA $00
        LDA #$37
        STA $01
        LDA #$7F
        STA $DC0D
        STA $DD0D
        LDA $DC0D
        LDA $DD0D
        LDA #0
        STA $D01A
        LDA #$FF
        STA $D019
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
        LDA CFGMMU              ; MMU registers at $D0A0-$D0AF
        ORA #$02
        STA CFGMMU
        LDA #0                  ; no cartridge (FC3 or whatever is active): all C64 RAM visible
        STA CFGCRT
        LDA #$80                ; turbo on, no speed limit, auto speed (slow on IEC access) on
        STA CFGTUR
        LDA #$35
        STA $01
        LDA #0                  ; black screen while unpacking
        STA $D011
        STA $D020

; ---- UI view MMU offsets of slots 4, 5, 8..15 (-> MMU_U later) and 6 (-> MMU_Z)
        LDX #0
        LDY #0
rd_l:
        LDA mmu_slots,Y
        STA MMUSLT
        LDA MMUA0
        STA SAVU,X
        LDA MMUA0+1
        STA SAVU+1,X
        LDA MMUA0+2
        STA SAVU+2,X
        LDA MMUA0+3
        STA SAVU+3,X
        INX
        INX
        INX
        INX
        INY
        CPY #11
        BNE rd_l

; ---- parts
        LDA #<parts
        STA TBL
        LDA #>parts
        STA TBL+1
pt_loop:
        LDY #0
        LDA (TBL),Y
        BNE pt_go
        JMP pt_done
pt_go:
        STA KIND
        INY
        LDA (TBL),Y
        STA TG1
        INY
        LDA (TBL),Y
        STA TG2
        INY
        LDA (TBL),Y
        STA TG3
        INY
        LDA (TBL),Y
        STA PLEN
        INY
        LDA (TBL),Y
        STA PLEN+1
        INY
        LDA (TBL),Y
        STA P6
        INY
        LDA (TBL),Y
        STA P7
        LDA KIND
        CMP #2
        BEQ k_direct
        JSR map_win             ; kinds 1, 3, 4 use the window
        LDA KIND
        CMP #1
        BEQ k_unpack
        CMP #3
        BEQ k_fill
        JSR gen_swap            ; kind 4: zero-page swap block, P6 = save page, P7 = load page
        JMP pt_next
k_fill:                         ; kind 3: P6 = value, PLEN+1 = pages
        LDA P6
        LDX PLEN+1
        JSR fill
        JMP pt_next
k_direct:                       ; kind 2: unpack to the C64 address TG1/TG2
        LDA TG1
        STA DST
        LDA TG2
        STA DST+1
k_unpack:                       ; kind 1: unpack P6/P7 -> DST, PLEN bytes
        LDA P6
        STA SRC
        LDA P7
        STA SRC+1
        CLC
        LDA DST
        ADC PLEN
        STA END
        LDA DST+1
        ADC PLEN+1
        STA END+1
        JSR unlz
pt_next:
        CLC
        LDA TBL
        ADC #8
        STA TBL
        BCC pt_l2
        INC TBL+1
pt_l2:
        JMP pt_loop
pt_done:

; ---- bank 0 ROMH, seen at $E000-$FFFF in Ultimax mode (where the EasyFlash starts, also after a reset if the
; Chameleon keeps our cartridge type): NMI/IRQ -> an RTI at $FFF0; reset -> rstub at $E000, which copies a
; trampoline to $0200 that switches the cartridge emulation off and runs the KERNAL reset (BASIC, no cartridge)
        LDA #$20
        STA TG1
        LDA #CART2
        STA TG2
        LDA #0
        STA TG3
        JSR map_win             ; window = CART + $2000 = bank 0 ROMH
        LDX #18
rs_l:
        LDA rstub,X
        STA $E000,X
        DEX
        BPL rs_l
        LDX #12
rt_l:
        LDA rtramp,X
        STA $E020,X
        DEX
        BPL rt_l
        LDA #$40
        STA $FFF0
        LDX #5
uv_l:
        LDA uvec,X
        STA $FFFA,X
        DEX
        BPL uv_l
; ---- window back to the UI's memory
        LDA #14
        LDX #32                 ; slot 14 = entry 8 of SAVU
        JSR slot_ui
        LDA #15
        LDX #36                 ; slot 15 = entry 9
        JSR slot_ui

; ---- MMU tables in the glue page (as the .crt loader fills them)
        LDX #39
mu_l:
        LDA SAVU,X
        STA MMU_U,X
        DEX
        BPL mu_l
        LDX #0                  ; engine view: slot 4 -> BASE, 5 -> BASE+$1000, 8..15 -> BASE+$2000..$9000
        LDY #0
me_l:
        LDA #0
        STA MMU_E,X
        TYA
        ASL A
        ASL A
        ASL A
        ASL A
        STA MMU_E+1,X
        LDA #BASE2
        STA MMU_E+2,X
        LDA #0
        STA MMU_E+3,X
        INX
        INX
        INX
        INX
        INY
        CPY #10
        BNE me_l
        LDX #3                  ; MMU_Z: +0 slot 6 UI offset, +4 BASE+$A000, +8 BASE+$B000
mz_l:
        LDA SAVU+40,X
        STA MMU_Z,X
        DEX
        BPL mz_l
        LDA #0
        STA MMU_Z+4
        STA MMU_Z+7
        STA MMU_Z+8
        STA MMU_Z+11
        LDA #$A0
        STA MMU_Z+5
        LDA #$B0
        STA MMU_Z+9
        LDA #BASE2
        STA MMU_Z+6
        STA MMU_Z+10

; ---- switch on our EasyFlash: slot $12 -> CRAM, slot $13 -> CART, CFGCRT = EasyFlash (starts in Ultimax)
        LDA #$12
        STA MMUSLT
        LDA #0
        STA MMUA0
        LDA #CRAM1
        STA MMUA0+1
        LDA #CRAM2
        STA MMUA0+2
        LDA #0
        STA MMUA0+3
        LDA #$13
        STA MMUSLT
        LDA #0
        STA MMUA0
        STA MMUA0+1
        LDA #CART2
        STA MMUA0+2
        LDA #0
        STA MMUA0+3
        LDA #$20
        STA CFGCRT
        LDA #$04                ; ROM off while the engine starts (as the .crt loader does)
        STA EF_CTRL
        LDA #0
        STA EF_BANK
        LDA #$37
        STA $01

; ---- start the engine (runs its reset code until it waits for the UI), then boot the UI
        JSR START
        LDA #$1B
        STA $D011
        LDA #1
        STA EF_BANK
        LDA #$07
        STA EF_CTRL
        LDA #$37
        STA $01
        JMP ($FFFC)             ; KERNAL reset: finds the UI's CBM80 at $8004

; ---- helpers
map_win:                        ; slots 14, 15 -> TG1..3 (A0 = 0), +$1000; DST = $E000
        LDA #14
        STA MMUSLT
        LDA #0
        STA MMUA0
        LDA TG1
        STA MMUA0+1
        LDA TG2
        STA MMUA0+2
        LDA TG3
        STA MMUA0+3
        LDA #15
        STA MMUSLT
        LDA #0
        STA MMUA0
        LDA TG1
        CLC
        ADC #$10
        STA MMUA0+1
        LDA TG2
        ADC #0
        STA MMUA0+2
        LDA TG3
        ADC #0
        STA MMUA0+3
        LDA #$00
        STA DST
        LDA #$E0
        STA DST+1
        RTS

slot_ui:                        ; A = slot, X = offset in SAVU
        STA MMUSLT
        LDA SAVU,X
        STA MMUA0
        LDA SAVU+1,X
        STA MMUA0+1
        LDA SAVU+2,X
        STA MMUA0+2
        LDA SAVU+3,X
        STA MMUA0+3
        RTS

fill:                           ; A = value, X = pages, from DST
        LDY #0
fl_l:
        STA (DST),Y
        INY
        BNE fl_l
        INC DST+1
        DEX
        BNE fl_l
        RTS

gen_swap:                       ; for b = 2..255: LDA b / STA save+b / LDA load+b / STA b; RTS (save/load pages P6/P7)
        LDX #2
gs_l:
        LDA #$A5
        JSR emit
        TXA
        JSR emit
        LDA #$8D
        JSR emit
        TXA
        JSR emit
        LDA P6
        JSR emit
        LDA #$AD
        JSR emit
        TXA
        JSR emit
        LDA P7
        JSR emit
        LDA #$85
        JSR emit
        TXA
        JSR emit
        INX
        BNE gs_l
        LDA #$60
emit:
        LDY #0
        STA (DST),Y
        INC DST
        BNE em_x
        INC DST+1
em_x:
        RTS

unlz:                           ; unpack SRC -> DST until DST = END (format: tools/lz.py)
        LDA #$80
        STA BITS
ul_next:
        LDA DST
        CMP END
        BNE ul_go
        LDA DST+1
        CMP END+1
        BNE ul_go
        RTS
ul_go:
        JSR getbit
        BCS ul_match
        JSR getbyte
        LDY #0
        STA (DST),Y
        INC DST
        BNE ul_next
        INC DST+1
        JMP ul_next
ul_match:                       ; length: Elias gamma of length-1
        LDX #0
ug_z:
        JSR getbit
        BCS ug_v
        INX
        BNE ug_z
ug_v:
        LDA #1
        STA LEN
        LDA #0
        STA LEN+1
ug_b:
        DEX
        BMI ug_d
        JSR getbit
        ROL LEN
        ROL LEN+1
        JMP ug_b
ug_d:
        INC LEN                 ; length = value + 1
        BNE uo
        INC LEN+1
uo:
        JSR getbyte             ; offset - 1: b < $80 -> b; else ((b & $7F) << 4 | 4 bits) + $80
        CMP #$80
        BCS uo_long
        STA OFFL
        LDA #0
        STA OFFH
        BEQ uo_sub
uo_long:
        AND #$7F
        STA OFFL
        LDA #0
        STA OFFH
        LDX #4
ul4:
        JSR getbit
        ROL OFFL
        ROL OFFH
        DEX
        BNE ul4
        LDA OFFL
        CLC
        ADC #$80
        STA OFFL
        BCC uo_sub
        INC OFFH
uo_sub:                         ; CP = DST - (offset - 1) - 1 = DST + ~(offset - 1)
        CLC
        LDA OFFL
        EOR #$FF
        ADC DST
        STA CP
        LDA OFFH
        EOR #$FF
        ADC DST+1
        STA CP+1
        LDY #0
uc_l:
        LDA (CP),Y
        STA (DST),Y
        INC CP
        BNE uc1
        INC CP+1
uc1:
        INC DST
        BNE uc2
        INC DST+1
uc2:
        LDA LEN
        BNE uc3
        DEC LEN+1
uc3:
        DEC LEN
        LDA LEN
        ORA LEN+1
        BNE uc_l
        JMP ul_next

getbyte:
        LDY #0
        LDA (SRC),Y
        INC SRC
        BNE gb_x
        INC SRC+1
gb_x:
        RTS
getbit:                         ; carry = next bit (MSB first; a new group byte when the old one is used up)
        ASL BITS
        BNE gt_x
        JSR getbyte
        SEC
        ROL A
        STA BITS
gt_x:
        RTS

mmu_slots:
        .byte 4, 5, 8, 9, 10, 11, 12, 13, 14, 15, 6
uvec:                           ; NMI -> $FFF0 (RTI), reset -> $E000 (rstub), IRQ -> $FFF0
        .byte $F0, $FF, $00, $E0, $F0, $FF
rstub:                          ; runs at $E000: SEI / LDX #$FF / TXS / CLD / copy $E020-$E02C to $0200 / JMP $0200
        .byte $78, $A2, $FF, $9A, $D8, $A2, $0C, $BD, $20, $E0, $9D, $00, $02, $CA, $10, $F7, $4C, $00, $02
rtramp:                         ; runs at $0200: LDA #$2A / STA $D0FE / LDA #0 / STA $D0F0 / JMP ($FFFC)
        .byte $A9, $2A, $8D, $FE, $D0, $A9, $00, $8D, $F0, $D0, $6C, $FC, $FF
SAVU:                           ; 11 slots x 4 bytes (slot 6 last)
        .byte 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        .byte 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
parts:                          ; 8 bytes each: kind, A1/A2/A3 (or C64 address), length, P6, P7; kind 0 ends
;@PARTS
LOADER_END:
