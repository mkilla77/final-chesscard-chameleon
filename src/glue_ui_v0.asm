; UI-side glue, version 0 (step 2): the UI is patched, but the simulation still has a separate card CPU.
; Sends still go to the real latch at $DF00 (the simulation's card hardware); MAIN ($7FF9) is kept equal to the
; card's reply by the simulation. Step 3 replaces this file with the single-CPU glue (same entry points).
;
; Timing for the step-2 check: instructions whose label ends in _N cost their natural cycles, everything else in
; the glue and the JSR at the patch sites costs nothing, so the UI's timing equals the original.

MAIN = $7FF9
EF_BANK = $DE00
EF_CTRL = $DE02
LOCK = $7FFD

* = $7000
        JMP u_sta               ; $7000 U_STA   send A
        JMP u_stx               ; $7003 U_STX   send X
        JMP u_sty               ; $7006 U_STY   send Y
        JMP u_wcmp              ; $7009 U_WCMP  wait until MAIN <> A
        JMP u_wcpx              ; $700C U_WCPX  wait until MAIN <> X
        JMP u_bank              ; $700F U_BANK  card bank register value in A
        JMP u_bankx             ; $7012 U_BANKX card bank register value in X
        JMP u_wcpxf             ; $7015 U_WCPXF wait until MAIN <> X, flashing the border (UI loop at $BDFC)
        JMP $8BDD               ; $7018 U_POLL  UI main loop hook (step 3: gives the engine time), then key check

u_sta:
        PHP
send_a_N:
        STA $DF00
        PLP
        RTS
u_stx:
        PHP
send_x_N:
        STX $DF00
        PLP
        RTS
u_sty:
        PHP
send_y_N:
        STY $DF00
        PLP
        RTS
u_wcmp:
wcmp_N:
        CMP MAIN
wcmp2_N:
        BEQ wcmp_N
        RTS
u_wcpx:
wcpx_N:
        CPX MAIN
wcpx2_N:
        BEQ wcpx_N
        RTS

u_wcpxf:                        ; same cycle pattern as INC $D020 : DEC $D020 : CPX $DF00 : BEQ
wf_c_N:
        CPX MAIN
wf_b_N:
        BEQ wf_i_N
        RTS
wf_i_N:
        INC $D020
wf_d_N:
        DEC $D020
        JMP u_wcpxf

; card bank register: bit 0 = 16 KB bank, bit 1 = cartridge off, bit 7 = lock until reset
; EasyFlash: card bank b -> EF bank b+1 ($DE00), mode 16K = $07, off = $04 ($DE02)
u_bankx:
        PHA
        TXA
        JSR u_bank
        PLA
        RTS
u_bank:
        PHP
        PHA
        BIT LOCK
        BMI bk_out
        PHA
        AND #$01
        CLC
        ADC #$01
bank_N:
        STA EF_BANK
        PLA
        PHA
        AND #$02
        BEQ bk_on
        LDA #$04
        BNE bk_mode
bk_on:
        LDA #$07
bk_mode:
        STA EF_CTRL
        PLA
        AND #$80
        BEQ bk_out
        STA LOCK
bk_out:
        PLA
        PLP
        RTS
