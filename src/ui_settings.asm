; Final ChessCard port, step 4c: UI bank 0 stubs for settings kept in the cartridge flash (src/settings_v1.asm).
; Placed in a free area of UI bank 0 ($9B51-$9BFF, $FF in the original ROM, not referenced anywhere).
; build_crt.py patches the callers:
;   $871D  boot, before the keyboard check for BOOT.SET:  LDA #0 / STA $DC00  ->  JSR st_boot / NOP / NOP
;          (saved settings load first; holding a key still loads BOOT.SET from drive 8 afterwards, as before)
;   $8266  DISK > SAVE SETTINGS: file dialog + JSR $9C7B  ->  JSR st_save (always returns C set: message shown)
;   $82A7  DISK > LOAD SETTINGS: file dialog + JSR $9C78  ->  JSR G_LOAD (C set: the UI applies them, $82C5)
;   $82B5  LOAD SETTINGS error message pointer  ->  m_none
; Messages use the UI's message box ($9C00, X/Y = definition): width byte, title, button, second button (empty),
; then text lines [$02][x][y] text, ended by $00. Capitals are shifted PETSCII ($C1-$DA), lower case $41-$5A.

G_SAVE = $7600
G_LOAD = $7603
MSGBOX = $9C00

* = $9B51
st_boot:
        JSR G_LOAD
        LDA #$00
        STA $DC00
        RTS
st_save:
        JSR G_SAVE
        LDX #<m_saved
        LDY #>m_saved
        BCS ss_msg
        LDX #<m_fail
        LDY #>m_fail
ss_msg:
        JSR MSGBOX
        SEC
        RTS
m_saved:                        ; CARTRIDGE / Settings Saved / Continue
        .byte $21, $C3, $C1, $D2, $D4, $D2, $C9, $C4, $C7, $C5, 0
        .byte $C3, $4F, $4E, $54, $49, $4E, $55, $45, 0, 0
        .byte $02, $1A, $24, $D3, $45, $54, $54, $49, $4E, $47, $53, $20, $D3, $41, $56, $45, $44, 0, 0
m_fail:                         ; CARTRIDGE / Could not Save Settings / Continue
        .byte $21, $C3, $C1, $D2, $D4, $D2, $C9, $C4, $C7, $C5, 0
        .byte $C3, $4F, $4E, $54, $49, $4E, $55, $45, 0, 0
        .byte $02, $1A, $24, $C3, $4F, $55, $4C, $44, $20, $4E, $4F, $54, $20, $D3, $41, $56, $45, $20
        .byte $D3, $45, $54, $54, $49, $4E, $47, $53, 0, 0
m_none:                         ; CARTRIDGE / No Settings Saved / Continue
        .byte $21, $C3, $C1, $D2, $D4, $D2, $C9, $C4, $C7, $C5, 0
        .byte $C3, $4F, $4E, $54, $49, $4E, $55, $45, 0, 0
        .byte $02, $1A, $24, $CE, $4F, $20, $D3, $45, $54, $54, $49, $4E, $47, $53, $20, $D3, $41, $56, $45, $44
        .byte 0, 0
UI_SET_END:
