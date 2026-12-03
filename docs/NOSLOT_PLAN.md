# The Final ChessCard on the Chameleon without a cartridge slot: plan

> Working notes, written while the port was made and tested. "You" is the tester with the real Chameleon.
> Paths such as `crt/`, `release/` and `build/TFCC_CHAMELEON_v1.x.crt` refer to the original working folders;
> in this repository, `python make.py` builds `build/TFCC_CHAMELEON.crt` (see the README).

Goal: start the port as a program, so it doesn't need a Chameleon cartridge slot. Your FC3 stays in slot 3, the
.crt in slot 4 stays mounted, and the chess game starts from a disk image on the SD card.

Starting point: `crt/TFCC_Chameleon_port_TEST4c.crt` (EasyFlash, works on your Chameleon, settings saved in the
cartridge). See `CHAMELEON_PLAN.md` for how it works.

## What it buys, honestly

With TEST4c you can already mount the chess .crt into slot 4 when you want chess and a game .crt when you want
that; the chess settings now stay in its own file. FC3 stays in slot 3 either way. What a no-slot version adds:
- the game .crt in slot 4 stays loaded while you play chess (no re-mounting it afterwards);
- you start it from a .d64 like any program, and engine 1.5 becomes a second file instead of "hold 1";
- settings live in a small file on that .d64, which the Chameleon writes back with the usual "update" prompt.
What it costs: a new loader, a compressor, settings on disk (so the emulated drive must work for the port), and
two new hardware unknowns (below). If slot 4 swapping doesn't bother you, TEST4c is already the end point.

## What the measurements say (27 Nov 2026)

1. **The Chameleon can switch its cartridge emulation from a program.** Config register `$D0F0` (CFGCRT) selects
   the emulated cartridge: `$00` off, `$03` Final Cartridge 3, `$20` EasyFlash, `$FC` plain 16K ROM, and so on
   (programming manual 8.32). The cartridge ROM is wherever MMU slot `$13` points; slot `$12` is the cartridge
   RAM. So a loader can copy the EasyFlash image into free Chameleon memory, point slot `$13` at it and set CFGCRT
   to EasyFlash: the existing port then runs as it does now, with no slot used. A reset brings back the default
   cartridge (FC3).
2. **The file browser starts programs from disk images.** RETURN on a .prg inside a .d64 loads and runs it and
   also mounts the .d64 as drive 8 (user manual, file browser actions). The browser reads the file itself, so a
   40 KB program loads in a moment, not at 1541 speed. The settings file can then sit on the same .d64.
