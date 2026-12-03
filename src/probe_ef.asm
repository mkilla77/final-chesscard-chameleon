; No-slot step 1: probe whether a program can switch on the Chameleon's EasyFlash emulation from its own RAM.
; Start from the file browser (RETURN on the .prg). Everything stays below $1000: an EasyFlash starts in Ultimax
; mode, where only $0000-$0FFF of the C64 RAM is visible.
;
;  1. config mode, MMU registers; show core version, CFGCRT ($D0F0, cartridge type), slots $12 and $13
;  2. a 2-bank EasyFlash image at Chameleon $0E0000 (inside the 960 KB free for programs) with a text in each
;     8 KB half, written through MMU slot 4; slot $12 (cartridge RAM) -> $0E8000
;  3. interrupts off, CIA NMIs off; slot $13 -> $0E0000, CFGCRT = $20 (EasyFlash), then $DE02 = $07 (16K) and
;     $DE00 = 0 right away; read $8000 / $A000 in bank 0 and bank 1, the EasyFlash RAM at $DF00, ROM off
;  4. put CFGCRT and slots $12/$13 back; show the results (screen codes straight from the cartridge) with PASS/FAIL
; Afterwards: reset or switch off.
;
; strings are in screen codes ($FF ends one); build: tools/build_probe.py (makes the screen-code tables)

CFGENA  = $D0FE
CFGMMU  = $D0FA
CFGCRT  = $D0F0
MMUSLT  = $D0AF
MMUA0   = $D0A0
EF_BANK = $DE00
EF_CTRL = $DE02
SCREEN  = $0400
COLRAM  = $D800
P1      = $FB               ; zero-page pointers
P2      = $FD
IMG2    = $0E               ; image at $0E0000 (A2 byte); cartridge RAM page at $0E8000

* = $0801
        .byte $0B, $08, $0A, $00, $9E, $32, $30, $36, $31, $00, $00, $00   ; 10 SYS2061
* = $080D
start:
        SEI
        CLD
        LDX #$FF
        TXS
        LDA #$37
        STA $01
        LDA #$7F
        STA $DC0D
        STA $DD0D
        LDA $DC0D
        LDA $DD0D
        LDA #0
        STA $D01A
        STA ROW
        LDA #$06
        STA $D020
        STA $D021
        JSR cls
        LDX #<s_title
        LDY #>s_title
        JSR p_str
        JSR emit
        JSR emit
; ---- 1. Chameleon state
        LDA #$2A
        STA CFGENA
        LDA CFGENA
        STA CORE
        CMP #$FF
        BNE cham_ok
        LDX #<s_nocham
        LDY #>s_nocham
        JSR p_str
        JSR emit
        JMP done
cham_ok:
        LDX #<s_core
        LDY #>s_core
        JSR p_str
        LDA CORE
        JSR p_hex
        JSR emit
        LDA CFGMMU
        ORA #$02
        STA CFGMMU
        LDA CFGCRT
        STA OLDCRT
        LDX #<s_crt
        LDY #>s_crt
        JSR p_str
        LDA OLDCRT
        JSR p_hex
        JSR emit
        LDA #$12                ; slot $12 offset -> OLD12, $13 -> OLD13
        LDX #0
        JSR rd_slot
        LDA #$13
        LDX #4
        JSR rd_slot
        LDX #<s_s12
        LDY #>s_s12
        JSR p_str
        LDX #0
        JSR p_off
        JSR emit
        LDX #<s_s13
        LDY #>s_s13
        JSR p_str
        LDX #4
        JSR p_off
        JSR emit
        JSR emit
; ---- 2. test image: bank 0 low/high, bank 1 low/high (offsets $0000, $2000, $4000, $6000)
        LDA #$00
        LDX #<t_b0l
        LDY #>t_b0l
        JSR put_txt
        LDA #$20
        LDX #<t_b0h
        LDY #>t_b0h
        JSR put_txt
        LDA #$40
        LDX #<t_b1l
        LDY #>t_b1l
        JSR put_txt
        LDA #$60
        LDX #<t_b1h
        LDY #>t_b1h
        JSR put_txt
        LDA #$30                ; bank 0 high + $1000 ($F000 in Ultimax): marker $55 $AA
        JSR win4
        LDA #$55
        STA $4000
        LDA #$AA
        STA $4001
        LDA #$3F                ; bank 0 high, $FFFA-$FFFF (Ultimax vectors) -> $FFF0: RTI
        JSR win4
        LDA #$40
        STA $4FF0
        LDA #$F0
        STA $4FFA
        STA $4FFC
        STA $4FFE
        LDA #$FF
        STA $4FFB
        STA $4FFD
        STA $4FFF
        LDA #$80                ; cartridge RAM page $0E8000: clear the first 16 bytes
        JSR win4
        LDA #0
        LDX #15
cr_l:
        STA $4000,X
        DEX
        BPL cr_l
        JSR win4_back
        LDA #$52                ; C64 RAM at $8000 (under any cartridge): 'R'
        STA $8000
