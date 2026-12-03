; Final ChessCard engine for the Chameleon port: changes to the card ROM after RAM relocation.
; Applies to card ROM 3.6 and 1.5 (their communication code $FD00-$FFFF is identical).
; Input: build/TFCC_BROM_x_ram4200.bin (card RAM $0200-$1FFF already moved to $4200-$5FFF).
; Assembled with tools/asm6502.py; tools/engine_patch.py checks every site against the original bytes.
;
; Shared page $7000-$7FFF (MMU slot 7, visible to UI and engine):
;   $7E00-$7EFF engine-side helpers at fixed addresses (src/engine_helpers_v0.asm two-CPU check,
;               src/engine_helpers_v1.asm single-CPU port)
;   $7FF8       SUB  byte from the C64 to the card (was the card's latch read at $7FF8)
;   $7FF9       MAIN byte from the card to the C64 (was the card's latch write at $7FF8)

SUB  = $7FF8
MAIN = $7FF9
P0   = $FB          ; the card's $00/$01 pointer: on the 6510 $00/$01 are the processor port

H_NMIPRO = $7E00
H_NMIEPI = $7E10
H_RX16   = $7E18
H_WAIT   = $7E20
H_BOOT   = $7E30
H_IDLE   = $7E40
H_HALT   = $7E50
H_CMD1   = $7E58
H_BLK    = $7E68

; ---- latch writes go to MAIN (operand $7FF8 -> $7FF9); latch reads keep reading SUB at $7FF8
* = $FE1C
        STA MAIN                ; NMI handler: reply
* = $FE79
        STA MAIN                ; block upload: ack
* = $FE9B
        STA MAIN                ; block download: low nibble
* = $FEB1
        STA MAIN                ; block download: high nibble
* = $FEE5
        STX MAIN                ; receive byte: ack
* = $FF14
        STA MAIN                ; send byte
* = $FF2F
        STA MAIN                ; halt: last byte
* = $FF39
        STA MAIN                ; default handler: $7E
* = $FF47
        STA MAIN                ; command 0: $7F

; ---- 65C02 instructions -> plain 6502
* = $FDD7                       ; was PHX / PHY / CMP #$FE
        JMP H_NMIPRO
* = $FE27                       ; was PLY / PLX / PLA / RTI
        JMP H_NMIEPI
* = $FED7                       ; was PLX / TAY / RTS
        JMP H_RX16

; ---- waits for the next byte from the C64 (was CPX #$00 / BNE *): in the port they hand time to the UI
* = $FEA4
        JSR H_WAIT
        NOP
* = $FEBF
        JSR H_WAIT
        NOP
* = $FEE8
        JSR H_WAIT
        NOP
* = $FF17
        JSR H_WAIT
        NOP
* = $FF7C                       ; boot: wait for command 1 (was LDA $5F8B / BEQ *)
        JSR H_BOOT
        NOP
        NOP
* = $8008                       ; engine main loop: wait for a command (was LDA $05 / BEQ *)
        JSR H_IDLE
        NOP
* = $FF32                       ; command 26 halt (was JMP *)
        JMP H_HALT

; ---- card addresses sent by the C64: move $0200-$1FFF to $4200-$5FFF
* = $FE37                       ; command 1 start address (was STX $5F8A / STY $5F8B)
        JSR H_CMD1
        NOP
        NOP
        NOP
* = $FE41                       ; command 2 block upload address (was STX $00 / STY $01)
        JSR H_BLK
        NOP
* = $FE86                       ; command 3 block download address (was STX $00 / STY $01)
        JSR H_BLK
        NOP

; ---- the card's $00/$01 pointer -> P0/P0+1 ($FB/$FC)
* = $FD6A
        STY P0                  ; checksum (command 22)
* = $FD6C
        STY P0+1
* = $FD6F
        LDA P0
* = $FD73
        STA P0
* = $FD76
        LDA P0+1
* = $FD7A
        STA P0+1
* = $FD83
        LDA P0
* = $FD85
        ORA P0+1
* = $FE5F
        STA (P0),Y              ; block upload
* = $FE64
        INC P0+1
* = $FE95
        LDA (P0),Y              ; block download
* = $FEAA
        LDA (P0),Y
* = $FEBD
        INC P0+1

; ---- engine stack: the 6510 shares page 1 with the UI; the engine keeps $0121-$017F (the UI has code at
;      $0100-$011A and its own stack, plus the glue bridge, at $0180-$01FF)
* = $FF4A
        LDX #$7F

; ---- command 22 RAM self-test would write test patterns over the UI's memory: report "RAM OK"
* = $FD33
        LDA #$4B
        RTS
