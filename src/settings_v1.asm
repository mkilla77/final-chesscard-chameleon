; Final ChessCard port: settings kept in the cartridge flash (step 4c). Part of the glue page ($7600-$7AFF).
;
; The original saves settings as a disk file: DISK > SAVE SETTINGS writes 37 bytes ("TCCM2" + 32 bytes of the UI's
; zero page, routine $A0FA in UI bank 1) and LOAD SETTINGS / BOOT.SET read them back ($A09B). The port keeps the
; same record in the EasyFlash flash instead: bank 8 ROML, the first bank of a 64 KB sector (banks 8-15 ROML) that
; holds nothing else. Bank 8 is a log of 128 slots of 64 bytes:
;   [0] marker (written last)   [1..37] the record, as the file has it   [38] sum of [1..37]
; A save writes the first empty slot and erases the sector first when all slots are used. A load takes the last
; valid slot.
;
; Loading only reads the flash (bank 8 switched in at $8000), so power-on and LOAD SETTINGS never call a flash
; driver. Only saving does, through EAPI, the cartridge's flash driver at 00:1:1800. The Chameleon puts its own
; driver there when it loads the .crt; that driver is not published and may leave the Chameleon's config mode or
; unmap the MMU registers (version 1 of this file called it at every power-on, and TEST4 did not boot). So a save:
;   - parks the UI's $C000-$C2FF in a free 4 KB page of Chameleon memory (BASE+$C000, after the two zero-page swap
;     blocks) through MMU slot 4, then copies EAPI to $C000: the driver runs with the normal C64 memory layout,
;     as in any EasyFlash program;
;   - afterwards turns config mode, the MMU registers and turbo back on (as the loader set them) before any MMU
;     write, then brings the UI's $C000-$C2FF back and restores all the slots the port moves;
;   - shows its progress in the border while the driver runs (yellow: EAPIInit, light green: writing), so a hang
;     there can be told apart; the border colour is restored at the end.
; EAPI keeps its jump table and code in the EasyFlash RAM at $DF80-$DFFF, which nothing else in the port uses.
;
; Called from UI code (UI view, cartridge = the UI's bank in 16K mode). Interrupts stay masked from entry to exit:
; the UI's raster IRQ banks UI code in, and the engine only runs from glue calls, so neither can interfere. The
; cartridge bank and mode, $01 and the two zero-page bytes used as a pointer are restored on exit.

UI_BANK = $7F86
UI_MODE = $7F87
EF_BANK = $DE00
EF_CTRL = $DE02
MMU_Z   = $7F00             ; slot 6 offsets: +0 UI page, +4 = BASE+$A000 (swap block); BASE+$C000 = that + $2000
MMU_U   = $7F90             ; UI view offsets of slots 4, 5, 8-15 (4 bytes each, filled by the loader)
MMUSLT  = $D0AF
MMUA0   = $D0A0
CFGENA  = $D0FE
CFGMMU  = $D0FA
CFGTUR  = $D0F3
EAPI    = $C000             ; EAPI runs here (page aligned, up to 768 bytes); the UI's bytes are parked meanwhile
EAPI_SRC = $B800            ; 00:1:1800 as seen in 16K mode
PARK    = $4000             ; the private page as seen through slot 4
E_INIT  = $C014             ; EAPI + 20: EAPIInit
E_WRITE = $DF80             ; EAPIWriteFlash: A = value, X/Y = address ($8xxx/$9xxx = ROML)
E_ERASE = $DF83             ; EAPIEraseSector: A = bank, Y = $80 (ROML)
E_SETBANK = $DF86           ; EAPISetBank: A = bank
SBANK   = 8
MARK    = $53
RLEN    = 39                ; marker + 37 + sum
PTR     = $FB               ; UI zero page, saved and restored

* = $7600
        JMP g_save              ; $7600 G_SAVE  UI settings -> flash. C set = saved
        JMP g_load              ; $7603 G_LOAD  last saved settings -> UI. C set = loaded, clear = none saved

; ---------------------------------------------------------------- save
g_save:
        PHP
        SEI
        JSR enter
        JSR build
        JSR bank8
        JSR find_free           ; C set: no empty slot, erase first
        LDA #0
        ROL A
        STA NEED_ER
        LDA #0
        STA SAVED
        JSR park                ; UI $C000-$C2FF -> private page
        JSR eapi_on             ; EAPI -> $C000, EAPIInit, bank 8
        BCS gs_end
        LDA #13                 ; light green: writing
        STA $D020
        LDA NEED_ER
        BEQ gs_wr
        LDA #SBANK              ; all slots used: erase the sector, start again at slot 0
        LDY #$80
        JSR E_ERASE
        BCS gs_end
        LDA #SBANK
        JSR E_SETBANK
        LDA #$00
        STA SLO
        LDA #$80
        STA SHI
gs_wr:
        LDY #1                  ; record and sum first, marker last
gw_l:
        LDA REC,Y
        JSR wr_byte
        BCS gs_end
        INY
        CPY #RLEN
        BNE gw_l
        LDY #0
        LDA REC
        JSR wr_byte
        BCS gs_end
        LDA #1
        STA SAVED
gs_end:
        JSR cham_on             ; config mode, MMU registers, turbo: as the loader left them
        JSR unpark              ; private page -> UI $C000-$C2FF
        JSR ui_slots            ; every slot the port moves, in case the driver remapped one
        LDA SAVED
        BEQ gs_out
        JSR bank8               ; read it back
        JSR set_ptr
        LDY #RLEN-1
gv_l:
        LDA (PTR),Y
        CMP REC,Y
        BNE gs_bad
        DEY
        BPL gv_l
        BMI gs_out
gs_bad:
        LDA #0
        STA SAVED
gs_out:
        JSR leave
        PLP
        LDA SAVED
        CMP #1                  ; C set = saved
        RTS

; ---------------------------------------------------------------- load (no flash driver)
g_load:
        PHP
        SEI
        JSR enter
        JSR bank8
        LDA #0
        STA FOUND
        STA SLO
        LDA #$80
        STA SHI
gl_l:
        JSR set_ptr
        JSR check
        BCC gl_n
        LDA SLO
        STA FLO
        LDA SHI
        STA FHI
        LDA #1
        STA FOUND
gl_n:
        JSR next_slot
        BCC gl_l
        LDA FOUND
        BEQ gl_out
        LDA FLO
        STA PTR
        LDA FHI
        STA PTR+1
        LDY #RLEN-1
gc_l:
        LDA (PTR),Y
        STA REC,Y
        DEY
        BPL gc_l
gl_out:
        JSR leave
        LDA FOUND
        BEQ gl_none
        JSR apply
        PLP
        SEC
        RTS
gl_none:
        PLP
        CLC
        RTS

; ---------------------------------------------------------------- record <-> UI zero page ($A0FA / $A09B order)
build:
        LDA #MARK
        STA REC
        LDY #0
bh_l:
        LDA HDR,Y
        STA REC+1,Y
        INY
        CPY #5
        BNE bh_l
        LDX #$13                ; $33 down to $20
        LDY #6
bz_l:
        LDA $20,X
        STA REC,Y
        INY
        DEX
        BPL bz_l
        LDA $62
        AND #$BF
        STA REC+26
        LDA $61
        STA REC+27
        LDA $65
        AND #$03
        STA REC+28
        LDA $06
        STA REC+29
        LDX #7                  ; $6F down to $68
        LDY #30
b8_l:
        LDA $68,X
        STA REC,Y
        INY
        DEX
        BPL b8_l
        LDA #0
        LDY #1
bs_l:
        CLC
        ADC REC,Y
        INY
        CPY #RLEN-1
        BNE bs_l
        STA REC+RLEN-1
        RTS

apply:
        LDX #$13
        LDY #6
ap_l:
        LDA REC,Y
        STA $20,X
        INY
        DEX
        BPL ap_l
        LDA $62
        AND #$C0
        ORA REC+26
        STA $62
        LDA REC+27
        STA $61
        LDA $65
        AND #$FC
        ORA REC+28
        STA $65
        LDA REC+29
        STA $06
        LDX #7
        LDY #30
a8_l:
        LDA REC,Y
        STA $68,X
        INY
        DEX
        BPL a8_l
        LDA #0                  ; as $A0EB does after a successful load
        STA $96
        RTS

; ---------------------------------------------------------------- slots (bank 8 switched in at $8000)
check:                          ; slot at PTR valid (marker, header, sum)? C set = yes
        LDY #0
        LDA (PTR),Y
        CMP #MARK
        BNE ck_no
        LDY #5
ck_h:
        LDA (PTR),Y
        CMP HDR-1,Y
        BNE ck_no
        DEY
        BNE ck_h
        LDA #0
        LDY #1
ck_s:
        CLC
        ADC (PTR),Y
        INY
        CPY #RLEN-1
        BNE ck_s
        CMP (PTR),Y
        BNE ck_no
        SEC
        RTS
ck_no:
        CLC
        RTS

find_free:                      ; first slot that is all $FF -> SLO/SHI, C clear; C set = none left
        LDA #$00
        STA SLO
        LDA #$80
        STA SHI
ff_l:
        JSR set_ptr
        LDY #63
ff_c:
        LDA (PTR),Y
        CMP #$FF
        BNE ff_n
        DEY
        BPL ff_c
        CLC
        RTS
ff_n:
        JSR next_slot
        BCC ff_l
        RTS

next_slot:                      ; SLO/SHI += 64. C set = past the end of bank 8 ROML
        LDA SLO
        CLC
        ADC #64
        STA SLO
        BCC ns_ok
        INC SHI
        LDA SHI
        CMP #$A0
        BCC ns_ok
        RTS
ns_ok:
        CLC
        RTS

set_ptr:
        LDA SLO
        STA PTR
        LDA SHI
        STA PTR+1
        RTS

bank8:
        LDA #SBANK
        STA EF_BANK
        LDA #$07
        STA EF_CTRL
        RTS

wr_byte:                        ; A = value for offset Y of the slot at SLO/SHI. C set = flash error
        STY TY
        PHA
        TYA
        CLC
        ADC SLO
        TAX
        LDA SHI
        ADC #0
        TAY
        PLA
        JSR E_WRITE
        LDY TY
        RTS

; ---------------------------------------------------------------- EAPI
eapi_on:                        ; EAPI -> $C000, EAPIInit, bank 8 selected. C set = no usable flash driver
        LDA #0
        STA EF_BANK
        LDA #$07
        STA EF_CTRL
        LDX #0
ec_l:
        LDA EAPI_SRC,X
        STA EAPI,X
        LDA EAPI_SRC+$100,X
        STA EAPI+$100,X
        LDA EAPI_SRC+$200,X
        STA EAPI+$200,X
        INX
        BNE ec_l
        LDX #3                  ; signature "eapi"
es_l:
        LDA EAPI,X
        CMP SIG,X
        BNE eo_bad
        DEX
        BPL es_l
        LDA #7                  ; yellow: inside the flash driver
        STA $D020
        JSR E_INIT
        BCS eo_bad
        LDA #SBANK
        JSR E_SETBANK
        CLC
        RTS
eo_bad:
        SEC
        RTS

cham_on:                        ; the Chameleon set-up the port needs, in case the flash driver changed it
        LDA #$2A                ; config mode
        STA CFGENA
        LDA CFGMMU              ; MMU registers at $D0A0-$D0AF
        ORA #$02
        STA CFGMMU
        LDA #$80                ; turbo, no speed limit (as the loader sets it)
        STA CFGTUR
        RTS

; ---------------------------------------------------------------- the UI's $C000-$C2FF while EAPI runs there
park:
        JSR slot4_priv
        LDX #0
pk_l:
        LDA EAPI,X
        STA PARK,X
        LDA EAPI+$100,X
        STA PARK+$100,X
        LDA EAPI+$200,X
        STA PARK+$200,X
        INX
        BNE pk_l
        JMP slot4_ui
unpark:
        JSR slot4_priv
        LDX #0
up_l:
        LDA PARK,X
        STA EAPI,X
        LDA PARK+$100,X
        STA EAPI+$100,X
        LDA PARK+$200,X
        STA EAPI+$200,X
        INX
        BNE up_l
        JMP slot4_ui
slot4_priv:                     ; slot 4 -> BASE+$C000
        LDA #4
        STA MMUSLT
        LDA MMU_Z+4
        STA MMUA0
        LDA MMU_Z+5
        CLC
        ADC #$20
        STA MMUA0+1
        LDA MMU_Z+6
        ADC #0
        STA MMUA0+2
        LDA MMU_Z+7
        ADC #0
        STA MMUA0+3
        RTS
slot4_ui:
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

ui_slots:                       ; slots 4, 5, 8-15 from MMU_U, 6 from MMU_Z (UI view)
        LDX #0
        LDY #0
us_l:
        LDA us_tab,Y
        STA MMUSLT
        LDA MMU_U,X
        STA MMUA0
        LDA MMU_U+1,X
        STA MMUA0+1
        LDA MMU_U+2,X
        STA MMUA0+2
        LDA MMU_U+3,X
        STA MMUA0+3
        INX
        INX
        INX
        INX
        INY
        CPY #10
        BNE us_l
        LDA #6
        STA MMUSLT
        LDA MMU_Z
        STA MMUA0
        LDA MMU_Z+1
        STA MMUA0+1
        LDA MMU_Z+2
        STA MMUA0+2
        LDA MMU_Z+3
        STA MMUA0+3
        RTS
us_tab:
        .byte 4, 5, 8, 9, 10, 11, 12, 13, 14, 15

; ---------------------------------------------------------------- entry / exit
enter:                          ; save $01, the pointer bytes and the border; ROMs and I/O in
        LDA $01
        STA SV01
        LDA #$37
        STA $01
        LDA PTR
        STA SVZ
        LDA PTR+1
        STA SVZ+1
        LDA $D020
        STA SVB
        RTS

leave:                          ; the UI's cartridge bank and mode, border, $01 and zero page as they were
        LDA UI_BANK
        STA EF_BANK
        LDA UI_MODE
        STA EF_CTRL
        LDA SVB
        STA $D020
        LDA SV01
        STA $01
        LDA SVZ
        STA PTR
        LDA SVZ+1
        STA PTR+1
        RTS

SIG:
        .byte $65, $61, $70, $69
HDR:
        .text "TCCM2"
SLO:    .byte 0
SHI:    .byte 0
FLO:    .byte 0
FHI:    .byte 0
FOUND:  .byte 0
SAVED:  .byte 0
NEED_ER: .byte 0
TY:     .byte 0
SV01:   .byte 0
SVB:    .byte 0
SVZ:    .byte 0, 0
REC:
        .byte 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        .byte 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
SET_END:
