; Engine helpers, version 1: the single-CPU port. Same entry addresses as version 0 (see src/engine_patch.asm);
; the waits hand time to the UI through the glue instead of spinning.

TMP = $7FFE
P0  = $FB
E_YIELD_W = $701B       ; engine waits for the next byte from the UI
E_YIELD_I = $701E       ; engine is idle (no command)
E_YIELD_H = $7021       ; engine halted (command 26)
E_YIELD_T = $702D       ; engine sends a report block from TBUF (the glue answers the UI's index bytes)
MAIN  = $7FF9
FT_T  = $7FE6
TBUF  = $7B00

* = $7E00
nmi_pro:                        ; A = command byte; stack already holds A
        STA TMP
        TXA
        PHA
        TYA
        PHA
        LDA TMP
        CMP #$FE
        JMP $FDDB
* = $7E10
nmi_epi:
        PLA
        TAY
        PLA
        TAX
        PLA
        RTI
* = $7E18
rx16_end:                       ; X = first byte (pulled), Y = A = second byte
        TAY
        PLA
        TAX
        TYA
        RTS
* = $7E20
g_wait:                         ; until a nested NMI (delivered by the glue) sets X = 0
        CPX #$00
        BEQ gw_out
        JSR E_YIELD_W
        JMP g_wait
gw_out:
        RTS                     ; flags of CPX #0 as in the original loop
* = $7E30
g_boot:
        LDA $5F8B
        BNE gb_out
        JSR E_YIELD_I
        JMP g_boot
gb_out:
        RTS
* = $7E40
g_idle:
        LDA $05
        BNE gi_out
        JSR E_YIELD_I
        JMP g_idle
gi_out:
        RTS
* = $7E50
g_halt:
        JSR E_YIELD_H
        JMP g_halt
* = $7E58
g_cmd1:
        JSR xlat
        STX $5F8A
        STY $5F8B
        RTS
* = $7E68
g_blk:
        JSR xlat
        STX P0
        STY P0+1
        RTS
* = $7E78
xlat:                           ; Y = high byte; $02-$1F -> +$40; A and X kept
        CPY #$02
        BCC xl_out
        CPY #$20
        BCS xl_out
        PHA
        TYA
        CLC
        ADC #$40
        TAY
        PLA
xl_out:
        RTS
* = $7E90
g_tbl:                          ; commands 4-9 (was JSR $FF06 at $FEF3): send report type A, then $5EFF+n for
        PHA                     ; each index n the UI sends, until n = 0. The table is copied for the glue,
        LDY #$00                ; which answers the index bytes while the engine stays suspended, as the card's
gtb_cp:                         ; NMI handler would wait.
        LDA $5F00,Y
        STA TBUF,Y
        INY
        BNE gtb_cp
        PLA
        AND #$7F                ; first byte as $FF06 sends it
        ORA $07
        STA MAIN
        LDA $07
        EOR #$80
        STA FT_T
        JSR E_YIELD_T
        LDA FT_T                ; the toggle after the last byte the glue sent
        STA $07
        LDA #$00                ; as at $FF01 after index 0: A = X = Y = 0
        TAX
        TAY
        STA $04
        RTS