; ---- 3. switch to our EasyFlash
        LDA #$12                ; slot $12 -> $0E8000
        STA MMUSLT
        LDA #$00
        STA MMUA0
        LDA #$80
        STA MMUA0+1
        LDA #IMG2
        STA MMUA0+2
        LDA #$00
        STA MMUA0+3
        LDA #$13                ; slot $13 -> $0E0000
        STA MMUSLT
        LDA #$00
        STA MMUA0
        STA MMUA0+1
        LDA #IMG2
        STA MMUA0+2
        LDA #$00
        STA MMUA0+3
        LDA #$20
        STA CFGCRT              ; EasyFlash on (it starts in Ultimax mode)
        LDA $F000               ; Ultimax: our marker at $F000
        STA ULT
        LDA $F001
        STA ULT+1
        LDA #$07
        STA EF_CTRL             ; 16K
        LDA #0
        STA EF_BANK
        LDA CFGCRT
        STA NEWCRT
        LDX #15
rb0:
        LDA $8000,X
        STA R_B0L,X
        LDA $A000,X
        STA R_B0H,X
        DEX
        BPL rb0
        LDA #1
        STA EF_BANK
        LDX #15
rb1:
        LDA $8000,X
        STA R_B1L,X
        LDA $A000,X
        STA R_B1H,X
        DEX
        BPL rb1
        LDX #15                 ; cartridge RAM: write a pattern, read it back
er_w:
        TXA
        EOR #$A5
        STA $DF00,X
        DEX
        BPL er_w
        LDX #15
er_r:
        LDA $DF00,X
        STA R_RAM,X
        DEX
        BPL er_r
        LDA #$04
        STA EF_CTRL             ; ROM off
        LDA $8000
        STA R_OFF
; ---- 4. back to the old cartridge
        LDA OLDCRT
        STA CFGCRT
        LDA #$13
        LDX #4
        JSR wr_slot
        LDA #$12
        LDX #0
        JSR wr_slot
        LDA #$80                ; where did the cartridge RAM pattern go? (slot $12 page)
        JSR win4
        LDX #15
        LDY #0
cp_l:
        TXA
        EOR #$A5
        CMP $4000,X
        BNE cp_n
        INY
cp_n:
        DEX
        BPL cp_l
        STY RAMPG
        JSR win4_back
; ---- results
        LDX #<s_new
        LDY #>s_new
        JSR p_str
        LDA NEWCRT
        JSR p_hex
        LDA NEWCRT
        CMP #$20
        JSR p_pf
        JSR emit
        LDX #<s_ult
        LDY #>s_ult
        JSR p_str
        LDA ULT
        JSR p_hex
        LDA ULT+1
        JSR p_hex
        LDA ULT
        CMP #$55
        BNE ul_n
        LDA ULT+1
        CMP #$AA
ul_n:
        JSR p_yn
        JSR emit
        LDX #<R_B0L
        LDY #>R_B0L
        LDA #<t_b0l
        STA P2
        LDA #>t_b0l
        STA P2+1
        JSR res_line
        LDX #<R_B0H
        LDY #>R_B0H
        LDA #<t_b0h
        STA P2
        LDA #>t_b0h
        STA P2+1
        JSR res_line
        LDX #<R_B1L
        LDY #>R_B1L
        LDA #<t_b1l
        STA P2
        LDA #>t_b1l
        STA P2+1
        JSR res_line
        LDX #<R_B1H
        LDY #>R_B1H
        LDA #<t_b1h
        STA P2
        LDA #>t_b1h
        STA P2+1
        JSR res_line
        LDX #<s_ram
        LDY #>s_ram
        JSR p_str
        LDX #15                 ; all 16 read back as written?
        LDY #0
rr_l:
        TXA
        EOR #$A5
        CMP R_RAM,X
        BNE rr_n
        INY
rr_n:
        DEX
        BPL rr_l
        TYA
        JSR p_hex
        CPY #16
        JSR p_pf
        JSR emit
        LDX #<s_rampg
        LDY #>s_rampg
        JSR p_str
        LDA RAMPG
        JSR p_hex
        LDA RAMPG
        CMP #16
        JSR p_yn
        JSR emit
        LDX #<s_off
        LDY #>s_off
        JSR p_str
        LDA R_OFF
        JSR p_hex
        LDA R_OFF
        CMP #$52
        JSR p_pf
        JSR emit
        LDX #<s_back
        LDY #>s_back
        JSR p_str
        LDA CFGCRT
        JSR p_hex
        JSR emit
        JSR emit
done:
        LDX #<s_end
        LDY #>s_end
        JSR p_str
        JSR emit
hang:
        JMP hang

; ---- helpers
res_line:                       ; X/Y = 16 bytes read, P2 = expected: "label: <bytes> PASS/FAIL"
        STX P1
        STY P1+1
        LDY #0
rl_c:
        LDA (P1),Y
        CMP (P2),Y
        BNE rl_x
        INY
        CPY #16
        BNE rl_c