3. **The UI only reads its cartridge, in one configuration** (`tools/cart_use.py`, boot + a move + menus,
   `work/cart_use.txt`): all accesses to `$8000-$BFFF` from UI code and from the interrupt bridge are reads with
   the cartridge in 16K mode and `$01=$37`, except one read at `$170F` with all RAM. The UI never writes there
   (the only writes are the flash driver's commands, in Ultimax mode). So the cartridge could even be faked with
   MMU slots alone (design B).
4. **Size.** What must be loaded: UI banks 32 KB + one engine 32 KB + glue 4 KB = 68 KB; the zero-page swap blocks
   (8 KB) are simple generated code and can be built by the loader. Compressed: zlib 42.7 KB, lzma 38.5 KB; a
   6502 LZ depacker lands in between. With both engines it is 47-63 KB, too tight, so one file per engine.
5. **The glue touches the EasyFlash registers in 8 places** (bank switch `u_bank`, engine entry/exit, bridge
   in/out, IRQ return, `U_HC2`, start-up). Design A keeps all of them; design B replaces them.

## Design A (preferred): an EasyFlash the loader switches on itself

Loader program `TFCC` (one per engine: `TFCC 3.6`, `TFCC 1.5`), started from the .d64 by the file browser:
1. Checks for the Chameleon, enters config mode, maps the MMU registers (as the .crt loader does now).
2. Picks the engine base as now, plus room for a 32 KB cartridge image (UI banks 1-2, a small bank 0) and 256
   bytes of cartridge RAM.
3. Unpacks the UI banks into that image, the engine into its pages, the glue to `$7000`; builds the swap blocks.
4. Interrupts off; from code below `$1000` (an EasyFlash may start in Ultimax mode, where only `$0000-$0FFF` RAM
   is visible): slot `$13` -> the image, slot `$12` -> the RAM page, CFGCRT = `$20`, then `$DE02 = $07`, `$DE00 =
   1` at once.
5. Starts the engine and turbo, then jumps into the UI's own start-up (`$8000` vector), as the KERNAL's cartridge
   check would.
The glue stays as it is. Settings: see below (no EAPI: the "flash" is just RAM now).

## Design B (fallback): MMU stand-in for the cartridge

If the Chameleon refuses CFGCRT changes from a program: CFGCRT = off, and "cartridge on, UI bank b" becomes MMU
slots 8/9 -> bank b `$8000-$9FFF` and slot `$1E` (the BASIC ROM, visible at `$A000` with `$01=$37`) -> bank b
`$A000-$BFFF`. Measurement 3 says the UI sees the same memory as with the EasyFlash. Costs: the 8 places in the
glue change, and the full bridge (UI interrupt while the engine runs, U_HC1/U_HC2) has to map slots 8/9 to the
UI bank and back (two more slot writes each way). The single all-RAM read at `$170F` must be checked.

## Settings without a cartridge

Back to how the original does it, on the .d64: DISK > SAVE SETTINGS writes `BOOT.SET` to drive 8 (replacing the
old one, no file dialog), DISK > LOAD SETTINGS and power-on read it. The original's own routines (`$A0FA`,
`$A09B`, KERNAL serial calls to device 8) do the work; the port only drops the "hold a key" condition at
power-on and gives the save a fixed name. No drive or no file: defaults, as now. The Chameleon writes the .d64
back when its menu asks whether to update the changed image (Update mounted images = ask), like the .crt now.

## Steps

