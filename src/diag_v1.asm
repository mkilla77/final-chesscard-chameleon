; Final ChessCard port (TEST5): disk access at 1 MHz, and a crash screen. Glue page $79B0-$7AFF and
; EasyFlash bank 0 ROML ($8100-).
;
; Disk: the UI brackets every disk/printer transfer with $A279 (SEI, sprites and raster interrupt off) and $A28A
; (raster interrupt on, CLI). build_crt.py patches their first instructions to call D_ON / D_OFF, which switch the
; Chameleon's turbo off and back on (as the loader sets it): the serial bus then runs exactly as on a stock C64.
;
; Crash screen: the UI points its BRK vector ($0316) at an endless border-flashing loop ($19D1). A BRK means code
; ran into memory it shouldn't (a $00 byte). CRASH replaces that loop: it shows on a text screen where the BRK
; happened and the port's state, so a photo says what went wrong. The stub in the glue page saves $01 and S,
; switches the cartridge to bank 0 (16K) and jumps to the report code in bank 0 ROML ($8100; that chip is
; otherwise unused). Its variables are in the glue page (RAM).

CFGENA  = $D0FE
CFGMMU  = $D0FA
CFGTUR  = $D0F3
MMUSLT  = $D0AF
MMUA0   = $D0A0
E_SP    = $7F80
VIEW    = $7F83
E_STATE = $7F85
UI_BANK = $7F86
HDEPTH  = $7FE4
SCR     = $0400
COL     = $D800
P       = $FB                   ; screen pointer (UI zero page; nothing runs after a crash)

* = $79B0
        JMP disk_on             ; $79B0 D_ON   from $A279: SEI, turbo off; returns A = 0 (the code it replaces)
        JMP disk_off            ; $79B3 D_OFF  from $A28A: turbo on; LDA #1 / STA $D019 (the code it replaces)
        JMP crash               ; $79B6 CRASH  the UI's BRK vector

disk_on:
        SEI
        LDA #$2A
        STA CFGENA
        LDA #$00
        STA CFGTUR
        LDA #0
        RTS
disk_off:
        LDA #$2A
        STA CFGENA
        LDA #$80                ; turbo on, no limit, auto speed on (as the loader sets it)
        STA CFGTUR
        LDA #1
        STA $D019
        RTS

crash:                          ; via the KERNAL's IRQ/BRK entry: the stack holds Y, X, A, P, PC low, PC high
        SEI
        LDA $01
        STA C01
        TSX
        STX CS
        LDA #$37
        STA $01
        LDA #0
        STA $DE00               ; EasyFlash bank 0, 16K mode: the report code is in its ROML
        LDA #$07
        STA $DE02
        JMP crash2
CS:     .byte 0
C01:    .byte 0
CTUR:   .byte 0
CY:     .byte 0
CSTK:   .byte 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
CMMU:   .byte 0, 0, 0, 0, 0, 0, 0, 0
GLUE_DIAG_END:

* = $8100                       ; EasyFlash bank 0 ROML
crash2:
        LDX CS
        LDY #0
cs_l:
        LDA $0101,X
        STA CSTK,Y
        INX
        INY
        CPY #16
        BNE cs_l
        LDA #$2A
        STA CFGENA
        LDA CFGMMU
        ORA #$02
        STA CFGMMU
        LDA CFGTUR
        STA CTUR
        LDX #0                  ; MMU slots 4, 6, 8, 12: offset bits 23-8
        LDY #0
cm_l:
        LDA cslots,Y
        STA MMUSLT
        LDA MMUA0+2
        STA CMMU,X
        LDA MMUA0+1
        STA CMMU+1,X
        INX
        INX
        INY
        CPY #4
        BNE cm_l
        LDA #0                  ; text screen at $0400, VIC bank 0, ROM characters
        STA $D015
        STA $D01A
        LDA $DD02
        ORA #$03
        STA $DD02
        LDA $DD00
        ORA #$03
        STA $DD00
        LDA #$1B
        STA $D011
        LDA #$08
        STA $D016
        LDA #$15
        STA $D018
        LDA #2
        STA $D020
        LDA #0
        STA $D021
        LDX #0
