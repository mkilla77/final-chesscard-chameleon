; UI main-loop hooks (bank 0): the main loop's key check gives the engine its time slices in the port.
; Checked by tools/ui_patch.py: each site must hold JSR $8BDD.
U_POLL = $7018
* = $877F
        JSR U_POLL
* = $87A1
        JSR U_POLL
