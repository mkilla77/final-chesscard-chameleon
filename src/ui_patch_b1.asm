; Final ChessCard UI (C64 ROM 1.3e), bank 1: bank-register writes -> glue (see ui_patch.asm)
U_BANK = $700F
* = $93CC
        JSR U_BANK
* = $93DE
        JSR U_BANK
* = $93E5
        JSR U_BANK
