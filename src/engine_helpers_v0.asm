; Engine helpers, version 0: for the two-CPU check (waits spin like the original; the card still has its own CPU).
; Entry addresses are fixed (see src/engine_patch.asm). Timing for the check: loop bodies (labels ending _N) cost
; their natural cycles, everything else is charged at the patch site.

TMP = $7FFE
P0  = $FB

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
w1_N:
        CPX #$00
w2_N:
        BNE w1_N
        RTS
* = $7E30
b1_N:
        LDA $5F8B
b2_N:
        BEQ b1_N
        RTS
* = $7E40
i1_N:
        LDA $05
i2_N:
        BEQ i1_N
        RTS
* = $7E50
h1_N:
        JMP h1_N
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
