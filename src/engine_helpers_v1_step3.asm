; Engine helpers, version 1: the single-CPU port. Same entry addresses as version 0 (see src/engine_patch.asm);
; the waits hand time to the UI through the glue instead of spinning.

TMP = $7FFE
P0  = $FB
E_YIELD_W = $701B       ; engine waits for the next byte from the UI
E_YIELD_I = $701E       ; engine is idle (no command)
E_YIELD_H = $7021       ; engine halted (command 26)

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