| Step | Work | Check |
|---|---|---|
| 0 | Hardware, no new code, with TEST4c: (a) mount the original disk 1 .d64 and try DISK > LOAD A GAME / SAVE GAME (the port's disk access was never tried on the Chameleon); (b) enter the Chameleon menu during a game and choose "restart C64 (unfreeze)": does the game carry on? | both work, or we know what to fix first |
| 1 | Probe program (small, no chess): switches on an EasyFlash from RAM with CFGCRT/slot `$13`, shows text from two banks, then switches back | done 27 Nov 2026: all PASS on your Chameleon, design A |
| 2 | LZ compressor (Python) + 6502 depacker; loader program; simulator support for CFGCRT and slot `$13` | done in the simulation 27 Nov 2026 (results below); hardware test next |
| 3 | Settings on drive 8: UI patches (fixed name, auto-load), a virtual 1541 in the simulator (KERNAL serial calls) | `set_test.py` adapted: save, write back, power-on, load |
| 4 | .d64 builder: `TFCC 3.6`, `TFCC 1.5`, README | file browser layout checked |
| 5 | Hardware test | starts from the .d64 with FC3 in slot 3 and a game in slot 4; settings kept |

## Risks

- Step 1 may show that CFGCRT or slot `$13` can't be changed from a program, or that the EasyFlash emulation
  needs the menu to set it up: then design B.
- Unfreeze after the Chameleon menu (step 0b) may not restore the port's MMU set-up. That affects TEST4c too; it
  only matters if you return to a running game after entering the menu.
- Settings now depend on the emulated drive with turbo on (IEC access slows the CPU automatically; `turboiec` is
  on in your config). Step 0a tells.
- The loader programs overwrite the C64 memory they were loaded into; starting them again needs the file browser.

## Step 1: the probe (27 Nov 2026)

`crt/TFCC_noslot_probe.prg` (1,710 bytes; source `src/probe_ef.asm`, build `tools/build_probe.py`). Start it from
the file browser (RETURN on the .prg), with your usual set-up (FC3 in slot 3). It changes nothing permanent; reset
or switch off afterwards. It runs entirely below `$1000` and shows one line per check:

| Line | What it shows | Good result |
|---|---|---|
| CORE VERSION | `$D0FE` in config mode | anything but FF (01 = cartridge mode) |
| CARTRIDGE TYPE NOW | CFGCRT when the browser started the program | shows whether FC3 ($03) is active then |
| SLOT $12 / $13 | where the cartridge RAM and ROM are now | information |
| SET EASYFLASH | CFGCRT reads back after writing `$20` | 20 PASS |
| STARTS IN ULTIMAX | marker read at `$F000` right after the switch | YES (as the manual says) |
| BANK 0/1 LOW/HIGH | text read from `$8000` / `$A000` in banks 0 and 1 of our image at `$0E0000` | the text itself, PASS |
| CART RAM $DF00 | 16 bytes written and read back | 10 PASS |
| CART RAM IN SLOT $12 PAGE | the same bytes found in our page `$0E8000` | YES (NO: the cartridge RAM is elsewhere; the port doesn't need it) |
| ROM OFF | `$8000` with the EasyFlash off shows C64 RAM ('R' = 52) | 52 PASS |
| CARTRIDGE TYPE PUT BACK | CFGCRT after restoring | the value from line 2 |

All PASS means design A works. A FAIL on the bank lines or on SET EASYFLASH means design B (MMU stand-in). If the
screen stays black or garbled, the switch itself crashed (please photograph whatever shows).

In the simulation every line passes (`tools/run_probe.py`; `chamsim` now has CFGCRT, writable slots `$12`/`$13`,
and an EasyFlash that reads from Chameleon memory). That only shows the program does what it should: the
simulator follows the manual. Your Chameleon decides.

**Hardware result (27 Nov 2026): every line passes, design A works.** Started from the file browser with your
usual set-up:
- Core version `$D1`: a Chameleon in its docking station (C64 emulation in standalone mode).
- Cartridge type `$03` (FC3 active) when the browser starts a program. Slot `$12` (cartridge RAM) =
  `$0260000`, slot `$13` (cartridge ROM, FC3's image) = `$0A00000`.
- CFGCRT took `$20` (reads 20). The EasyFlash started in Ultimax mode (marker `55 AA` at `$F000`). Banks 0 and 1,
  low and high, read our texts from `$0E0000`; the cartridge RAM worked and lives in the slot `$12` page we set
  (`$0E8000`). With the ROM off, `$8000` showed C64 RAM. FC3 (`$03`) went back in at the end.

So the no-slot loader can switch on its own EasyFlash from Chameleon memory, and the glue stays as it is. FC3's
image at `$0A00000` and the free area at `$0E0000` don't collide. The port's engine base will be `$0F0000`,
because slot `$13` isn't in the low megabyte. Next: step 2 (compressor, loader, simulator), independent of step 0.

## Step 2 results: the loader (27 Nov 2026)

`crt/TFCC_noslot_3.6.prg` (46,152 bytes) and `crt/TFCC_noslot_1.5.prg` (48,448 bytes): one loader per engine,
started from the file browser. No cartridge slot is used, and settings can't be saved yet (step 3).

**How it works** (`src/noslot_loader.asm`, build `tools/build_noslot.py <3.6|1.5> <out.prg>`):
- **Start:** finds the Chameleon, enters config mode, maps the MMU registers, switches the cartridge emulation off
  (CFGCRT = 0, so FC3 is out of the way and all C64 RAM is visible), turns turbo on, blanks the screen, and notes
  the UI's MMU slots.
- **Unpacking:** a table of parts, each unpacked (or filled, or generated) through an 8 KB window at `$E000` (MMU
  slots 14 and 15) straight into Chameleon memory:
  - EasyFlash image at `$0C0000`: bank 0 empty with an RTI, vectors and a reset routine; UI banks 1-2; bank 8
    empty;
  - cartridge RAM page at `$0E8000`;
  - engine RAM pages, engine image and both zero-page swap blocks (generated) at `$0F0000`;
  - last, the glue page directly to `$7000`.
- **Then, as the .crt loader does:** fills the MMU tables, sets slot `$12` -> `$0E8000` and slot `$13` ->
  `$0C0000`, CFGCRT = `$20` (EasyFlash, starts in Ultimax mode), ROM off, START (the engine's reset code), UI
  bank, KERNAL reset -> the UI's CBM80.
- **Reset with our EasyFlash still selected:** bank 0's reset routine copies a trampoline to `$0200` that switches
  the cartridge emulation off and runs the KERNAL reset, so you get BASIC (FC3 again after a power cycle or
  "reset with cartridge").
- **Size:** the code stays below `$1000` (`$0801-$0C5B`); the packed data runs to `$BC46` (3.6) or `$C53E`
  (1.5), below the `$D000` limit.

**Compression** (`tools/lz.py`): a ZX7-style bit format with an optimal parse (literal = flag + byte; match =
flag + Elias-gamma length + 1-byte offset up to 128 or 11-bit offset up to 2176). The UI, one engine and the glue
come to 45.0 KB (3.6) or 47.3 KB (1.5), close to zlib. An earlier byte-oriented format came to 50.8 KB and didn't
fit. Each part is checked against the Python reference decoder at build time.

**Simulation** (`chamsim.cham_system()` starts a .prg the way the file browser does: KERNAL reset to BASIC,
program loaded, SYS 2061; the cartridge type, slots `$12`/`$13` and an EasyFlash reading from Chameleon memory are
modelled):
- `tools/noslot_check.py`: stopped at the call of START, the no-slot set-up is byte for byte the .crt's (UI banks,
  engine RAM, engine image, both swap blocks, glue page with MMU tables, MMU slots), for 3.6 and 1.5.
- `run_cham.py`, 3 moves at 5 s on 3.6: card traffic 411/495/408 bytes and IRQ latency as with TEST3/TEST4c, no
  traps (`work/meas_noslot36.txt`). Engine 1.5: 191 bytes for its first move, the same as the .crt with "1" held
  under the same conditions.
- `spr_game.py`: 0 bad sprite lines out of 412,000 (`work/sprg_noslot36.txt`).
- SAVE SETTINGS: "Could not Save Settings" (no flash driver in the image), nothing written, everything restored.
- `tools/noslot_reset.py`: a reset with our EasyFlash still selected ends in BASIC with the cartridge emulation off.

**Things to try on your Chameleon** (FC3 in slot 3 as usual; mount any .crt in slot 4 first if you like)
1. Copy both .prg files to the SD card and start `TFCC_noslot_3.6.prg` from the file browser (RETURN). After a
   moment of black screen the board should appear, like TEST4c.
2. Play a few moves: speed and graphics should be as with TEST4c.
3. Afterwards, Chameleon menu: is your slot 4 cartridge still there (start it with "4")? Does "reset with
   cartridge" bring FC3 back?
4. Also try a plain reset during the game: BASIC (or FC3, if the Chameleon restores it by itself).
5. `TFCC_noslot_1.5.prg` the same way (the older engine).

**Hardware result (28 Nov 2026):** both loaders start and play, at the same speed as TEST4c and with clean
graphics. But the main point of the no-slot version failed:
- After a chess session, your slot 4 cartridge wasn't there any more, and "reset with cartridge" didn't bring FC3
  back.
- During the game the white button (the cartridge freeze button) does nothing, and red (reset) gives BASIC, via the
  loader's reset routine.

Likely cause (not checked): the loader repoints MMU slots `$12`/`$13` (cartridge RAM/ROM) and the cartridge type.
The Chameleon menu seems to assume they are still where it left them, so its cartridges read our image. White doing
nothing is normal: an EasyFlash has no freezer, and the port never touches the button configuration (`$D0FB`), so
it doesn't conflict with the FC III+ button patch, where black = menu, white = freeze/restart and red = reset.
Making it clean would mean knowing what the unpublished menu expects, or a power cycle after every chess session.

**Status: on hold.** TEST4c (the .crt) does the job, and with the settings kept in its own file, swapping it in and
out of slot 4 costs little. The code (`src/noslot_loader.asm`, `tools/build_noslot.py`, `tools/lz.py`, the
simulator's no-cartridge mode) stays for reference; the compressor and the "start from a .prg" path are useful for
other targets.
