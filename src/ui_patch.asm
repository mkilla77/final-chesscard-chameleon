; Final ChessCard UI (C64 ROM 1.3e) for the Chameleon port: latch and bank-register accesses -> glue calls.
; Bank 0 sites only use bank-0 addresses, bank 1 sites are marked "* = $1xxxx" style by the builder (see ui_patch.py).
; Glue entry points live in the shared page; addresses below must match src/glue_ui_v0.asm (step 2) and the
; single-CPU glue (step 3).
;
;   LDA/LDX/LDY $DF00            -> read MAIN ($7FF9)              (operand change only)
;   STA/STX/STY $DF00            -> JSR U_STA / U_STX / U_STY      (send to the card)
;   CMP $DF00 : BEQ back         -> JSR U_WCMP : NOP : NOP         (wait until MAIN <> A)
;   CPX $DF00 : BEQ back         -> JSR U_WCPX : NOP : NOP         (wait until MAIN <> X)
;   ...the one loop that also flashes the border ($BDFC) -> JSR U_WCPXF
;   STA/STX $DEFC                -> JSR U_BANK / U_BANKX           (card bank register -> EasyFlash)

MAIN   = $7FF9
U_STA  = $7000
U_STX  = $7003
U_STY  = $7006
U_WCMP = $7009
U_WCPX = $700C
U_BANK = $700F
U_BANKX = $7012
U_WCPXF = $7015

; ===== bank 0 =====
* = $BCB5
        JSR U_STA               ; tick $FD
* = $BCBB
        JSR U_STA               ; $1A
* = $BD0D
        LDA MAIN
* = $BD10
        JSR U_STX
* = $BD13
        JSR U_WCMP
        NOP
        NOP
* = $BD18
        LDA MAIN
* = $BD51
        LDX MAIN
* = $BD56
        JSR U_STA
* = $BD59
        JSR U_WCPX
        NOP
        NOP
* = $BD88
        LDA MAIN
* = $BDC9
        LDA MAIN
* = $BDCC
        JSR U_STY
* = $BDCF
        JSR U_WCMP
        NOP
        NOP
* = $BDD4
        LDA MAIN
* = $BDF6
        LDX MAIN
* = $BDF9
        JSR U_STA
* = $BE02                       ; was CPX $DF00 : BEQ $BDFC (border flash while waiting)
        JSR U_WCPXF
        NOP
        NOP
* = $BE28
        LDX MAIN
* = $BE2B
        JSR U_STA
* = $BE36
        JSR U_WCPX
        NOP
        NOP
* = $BE67
        LDA MAIN
* = $BE6E
        LDA MAIN
* = $BE73
        JSR U_STX
* = $BE76
        JSR U_WCMP
        NOP
        NOP
* = $BE7B
        LDA MAIN
* = $BE88
        LDA MAIN
* = $BE8D
        JSR U_STX
* = $BE90
        JSR U_WCMP
        NOP
        NOP
* = $BEA8
        LDX MAIN
* = $BEAB
        JSR U_STA
* = $BEAE
        JSR U_WCPX
        NOP
        NOP
; bank register (bank 0)
* = $802D
        JSR U_BANK
* = $804D
        JSR U_BANK
* = $8695
        JSR U_BANK
* = $869D
        JSR U_BANK
* = $86A6
        JSR U_BANK
* = $86AE
        JSR U_BANK
* = $86B5
        JSR U_BANK
* = $942C
        JSR U_BANKX
* = $BC63
        JSR U_BANK
* = $BC6F
        JSR U_BANK
* = $BC79
        JSR U_BANK
* = $BC8D
        JSR U_BANK