rl_x:
        PHP
        LDY #0
rl_p:
        LDA (P1),Y
        JSR p_chr
        INY
        CPY #16
        BNE rl_p
        PLP
        JSR p_pf
        JMP emit

put_txt:                        ; A = image offset page high byte ($00/$20/$40/$60), X/Y = 16-byte text
        STX P1
        STY P1+1
        JSR win4
        LDY #15
pt_l:
        LDA (P1),Y
        STA $4000,Y
        DEY
        BPL pt_l
        RTS

win4:                           ; slot 4 -> $0E0000 + A*256
        PHA
        LDA #4
        STA MMUSLT
        LDA #0
        STA MMUA0
        PLA
        STA MMUA0+1
        LDA #IMG2
        STA MMUA0+2
        LDA #0
        STA MMUA0+3
        RTS
win4_back:                      ; slot 4 -> C64 RAM $4000 (offset $004000)
        LDA #4
        STA MMUSLT
        LDA #0
        STA MMUA0
        LDA #$40
        STA MMUA0+1
        LDA #0
        STA MMUA0+2
        STA MMUA0+3
        RTS

rd_slot:                        ; A = slot, X = 0 (OLD12) or 4 (OLD13)
        STA MMUSLT
        LDA MMUA0
        STA OLD12,X
        LDA MMUA0+1
        STA OLD12+1,X
        LDA MMUA0+2
        STA OLD12+2,X
        LDA MMUA0+3
        STA OLD12+3,X
        RTS
wr_slot:
        STA MMUSLT
        LDA OLD12,X
        STA MMUA0
        LDA OLD12+1,X
        STA MMUA0+1
        LDA OLD12+2,X
        STA MMUA0+2
        LDA OLD12+3,X
        STA MMUA0+3
        RTS

p_off:                          ; offset at OLD12+X as 7 hex digits (A3 A2 A1 A0)
        LDA OLD12+3,X
        JSR p_hex
        LDA OLD12+2,X
        JSR p_hex
        LDA OLD12+1,X
        JSR p_hex
        LDA OLD12,X
        JMP p_hex

p_pf:                           ; Z set (equal) -> " PASS", else " FAIL"
        BEQ pf_p
        LDX #<s_fail
        LDY #>s_fail
        JMP p_str
pf_p:
        LDX #<s_pass
        LDY #>s_pass
        JMP p_str
p_yn:
        BEQ yn_y
        LDX #<s_no
        LDY #>s_no
        JMP p_str
yn_y:
        LDX #<s_yes
        LDY #>s_yes
        JMP p_str

p_str:                          ; X/Y = screen-code string ended by $FF
        STX P1
        STY P1+1
        LDY #0
ps_l:
        LDA (P1),Y
        CMP #$FF
        BEQ ps_x
        JSR p_chr
        INY
        BNE ps_l
ps_x:
        RTS

p_hex:
        PHA
        LSR A
        LSR A
        LSR A
        LSR A
        JSR p_nib
        PLA
        AND #$0F
p_nib:
        CMP #10
        BCC pn_d
        SBC #9                  ; carry set: 10 -> 1 ('A')
        JMP p_chr
pn_d:
        ORA #$30
p_chr:                          ; A -> line buffer (keeps X, Y)
        STX TX
        LDX LPOS
        CPX #40
        BCS pc_x
        STA LBUF,X
        INC LPOS
pc_x:
        LDX TX
        RTS

emit:                           ; line buffer -> screen row ROW, white; next row
        LDA ROW
        CMP #25
        BCS em_x
        LDX #0
        STX P1
        LDA #>SCREEN
        STA P1+1
        LDA #0
        STA P2
        LDA #>COLRAM
        STA P2+1
        LDY ROW
em_r:
        DEY
        BMI em_go
        LDA P1
        CLC
        ADC #40
        STA P1
        STA P2
        BCC em_r
        INC P1+1
        INC P2+1
        JMP em_r
em_go:
        LDY #39
em_l:
        LDA LBUF,Y
        STA (P1),Y
        LDA #1
        STA (P2),Y
        LDA #$20
        STA LBUF,Y
        DEY
        BPL em_l
        INC ROW
em_x:
        LDA #0
        STA LPOS
        RTS

cls:
        LDX #0
cl_l:
        LDA #$20
        STA SCREEN,X
        STA SCREEN+$100,X
        STA SCREEN+$200,X
        STA SCREEN+$2E8,X
        LDA #1
        STA COLRAM,X
        STA COLRAM+$100,X
        STA COLRAM+$200,X
        STA COLRAM+$2E8,X
        INX
        BNE cl_l
        LDX #39
        LDA #$20
cl_b:
        STA LBUF,X
        DEX
        BPL cl_b
        LDA #0
        STA LPOS
        LDA #$15                ; upper case + graphics
        STA $D018
        RTS

; ---- data (screen-code strings are generated by tools/build_probe.py from probe_strings below)
;@STRINGS
