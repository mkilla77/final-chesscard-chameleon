===============================================================================
 THE FINAL CHESSCARD  -  Turbo Chameleon 64 edition                  v1.2
 EasyFlash cartridge image, no ChessCard hardware needed          Dec 2026
===============================================================================

WHAT IT IS
----------
The Final ChessCard (TASC, Rotterdam, 1989/90) was a C64 cartridge with its
own chess computer on board: a 65SC02 at 5 MHz with its own ROM and battery
RAM. The C64 only drew the board and the menus; the card did the thinking.
Because of that second CPU, it has only run on the real card, in Denise and
in MAME.

This edition runs the card's chess engine on the Turbo Chameleon 64's own CPU
in turbo mode, next to the original C64 program. The Chameleon's memory
manager gives each its own memory, so neither the C64 program nor the engine
had to be rewritten: both run as they were, connected by a small layer that
stands in for the card's hardware. The result plays like the original card,
noticeably faster.

Contents:
  - C64 program: ROM 1.3e (English, by jani - worldofjani.com)
  - chess engine: card ROM 3.6 (the newer, stronger one, default)
                  and card ROM 1.5 (the original 1990 engine)


FILES
-----
  TFCC_Chameleon_port_v1.2.crt
                    the cartridge (EasyFlash, 139,600 bytes)
  TFCC_Disk1.d64    original disk 1: opening books (open, halfopen,
                    halfgesloten, gesloten/flank), printer drivers (7, 8 and
                    24 pin), 100 classic games, autoplay settings
  TFCC_Disk2.d64    original disk 2: piece sets ("figuren"), demo games,
                    example settings files
  README.txt        this file

The original German manual (scanned) is in the folder:
"The Final Chesscard - Anleitung.pdf".


WHAT YOU NEED
-------------
  - Turbo Chameleon 64 (V2), core Beta-9r or later.
    Tested in the docking station (standalone mode). Turbo is switched on by
    the cartridge itself. The REU may be on or off.
  - A mouse (1351 or the Chameleon's PS/2 mouse) or a joystick, as with the
    original card.

It does NOT run on: VICE, EasyFlash 3, Kung Fu Flash, the Ultimate 64 / II+ /
C64 Ultimate, or a plain C64. It needs the Chameleon's memory manager (MMU).
For the original card use Denise or MAME instead.


STARTING
--------
1. Copy the .crt to the Chameleon's SD card. Keep a copy of the original
   file somewhere else: the file itself is rewritten when settings are saved.
2. In the Chameleon file browser, press RETURN on the .crt and pick a
   cartridge slot (3 or 4; EasyFlash cartridges only fit there).
3. The board appears after a moment. Card ROM 3.6 is used.
   Hold "1" while the cartridge starts for card ROM 1.5 instead.

Menus: move the pointer into the strip above the board and hold the fire
button: the menu bar (OPTIONS, BOARD, SETTINGS, DISK, FEATURES) appears. Drag
down to an item and let go. Moves are made by dragging a piece.


SAVING YOUR SETTINGS
--------------------
The original card saved settings only as disk files. This edition keeps them
in the cartridge:

  DISK > SAVE SETTINGS   level, play mode, colours and so on go into the
                         cartridge ("CARTRIDGE - Settings Saved")
  DISK > LOAD SETTINGS   brings back the saved settings
                         ("No Settings Saved" if there are none yet)
  At power-on            the saved settings load by themselves.

The Chameleon keeps cartridge changes in its memory. To keep them after
switching off, the .crt on the SD card has to be updated:
  - when you enter the Chameleon menu it asks "Cartridge image(s) have
    changed": choose "update" (Options > Cartridge Settings > Update mounted
    images = ask or always), or
  - save the cartridge with F4 in the file browser.
The next time you start the same .crt, your settings are there.

Holding a key at power-on still loads BOOT.SET from drive 8, as the original
does, so settings files on disk can still be used that way.