cl_l:
        LDA #$20
        STA SCR,X
        STA SCR+$100,X
        STA SCR+$200,X
        STA SCR+$2E8,X
        LDA #1
        STA COL,X
        STA COL+$100,X
        STA COL+$200,X
        STA COL+$2E8,X
        INX
        BNE cl_l
        LDA #<SCR
        STA P
        LDA #>SCR
        STA P+1
        LDX #0                  ; line 1: "BRK AT pppp" (return address - 2)
        JSR pstr
        SEC
        LDA CSTK+4
        SBC #2
        TAY
        LDA CSTK+5
        SBC #0
        JSR phex
        TYA
        JSR phex
        JSR pstr                ; " S"
        LDA CS
        JSR phex
        JSR pstr                ; " $01="
        LDA C01
        JSR phex
        JSR pstr                ; " TURBO="
        LDA CTUR
        JSR phex
        JSR nl
        JSR pstr                ; line 2: "STACK"
        LDY #0
sk_l:
        LDA CSTK,Y
        JSR phex
        INY
        CPY #12
        BNE sk_l
        JSR nl
        JSR pstr                ; line 3: "VIEW"
        LDA VIEW
        JSR phex
        JSR pstr                ; " ENGINE"
        LDA E_STATE
        JSR phex
        JSR pstr                ; " NMI"
        LDA HDEPTH
        JSR phex
        JSR pstr                ; " BANK"
        LDA UI_BANK
        JSR phex
        JSR pstr                ; " ESP"
        LDA E_SP
        JSR phex
        JSR nl
        JSR pstr                ; line 4: "MMU 4 6 8 C:"
        LDY #0
mm_l:
        LDA CMMU,Y
        JSR phex
        LDA CMMU+1,Y
        JSR phex
        LDA #$20
        JSR pchr
        INY
        INY
        CPY #8
        BNE mm_l
        JSR nl
        JSR nl
        JSR pstr                ; "PLEASE PHOTOGRAPH THIS SCREEN."
hang:
        JMP hang

pstr:                           ; next string from STR (X = offset, kept across calls), screen codes, 0 ends
        LDA str,X
        INX
        CMP #0
        BEQ ps_x
        CMP #$40
        BCC ps_c
        SBC #$40                ; letters -> screen codes 1-26
ps_c:
        JSR pchr
        JMP pstr
ps_x:
        RTS
phex:
        PHA
        LSR A
        LSR A
        LSR A
        LSR A
        JSR pnib
        PLA
        AND #$0F
pnib:
        CMP #10
        BCC pn_d
        SBC #9                  ; 10 -> 1 ('A')
        JMP pchr
pn_d:
        ORA #$30
pchr:                           ; A -> screen at P (keeps X, Y)
        STY CY
        LDY #0
        STA (P),Y
        INC P
        BNE pc_x
        INC P+1
pc_x:
        LDY CY
        RTS
nl:                             ; next screen line
        LDA P
        SEC
        SBC #<SCR
        STA CY
pl_l:                           ; P = start of the next 40-column line
        LDA CY
        CMP #40
        BCC pl_d
        SBC #40
        STA CY
        JMP pl_l
pl_d:
        LDA #40
        SEC
        SBC CY
        CLC
        ADC P
        STA P
        BCC nl_x
        INC P+1
nl_x:
        RTS

cslots:
        .byte 4, 6, 8, 12
str:
        .text "BRK AT "
        .byte 0
        .text " S"
        .byte 0
        .text " $01="
        .byte 0
        .text " TURBO="
        .byte 0
        .text "STACK "
        .byte 0
        .text "VIEW "
        .byte 0
        .text " ENGINE "
        .byte 0
        .text " NMI "
        .byte 0
        .text " BANK "
        .byte 0
        .text " ESP "
        .byte 0
        .text "MMU 4 6 8 C: "
        .byte 0
        .text "TFCC PORT CRASH. PLEASE PHOTOGRAPH."
        .byte 0
DIAG_END:
