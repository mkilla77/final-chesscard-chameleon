; EasyFlash bank 0, high chip: boot stub. The EasyFlash starts in Ultimax mode, so this runs at $E000.
; It silences interrupt sources and copies the loader (stored at $E100, assembled for $0800) to RAM.
LOADER_SRC = $E100
LOADER = $0800

* = $E000
reset:
        SEI
        CLD
        LDX #$FF
        TXS
        LDA #$7F
        STA $DC0D               ; CIA interrupts off
        STA $DD0D
        LDA #0
        STA $D01A               ; VIC interrupts off
        LDX #0
cl:
        LDA LOADER_SRC,X
        STA LOADER,X
        LDA LOADER_SRC+$100,X
        STA LOADER+$100,X
        LDA LOADER_SRC+$200,X
        STA LOADER+$200,X
        LDA LOADER_SRC+$300,X
        STA LOADER+$300,X
        INX
        BNE cl
        JMP LOADER
nmi:
        RTI

* = $FFFA
        .byte <nmi, >nmi, <reset, >reset, <nmi, >nmi