GAMES ON DISK
-------------
  DISK > SAVE GAME     click into the name field, type the name, press
                       RETURN, then Save.
  DISK > LOAD A GAME   pick the game, then:
      Load     goes to the move where the game was saved and carries on
               from there. Use this to continue a saved game.
      Replay   opens the game at the start position, with all its moves
               in memory: step through them with the arrow buttons under
               the move number (up arrow = next move).
(On the original card these two buttons work the other way round.)

If it is the computer's turn after a DISK menu item (for example after
saving or loading a game while it was thinking), the computer carries on
and plays its move. The original card stopped and waited for OPTIONS >
MOVE. After Replay the computer waits: when you have stepped to the
position you want, choose OPTIONS > MOVE to let it play from there.

  DISK > LOAD OPENING BOOK   loads one of the four books from disk 1. The
                       computer then answers from that book, at once, and
                       the top line shows "book" (INFO MODE on).
  DISK > LOAD EXPANSION      not available in this edition: it shows a
                       message and the game carries on (see KNOWN LIMITS).


BUTTONS (Chameleon)
-------------------
  black   Chameleon menu
  white   nothing (the white button is the cartridge's freeze button, and an
          EasyFlash cartridge has no freezer)
  red     reset: the chess cartridge starts again, also while the
          computer is thinking


KNOWN LIMITS
------------
  - Disk transfers run at normal C64 speed: the cartridge switches the
    turbo off while the drive is busy and back on afterwards.
  - DISK > LOAD / SAVE SETTINGS use the cartridge, not the floppy.
  - DISK > LOAD EXPANSION (printer drivers, NO KINGS) cannot work in this
    edition: expansions load into the memory where this edition keeps the
    link between the C64 program and the chess engine. The menu item only
    shows "Not available in the Chameleon edition" (in v1.1 it froze or
    crashed the program).
  - If the screen ever switches to a text page headed "BRK AT ..." and
    ending "TFCC PORT CRASH. PLEASE PHOTOGRAPH.", the program has crashed:
    a photo of that page shows where. Press reset (red) to start again.
  - Returning to a running game from the Chameleon menu works ("restart C64
    (unfreeze)"). Starting another cartridge from the menu restarts the chess
    cartridge when you come back; the game in progress is lost.
  - Tested in the docking station only, not with the Chameleon plugged into
    a real C64.


TECHNICAL NOTES
---------------
  - EasyFlash .crt (hardware type 32), banks 0-8:
      bank 0       boot code, loader, flash driver (EAPI, replaced by the
                   Chameleon's own when it loads the .crt), crash report
      banks 1-2    the C64 program (ROM 1.3e, patched)
      banks 3-6    the two engines (card ROMs 3.6 and 1.5, relocated)
      bank 7       the connecting layer ("glue") and zero-page swap code
      bank 8       saved settings (a log of 64-byte records; erased and
                   restarted automatically when full)
  - At start the loader copies the engine into free Chameleon memory and
    gives it its own memory map through the MMU. The C64 program and the
    engine take turns on the one CPU; the screen's interrupts are always
    served at once.
  - At start the loader resets the memory manager's map first, because the
    Chameleon keeps it through a reset (that is what made reset during the
    computer's turn hang in v1.0).
  - No bank of the image is empty: the Chameleon leaves out empty banks when
    it writes a .crt back, which would shift the file and lose the settings.
  - SHA-1 of the cartridge as released:
      5575d0ec9e25a0790765c133f7e0b5bb40fa6ba9

CREDITS
-------
  The Final ChessCard: TASC, Rotterdam, 1989/1990 (C64 program and card
  ROMs). English C64 ROM 1.3e: jani (worldofjani.com).
  Turbo Chameleon 64: Individual Computers.
  Chameleon port: 2026.

The ChessCard ROMs are TASC's software. This edition contains patched copies
of them and is meant for your own use.
===============================================================================

MORE INFO
---------

https://blog.worldofjani.com/?p=3460
https://www.spacious-mind.com/html/the_final_chess_card_for_commo.html