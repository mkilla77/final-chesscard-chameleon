; Final ChessCard port, single-CPU glue for the Turbo Chameleon 64 (version 1).
; Lives in the shared page $7000-$7FFF (MMU slot 7, the same in both contexts). Same UI entry points as
; src/glue_ui_v0.asm; engine helpers (src/engine_helpers_v1.asm) at $7E00 call the E_YIELD entries.
;
; Contexts
;   UI view      : MMU slots 4,5,8-15 = UI memory, zero page = UI's, cartridge = UI's bank/mode, $01 = UI's
;   engine view  : MMU slots 4,5 = engine RAM, 8-15 = engine image, zero page = engine's, cartridge off, $01=$34
;   bridge view  : a UI interrupt while the engine runs: engine MMU, UI zero page (full swap), cartridge = UI's
;                  bank/mode, $01=$37, UI stack. The UI's IRQ handler doesn't use slots 4,5,8-15.
; Zero page: outside its own context the engine's zero page is kept in ZPE and the UI's in ZPU. Every switch swaps
; all 254 bytes with unrolled code that lives in two 4 KB blocks of Chameleon memory, mapped into $6000 (slot 6)
; only while it runs (the UI's slot 6 is back before any UI code runs).
; The engine is suspended as [PCH PCL P][A][X][Y] on its stack (e_sp) and resumed with PLA/TAY/PLA/TAX/PLA/RTI.
; The UI is never preempted asynchronously: it gives the engine time from glue calls (send, wait, main-loop hook).
; Every engine run is bounded by a CIA 2 timer A slice (NMI; the UI doesn't use CIA 2 interrupts), unless the
; engine waits/idles first. UI interrupts during engine time run through the bridge.

ZPU   = $7C00               ; UI zero page while the engine view is active ($02-$FF)
ZPE   = $7D00               ; engine zero page while the UI view is active
MMU_Z = $7F00               ; slot 6 offsets (4 bytes each): +0 UI memory, +4 swap block ZP->engine, +8 ZP->UI

E_SP  = $7F80
U_SP  = $7F81               ; UI S while the engine runs (UI suspended inside a glue call)
INV_SP = $7F82              ; S of the glue routine that started the current engine run
VIEW  = $7F83               ; 0 = UI view, 1 = bridge view
RVIEW = $7F84               ; view to return to when the engine yields
E_STATE = $7F85             ; 0 run, 1 idle, 2 waits for a byte, 3 halted
UI_BANK = $7F86
UI_MODE = $7F87
UI_01 = $7F88
UI_START = $7F8A            ; raster line at the last main-loop call
TMPA  = $7F8B
SUB_TMP = $7FE5
BR_01 = $7F8C
STAT_SW = $7F8D             ; statistics: context switches (low byte)
STAT_IRQ = $7F8E            ; statistics: bridged interrupts (low byte)
PREEMPT = $7F8F             ; slice ended while glue code ran: preempt at the next safe point
SL_LO = $7FE0               ; slice length for the next engine run (CIA cycles), 0 = no limit
SL_HI = $7FE1
STAT_NMI = $7FE2            ; statistics: slices ended by the timer
UIF   = $7FE3               ; I flag ($04) of the UI code that handed the engine time: the engine runs masked too
HDEPTH = $7FE4              ; engine NMI handlers in progress (they run with interrupts masked, as on the card)
MMU_U = $7F90               ; 10 slots x 4 bytes (A0..A3): slots 4,5,8..15 in UI view   (filled by start-up)
MMU_E = $7FB8               ; 10 slots x 4 bytes: engine view                            (filled by start-up)
SUB   = $7FF8
MAIN  = $7FF9
LOCK  = $7FFD
TMP   = $7FFE

MMUSLT = $D0AF
MMUA0  = $D0A0
EF_BANK = $DE00
EF_CTRL = $DE02
NMIVEC = $5F80              ; the engine's NMI vector in its relocated RAM ($1F80 on the card)

SHORT = 2000                ; slice after a byte or while the UI waits (CIA cycles, ~2 ms)
LONG = 16000                ; slice from the UI main loop, once per jiffy (~16 of 20 ms)
ST_RUN = 0
ST_IDLE = 1
ST_WAIT = 2
ST_HALT = 3

* = $7000
        JMP u_sta               ; $7000 U_STA   send A to the card
        JMP u_stx               ; $7003 U_STX
        JMP u_sty               ; $7006 U_STY
        JMP u_wcmp              ; $7009 U_WCMP  wait until MAIN <> A
        JMP u_wcpx              ; $700C U_WCPX  wait until MAIN <> X
        JMP u_bank              ; $700F U_BANK  card bank register (A) -> EasyFlash
        JMP u_bankx             ; $7012 U_BANKX
        JMP u_wcpxf             ; $7015 U_WCPXF wait until MAIN <> X, flashing the border
        JMP u_poll              ; $7018 U_POLL  UI main loop hook
        JMP e_yield_w           ; $701B E_YIELD_W
        JMP e_yield_i           ; $701E E_YIELD_I
        JMP e_yield_h           ; $7021 E_YIELD_H
        JMP irq_e               ; $7024 IRQ vector in the engine image
        JMP nmi_e               ; $7027 NMI vector in the engine image
        JMP start               ; $702A start-up: initialise and run the engine to its first wait

; ---------------------------------------------------------------- UI entry points (reentrant: state on the stack)
u_sta:
        PHP
        SEI
        PHA
        TXA
        PHA
        TYA
        PHA
        TSX
        LDA $0103,X             ; A
        STA SUB_TMP
        JMP u_send
u_stx:
        PHP
        SEI
        PHA
        TXA
        PHA
        TYA
        PHA
        TSX
        LDA $0102,X             ; X
        STA SUB_TMP
        JMP u_send
u_sty:
        PHP
        SEI
        PHA
        TXA
        PHA
        TYA
        PHA
        TSX
        LDA $0101,X             ; Y
        STA SUB_TMP
u_send:
        TSX
        LDA $0104,X             ; caller's P (pushed by PHP)
        AND #$04
        STA UIF
        LDA SUB_TMP
        JSR deliver
        PLA
        TAY
        PLA
        TAX
        PLA
        PLP
        RTS

u_wcmp:
        CMP MAIN
        BNE wc_out
        JSR give_time
        JMP u_wcmp
wc_out:
        RTS
u_wcpx:
        CPX MAIN
        BNE wx_out
        JSR give_time
        JMP u_wcpx
wx_out:
        RTS
u_wcpxf:
        CPX MAIN
        BNE wf_out
        INC $D020
        DEC $D020
        JSR give_time
        JMP u_wcpxf
wf_out:
        RTS

; the UI waits for the card: let a running engine work. In the bridge (a UI interrupt waits, e.g. reading the
; status block) only if the engine is inside its NMI handler (saved P has I set): it then runs with interrupts
; masked, as on the card, until it yields after the next byte.
give_time:
        PHP
        PHA
        TXA
        PHA
        TYA
        PHA
        TSX
        LDA $0104,X             ; caller's P
        AND #$04
        STA UIF
        LDA E_STATE
        BNE gt_out              ; only a running engine can change MAIN by itself
        LDA VIEW
        BEQ gt_ui
        LDX E_SP
        LDA $0104,X             ; saved P ([PCH][PCL][P][A][X][Y])
        AND #$04
        BEQ gt_out
        SEI
        LDA #0
        STA SL_LO
        STA SL_HI
        JSR run_engine
        JMP gt_out
gt_ui:
        SEI
        LDA #<SHORT
        STA SL_LO
        LDA #>SHORT
        STA SL_HI
        JSR run_engine
gt_out:
        PLA
        TAY
        PLA
        TAX
        PLA
        PLP
        RTS

u_poll:                         ; UI main loop, replaces JSR $8BDD
        PHP
        PHA
        TXA
        PHA
        TYA
        PHA
        TSX
        LDA $0104,X             ; caller's P
        AND #$04
        STA UIF
        LDA $D012               ; a new frame since the last call? (the UI doesn't run the KERNAL jiffy clock)
        CMP UI_START
        STA UI_START
        BCS up_out
        LDA E_STATE
        BNE up_out
        SEI
        LDA #<LONG
        STA SL_LO
        LDA #>LONG
        STA SL_HI
        JSR run_engine
        LDA $D012
        STA UI_START
up_out:
        PLA
        TAY
        PLA
        TAX
        PLA
        PLP
        JMP $8BDD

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
        STA UI_BANK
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
        STA UI_MODE
        STA EF_CTRL
        PLA
        AND #$80
        BEQ bk_out
        STA LOCK
bk_out:
        PLA
        PLP
        RTS

; ---------------------------------------------------------------- running the engine
; deliver: A = byte for the card; runs the engine's NMI handler now, as a real NMI would, then returns.
deliver:
        STA SUB
        LDA INV_SP
        PHA
        LDA RVIEW
        PHA
        JSR dv_core
        PLA
        STA RVIEW
        PLA
        STA INV_SP
        RTS
dv_core:
        TSX
        STX INV_SP
        LDA VIEW
        STA RVIEW
        BNE dv_core_nb
        STX U_SP                ; started from the UI view: the bridge runs UI interrupts below this point
dv_core_nb:
        LDA #0                  ; no time limit while the NMI handler runs
        STA SL_LO
        STA SL_HI
        JSR enter_e
        LDX E_SP
        TXS
        PLA
        TAY
        PLA
        TAX
        PLA                     ; engine registers as they were; its suspension frame is on top of the stack
        STA TMPA
        LDA #>tramp             ; the handler's RTI comes back here instead of into the engine
        PHA
        LDA #<tramp
        PHA
        LDA #$24
        PHA
        INC HDEPTH
        LDA TMPA
        JMP (NMIVEC)
tramp:                          ; NMI handler done; registers hold its results
        PHA
        TXA
        PHA
        TYA
        PHA
        TSX
        STX E_SP
        DEC HDEPTH
        LDA #ST_RUN
        STA E_STATE
        LDA RVIEW               ; from the UI view: let the engine work on what it just got, for a short slice
        BNE back_to_invoker
        LDA #<SHORT
        STA SL_LO
        LDA #>SHORT
        STA SL_HI
        LDA #$35
        STA $01
        JSR arm_timer
        LDA #$34
        STA $01
        JSR fix_iflag
        LDX E_SP
        TXS
        PLA
        TAY
        PLA
        TAX
        PLA
        RTI
back_to_invoker:                ; engine state is saved at E_SP; go back to whoever started this run
        JSR leave_e
        LDX INV_SP
        TXS
        RTS

; run_engine: resume the engine until it waits/idles or is preempted (interrupts off on entry)
run_engine:
        LDA INV_SP
        PHA
        LDA RVIEW
        PHA
        JSR re_core
        PLA
        STA RVIEW
        PLA
        STA INV_SP
        RTS
re_core:
        TSX
        STX INV_SP
        LDA VIEW
        STA RVIEW
        BNE re_core_nb
        STX U_SP                ; started from the UI view: the bridge runs UI interrupts below this point
re_core_nb:
        JSR enter_e
        JSR fix_iflag
        LDX E_SP
        TXS
        PLA
        TAY
        PLA
        TAX
        PLA
        RTI

; the engine resumes masked if the UI that gave it time had interrupts masked, or inside its NMI handler
fix_iflag:
        LDX E_SP
        LDA $0104,X             ; saved P of the suspended engine
        AND #$FB
        ORA UIF
        LDY HDEPTH
        BEQ fi_set
        ORA #$04
fi_set:
        STA $0104,X
        RTS

; engine yields (called with JSR from the helpers): turn the JSR into a resumable interrupt frame
e_yield_w:
        PHP
        SEI
        PHA
        LDA #ST_WAIT
        BNE e_yield
e_yield_i:
        PHP
        SEI
        PHA
        LDA #ST_IDLE
        BNE e_yield
e_yield_h:
        PHP
        SEI
        PHA
        LDA #ST_HALT
e_yield:
        STA E_STATE             ; stack: [retH][retL][P][A]
        TXA
        PHA
        TYA
        PHA                     ; [retH][retL][P][A][X][Y]
        TSX
        INC $0105,X             ; JSR pushed return-1: make it the real return address for RTI
        BNE ey_ok
        INC $0106,X
ey_ok:
        STX E_SP
        JMP back_to_invoker

; ---------------------------------------------------------------- view switches (interrupts off)
enter_e:
        LDA VIEW
        BNE ee_bridge
        LDA $01
        STA UI_01
        LDA #$35
        STA $01
        JSR mmu_e
        JSR zp_to_e
        LDA #$04
        STA EF_CTRL
        LDA #0
        STA PREEMPT
        JSR arm_timer
        LDA #$34
        STA $01
        INC STAT_SW
        RTS
ee_bridge:
        LDA $01
        STA BR_01
        LDA #$35
        STA $01
        JSR bz_out
        LDA #$04
        STA EF_CTRL
        LDA #$34
        STA $01
        RTS

leave_e:
        LDA #$35
        STA $01
        LDA RVIEW
        STA VIEW
        BNE le_bridge           ; back into the bridge: the outer slice keeps running
        LDA #$08                ; back to the UI: stop the slice timer (one-shot, stopped), drop a pending flag
        STA $DD0E
        LDA $DD0D
        JSR mmu_u
        JSR zp_to_u
        LDA UI_BANK
        STA EF_BANK
        LDA UI_MODE
        STA EF_CTRL
        LDA UI_01
        STA $01
        RTS
le_bridge:
        JSR bz_in
        LDA UI_BANK
        STA EF_BANK
        LDA UI_MODE
        STA EF_CTRL
        LDA BR_01
        STA $01
        RTS

arm_timer:                      ; I/O visible; start CIA 2 timer A for SL cycles (NMI at the end), if SL <> 0
        LDA SL_LO
        ORA SL_HI
        BEQ at_out
        LDA #$7F
        STA $DD0D
        LDA $DD0D
        LDA SL_LO
        STA $DD04
        LDA SL_HI
        STA $DD05
        LDA #$81
        STA $DD0D
        LDA #$19                ; start, one-shot, load
        STA $DD0E
at_out:
        RTS

mmu_e:
        LDX #0
        LDY #0
me_l:
        LDA mmu_slots,Y
        STA MMUSLT
        LDA MMU_E,X
        STA MMUA0
        LDA MMU_E+1,X
        STA MMUA0+1
        LDA MMU_E+2,X
        STA MMUA0+2
        LDA MMU_E+3,X
        STA MMUA0+3
        INX
        INX
        INX
        INX
        INY
        CPY #10
        BNE me_l
        RTS
mmu_u:
        LDX #0
        LDY #0
mu_l:
        LDA mmu_slots,Y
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
        BNE mu_l
        RTS
mmu_slots:
        .byte 4, 5, 8, 9, 10, 11, 12, 13, 14, 15

zp_to_e:                        ; UI zero page -> ZPU, ZPE -> zero page (I/O visible, interrupts off)
        LDY #4
        JSR map6
        JSR $6000
        LDY #0
        JMP map6
zp_to_u:                        ; engine zero page -> ZPE, ZPU -> zero page
        LDY #8
        JSR map6
        JSR $6000
        LDY #0
        JMP map6
map6:                           ; slot 6 -> offset MMU_Z+Y
        LDA #6
        STA MMUSLT
        LDA MMU_Z,Y
        STA MMUA0
        LDA MMU_Z+1,Y
        STA MMUA0+1
        LDA MMU_Z+2,Y
        STA MMUA0+2
        LDA MMU_Z+3,Y
        STA MMUA0+3
        RTS
bz_in:                          ; bridge in: the UI's zero page
        JMP zp_to_u
bz_out:                         ; bridge out: the engine's zero page
        JMP zp_to_e

; ---------------------------------------------------------------- interrupts while the engine view is active
irq_e:                          ; via the engine image's $FFFE; frame on the engine stack, I set
        PHA
        TXA
        PHA
        TYA
        PHA
        TSX
        STX E_SP
        LDA #$35
        STA $01
        JSR bz_in
        LDA UI_BANK
        STA EF_BANK
        LDA UI_MODE
        STA EF_CTRL
        LDA #1
        STA VIEW
        INC STAT_IRQ
        LDX U_SP
        TXS
        LDA #>irq_ret           ; the UI handler's RTI comes back here
        PHA
        LDA #<irq_ret
        PHA
        LDA #$24
        PHA
        LDA #$37
        STA $01
        JMP $FF48               ; KERNAL IRQ entry -> ($0314)
irq_ret:
        LDA #$35
        STA $01
        JSR bz_out
        LDA #$04
        STA EF_CTRL
        LDA #0
        STA VIEW
        LDA $DD0D               ; did the slice end while the UI handler ran (its NMI went to the KERNAL)?
        AND #$01
        ORA PREEMPT
        BEQ ir_resume
        JMP back_to_invoker     ; slice over: back to the UI (engine state is at E_SP)
ir_resume:
        LDA #$34
        STA $01
        LDX E_SP
        TXS
        PLA
        TAY
        PLA
        TAX
        PLA
        RTI

nmi_e:                          ; engine view: the slice timer (or RESTORE) fired; keeps A and X intact
        PHA
        TXA
        PHA
        LDA $01
        PHA
        LDA #$35
        STA $01
        LDA $DD0D               ; acknowledge CIA 2
        LDA VIEW                ; inside the bridge (an engine NMI handler run for a UI interrupt): later
        BNE nm_defer
        TSX
        LDA $0106,X             ; interrupted PC, high byte ([PCH][PCL][P][A][X][$01])
        CMP #$7E                ; engine helpers
        BEQ nm_pre
        CMP #$80                ; engine image
        BCS nm_pre
nm_defer:
        LDA #1                  ; glue code: preempt at the next safe point
        STA PREEMPT
        PLA
        STA $01
        PLA
        TAX
        PLA
        RTI
nm_pre:
        PLA                     ; ($01 was $34)
        PLA
        TAX
        PLA
        PHA                     ; engine state: [frame][A][X][Y]
        TXA
        PHA
        TYA
        PHA
        TSX
        STX E_SP
        INC STAT_NMI
        JMP back_to_invoker

; ---------------------------------------------------------------- start-up (called by the EasyFlash loader)
; MMU_U / MMU_E filled, MMU registers mapped, no interrupt sources active. Runs the engine's own reset code
; until it waits for the UI's first command, then returns.
start:
        SEI
        LDX #0
        TXA
st_z:
        STA ZPE,X
        INX
        BNE st_z
        LDA #$FF                ; engine starts at its reset entry $FF4A with an empty stack at $017F
        STA $017F
        LDA #$4A
        STA $017E
        LDA #$20                ; P: interrupts enabled
        STA $017D
        LDA #0
        STA $017C
        STA $017B
        STA $017A
        LDA #$79
        STA E_SP
        LDA #0
        STA VIEW
        STA E_STATE
        STA LOCK
        STA STAT_SW
        STA STAT_IRQ
        STA UI_START
        LDA #1
        STA UI_BANK
        LDA #$07
        STA UI_MODE
        LDA #0
        STA SL_LO               ; first run: no time limit (reset code, then the engine waits)
        STA SL_HI
        STA UIF
        STA HDEPTH
        STA PREEMPT
        STA STAT_NMI
        TSX
        STX U_SP
        JSR run_engine          ; reset code, then the engine waits (boot) and yields back here
        RTS
