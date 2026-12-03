# The Final ChessCard on the Turbo Chameleon 64 V2: build plan

> Working notes, written while the port was made and tested. "You" is the tester with the real Chameleon.
> Paths such as `crt/`, `release/` and `build/TFCC_CHAMELEON_v1.x.crt` refer to the original working folders;
> in this repository, `python make.py` builds `build/TFCC_CHAMELEON.crt` (see the README).

Target: an EasyFlash `.crt` that runs on the Chameleon (core Beta-9r) with no ChessCard. The engine runs on the
Chameleon's 6510 in turbo mode, the UI runs as it does now, and the Chameleon's MMU gives each its own memory.
Measurements behind every number here are in `FEASIBILITY.md` and come from `tools/` (two-CPU simulation).

## Status and where to resume (1 Dec 2026)

**Current build: `crt/TFCC_Chameleon_port_TEST7.crt` = release v1.2, in `release/` with its README as
`TFCC_Chameleon_port_v1.2.crt`** (= `build/TFCC_CHAMELEON_v1.2.crt` = `build/TFCC_CHAMELEON.crt`, SHA-1
`5575d0ec9e25a0790765c133f7e0b5bb40fa6ba9`). Confirmed on your Chameleon (docking station, core Beta-9r, turbo on,
works with the 16 MB REU on too):
- plays at turbo speed with clean graphics;
- DISK > SAVE / LOAD SETTINGS use the cartridge flash, and the settings load at power-on; they survive in the .crt
  when you answer "update" in the Chameleon menu or save with F4 in the file browser;
- disk directory, SAVE GAME and LOAD A GAME work (transfers at 1 MHz). Since v1.2 Load goes to the saved move and
  Replay opens the game at move 0 (the original card has them the other way round), and after any DISK item the
  computer carries on by itself if it is its turn (step 4e). Opening books work; LOAD EXPANSION shows a message;
- red reset works, also while the computer is thinking;
- card ROM 3.6 by default, hold "1" at power-on for 1.5.

Earlier releases: v1.1 = `crt/TFCC_Chameleon_port_TEST5.crt` (= `build/TFCC_CHAMELEON_v1.1.crt`, SHA-1
`846fac0f...`; halted after a save/load on the computer's turn until OPTIONS > MOVE, LOAD EXPANSION crashed);
v1.0 = `crt/TFCC_Chameleon_port_TEST4c_final.crt` (SHA-1 `d68028b1...`; crashed on disk load/save and on reset
during thinking). Neither is in `release/` any more. TEST6 was never tested on its own (TEST7 includes it).

Rebuild: `python tools/build_crt.py build/TFCC_CHAMELEON.crt`. Main checks:
- `tools/run_cham.py <crt> 5 "e2-e4,g1-f3,f1-c4"`: play and timing;
- `tools/spr_game.py <crt> 5 "..."`: sprite lines;
- `tools/set_test.py <crt>` (env `CHAM=cfg,mmu`, `WRITEBACK=cham` for the pessimistic Chameleon models): saved
  settings;
- `tools/crt_settings.py <crt>`: what a written-back .crt holds.

Open:
- Printer drivers and NO KINGS (expansions) cannot work: they load into the glue page `$7000` (step 4e).
- Optional, not requested: settings to/from a floppy file as well; quit to FC3 BASIC instead of stock BASIC
  (risky).
- The no-slot version (`NOSLOT_PLAN.md`) is on hold: it plays, but disturbs the Chameleon's cartridge slots
  afterwards.
- Idea, nothing started: an MMU-free build for the C64 Ultimate (and Ultimate 64 / II+, EasyFlash 3 + REU, VICE),
  sketched in `FEASIBILITY.md`: engine in C64 RAM `$8000-$FFFF`, its variables in free UI pages, REU for the UI's
  screen copy, turbo through `$D031`.

> **Hardware test, 26 Nov 2026: it works on the real Chameleon.** Core Beta-9r, turbo on (no speed limit, `$D030`
> bit on, IEC sensitive on), REU off, cartridge slot 3 set to Final Cartridge 3. `TFCC_Chameleon_port_TEST.crt`
> (card ROM 3.6) booted, a full game was played to checkmate (15 moves, the computer won), and the menus (OPTIONS,
> BOARD, SETTINGS, DISK, FEATURES) work. Speed is "quite fast, playable".
> **Graphical glitches: fixed, confirmed on the hardware (26 Nov 2026).** Short horizontal dashes in sprite
> colours appeared on a few squares. Step 4a (`TEST2`) fixed late multiplexer interrupts, but the hardware test
> (26 Nov, photos and video) still showed the dashes. They came from the opposite problem: in turbo the multiplexer
> wrote the next rank's sprite values *too early*, so each rank's last 1–2 sprite rows used the next rank's shape,
> position and colour. `crt/TFCC_Chameleon_port_TEST3.crt` moves the 8 multiplexer interrupts 3 lines later. In the
> simulation, sprite lines drawn with wrong values dropped from 5–8% to 0, and on your Chameleon the dashes are gone.
> See "Step 4b results".
> **Saved settings: done, confirmed on your Chameleon with TEST4c (27 Nov 2026).** DISK > SAVE SETTINGS
> goes into the cartridge flash, and the settings load at power-on. The Chameleon has to write the .crt back to the
> SD card to keep them. `TEST4` did not boot on your Chameleon: it called the Chameleon's own flash driver at every
> power-on. TEST4b only calls it when you save, and repairs the Chameleon set-up after it: works on your
> Chameleon. `crt/TFCC_Chameleon_port_TEST4c_final.crt` also keeps the settings when the Chameleon writes the .crt back
> (no empty banks). See "Step 4c results" at the end.

## What the measurements fix

| Fact (measured) | Consequence |
|---|---|
| VIC bank 0: screen `$0400`, bitmap `$2000`, sprites `$0C00–$0CFF` | the VIC never reads `$4000–$FFFF`; MMU slots 4–15 can differ per context without touching the display |
| The UI never touches `$4000–$5FFF` from its IRQ handler, and never writes `$8000–$FFFF` from it | an IRQ in engine time needs no MMU change |
| The UI's IRQ handler uses 46 zero-page bytes, the stack down to `$DF`, cartridge ROM (`$9xxx`, `$B9xx`), RAM code at `$1900` and `$6009–$62B4`, KERNAL keyboard scan, `$DF00` and `$DEFC` | in engine time an IRQ needs: cartridge on, `$01=$37`, those zero-page bytes swapped, the UI's stack |
| The UI writes `$4000–$4167`, `$5D00–$5FFF`, `$CF00`, `$FD30–$FD4F`, `$FFE7–$FFFF` outside its IRQ | all inside slots 4–5 or 8–15, so the UI keeps its own copy there; no clash |
| `$7000–$7FFF` is never written by the UI | room for the glue code, shared by both contexts |
| Engine: zero page 210 bytes, stack ≤ 26 bytes, RAM `$0200–$1FFF` | ZP is swapped by copying; page 1 is split; RAM is relocated to `$4200–$5FFF` (phase 1, done) |

## Memory map per context

| Range | MMU slot | UI context | Engine context |
|---|---|---|---|
| `$0000–$00FF` | 0 | UI zero page | engine zero page (copied in and out) |
| `$0100–$01FF` | 0 | UI stack `$01C0–$01FF` | engine stack `$0140–$01BF` |
| `$0200–$3FFF` | 0–3 | UI (screen, sprites, IRQ code, bitmap) | same; VIC keeps showing it |
| `$4000–$5FFF` | 4–5 | UI's own RAM | **engine RAM** (relocated `$0200–$1FFF`) |
| `$6000–$6FFF` | 6 | UI RAM code (used by the IRQ) | same |
| `$7000–$7FFF` | 7 | glue, scheduler, IRQ bridge, latch mailbox | same |
| `$8000–$BFFF` | 8–11 | EasyFlash ROM banks (UI) / UI RAM underneath | **engine image** (RAM), cartridge off |
| `$C000–$FFFF` | 12–15 | UI RAM, I/O, KERNAL | **engine image** (RAM, `$01=$34`) |

A context switch rewrites 10 MMU slots (`$D0AF` slot, `$D0A0–$D0A3` offset; Turbo I/O speed), copies zero page,
sets `$01` and EasyFlash `$DE02`, and swaps S. About 2,500 cycles, or roughly 0.25 ms in turbo.

## Pieces to build

1. **Engine image** (from card ROM 3.6, and 1.5 as an option):
   - RAM relocated by `$40` pages (`tools/reloc.py`, verified);
   - the communication block `$FDC3–$FFFF` changed to plain 6502: latch accesses go to the mailbox at `$7FF8/$7FF9`
     in the glue page, and the 65C02 instructions are replaced (done in step 2);
   - vectors at `$FFFA–$FFFF` point to the glue at `$7000` (step 3).
2. **UI patches** (C64 ROM 1.3e banks 0–1):
   - 31 latch accesses (`$DF00`, counting the wait loops): reads become reads of the mailbox, writes and wait loops
     call the glue. On the Chameleon `$DF00` is EasyFlash RAM, so a write can't be caught there;
   - 15 bank writes (`$DEFC`, bit 0 bank, bit 1 off): map to EasyFlash `$DE00`/`$DE02`.
3. **Glue at `$7000–$7FFF`**:
   - **latch emulation**: a UI byte to the card runs the engine's own NMI handler at once, as a nested context
     (exactly what the hardware does). The reply is in the mailbox before the UI polls it. About 0.5 ms per byte in
     turbo; the once-a-second status poll (23 bytes) costs about 10 ms;
   - **multi-byte commands**: the card's handler waits inside its NMI for the next byte (`$FEE8`, `$FEA4` spin
     until a nested NMI arrives). In the port those waits hand control back to the UI until the next byte is in
     the mailbox;
   - **block commands 2 and 3** (`$FE3E`, `$FE83`) copy to and from card RAM at an address the C64 sends. The glue
     adds the relocation offset when that address falls in `$0200–$1FFF` (done in the engine helpers, step 2). The
     games played so far never used them on that range; loading and saving games probably will;
   - **IRQ bridge**: an IRQ in engine time switches to the UI stack, swaps the UI's zero-page bytes in, turns the
     cartridge on with the UI's bank and `$01=$37`, runs the KERNAL IRQ entry (`$FF48` → `$0314` → `$1900`), then
     switches back;
   - **scheduler**: CIA 2 timer NMI (the UI doesn't use NMI). The UI main loop gets a slice of each frame, the
     engine the rest. When the engine idles at `$8008`, the UI gets everything.
4. **Start-up** (EasyFlash bank 0, Ultimax boot): detect the Chameleon (`$D0FE=$2A`, read the core version), map
   the MMU registers (`$D0FA` bit 1), allocate the engine's memory (free Chameleon RAM, MMU offsets), copy the engine
   image from flash, switch turbo on (`$D0F3`: bit 7, limit 0 = maximum, Auto Speed on so disk access still works),
   then start the UI's own start-up code.
5. **Saved settings**: the card's battery RAM becomes a flash sector in the EasyFlash image. Beta-9r can write
   EasyFlash `.crt` files back when you enter the menu.

## Testing without the hardware

VICE and Denise don't emulate the Chameleon MMU, so the simulation (`tools/cosim.py`) gets a Chameleon model: MMU
slots, EasyFlash banking and the turbo register. The port must play the same games as the original card in the
simulation before it goes onto your Chameleon. The final tests are on your machine.

## Order of work

| Step | Work | Check |
|---|---|---|
| 1 | Engine RAM relocation | done; see `FEASIBILITY.md`, phase 1 results |
| 2 | Communication block rewrite + glue latch emulation, still two CPUs in the simulation | done; see "Step 2 results" below |
| 3 | Single-CPU build in the simulation: MMU model, IRQ bridge, scheduler, single-CPU glue, EasyFlash `.crt` | done; see "Step 3 results" below |
| 4 | Turbo, start-up, saved settings, disk | runs on your Chameleon: graphics fixed (4a, 4b); saved settings (4c, TEST4c = v1.0); disk, reset, crash screen (4d, TEST5 = v1.1) |
| 5 | No cartridge slot: start from a .d64, settings on the .d64 | on hold, see `NOSLOT_PLAN.md`: plays, but disturbs the Chameleon's cartridges afterwards |

## Step 2 results (26 Nov 2026)

Both sides now talk through a software interface instead of the card's latch hardware. Checked in the two-CPU
simulation against the untouched original.

**Engine image** (`build/TFCC_ENGINE_3.6.bin`, `TFCC_ENGINE_1.5.bin`; source `src/engine_patch.asm`,
builder `tools/engine_patch.py`). On top of the relocation, 63 bytes change:
- the 9 latch writes go to `MAIN` (`$7FF9`); the 4 latch reads keep reading `SUB` (`$7FF8`);
- the 5 65C02 instructions (PHX, PHY, PLY, PLX in the NMI handler, and a PLX at `$FED7` that the first count
  missed) are replaced by plain 6502 helpers;
- the 6 waits (4 for the next byte, the boot wait, the engine's idle loop at `$8008`) and the halt loop call helpers.
  In the single-CPU build those helpers hand time to the UI;
- card addresses sent by the C64 (commands 1, 2, 3) are moved into `$4200–$5FFF` when they fall in
  `$0200–$1FFF`;
- the RAM self-test (command 22) reports "OK" without writing patterns over the UI's memory;
- the ROM checksum word at `$FFE6` is recomputed, so the self-test still gives the original answer.
Helpers: 79 bytes at `$7E00`, identical for both ROMs.

**UI** (`build/TFCC_UI_1.3e_port.bin`; sources `src/ui_patch.asm`, `src/ui_patch_b1.asm`, builder
`tools/ui_patch.py`). All 46 `$DExx/$DFxx` accesses are patched (31 latch, 15 bank register). The builder fails if
a scanned access isn't covered, or if a replacement doesn't fit. The one deliberate exception is the open-bus read at
bank 1 `$9892`, a random-seed mixer. The UI copies patched code to RAM at `$0100`, `$1900` and `$5D00` and runs it
there, and the patches travel along.

**Glue interface** (shared page, MMU slot 7). Step 2 uses `src/glue_ui_v0.asm`; step 3 implements the same entry
points for one CPU:

| Address | Name | Called by | Does |
|---|---|---|---|
| `$7000` | `U_STA` / `U_STX` / `U_STY` (`$7003`, `$7006`) | UI | send A/X/Y to the card |
| `$7009` | `U_WCMP` / `U_WCPX` (`$700C`) | UI | wait until `MAIN` <> A/X |
| `$7015` | `U_WCPXF` | UI | the same, flashing the border like the original loop at `$BDFC` |
| `$700F` | `U_BANK` / `U_BANKX` (`$7012`) | UI | card bank register → EasyFlash: card bank b = EF bank b+1, 16K mode `$07`, off `$04`, bit 7 locks |
| `$7E00–$7E4E` | engine helpers | engine | see `src/engine_patch.asm` |
| `$7FF8` / `$7FF9` | `SUB` / `MAIN` | both | byte to the card / byte from the card |
| `$7FFD` / `$7FFE` | `LOCK` / `TMP` | glue | bank lock flag / NMI prologue scratch |

EasyFlash layout: bank 0 holds the start-up code (step 3), banks 1–2 the UI, and the following banks the engine
images.

**Verification** (`tools/verify2.py`, `tools/verify_port.py`): the patched pieces play the same games as the
original (UI 1.3e + card ROM, unmodified). Patch sites and glue are charged the cycles of the instructions they
replace, so the comparison is exact. In every run the latch traffic was identical byte for byte and cycle for cycle,
nothing touched a trap, and no 65C02 instruction was executed:
- engine alone: 3.6 in 3 games, 1.5 in 2 games;
- UI alone: 3 games;
- UI and engine together: 3.6 in 2 games, 1.5 in 2 games.

**Found on the way**
- The border-flash wait loop needed its own glue entry to keep the original's rhythm.
- In the original, every card reply also fires an NMI on the C64, whose handler is just `RTI`. The port UI gets no
  NMIs, which is fine. The check charges those NMIs anyway, so the timing stays comparable.

**Still to do (step 3)**: one CPU. A Chameleon model in the simulation (MMU slots, EasyFlash, turbo register), the
single-CPU glue (context switch, synchronous NMI delivery to the engine, yields in the waits, IRQ bridge,
CIA 2 timer scheduler), the EasyFlash start-up code, and the `.crt` builder.

## Step 3 results (26 Nov 2026)

**`build/TFCC_CHAMELEON.crt`** (a copy is in `crt/TFCC_Chameleon_port_TEST.crt`): an EasyFlash cartridge (type 32,
8 banks, 131 KB) that runs The Final ChessCard on one CPU. In the single-CPU Chameleon simulation
(`tools/chamsim.py`) it boots to the board and plays games. The engine searches as deep as the real card did:
depth 4–5 at "5 secs per move".

**What's in it**
- Bank 0: boot stub and loader (`src/ef_boot.asm`, `src/ef_loader.asm`). The loader:
  - checks for the Chameleon (red border and stop if missing) and maps the MMU registers;
  - copies the glue to `$7000`, and the engine image plus two zero-page swap blocks to Chameleon memory at
    `$0F0000–$0FBFFF`, or at `$1F00000` in the REU area if the cartridge's own ROM slot sits in the low megabyte;
  - runs the engine's reset code until it waits;
  - switches turbo on (`$D0F3` = `$80`: maximum, Auto Speed on) and boots the UI through the KERNAL.
  **Hold `1` while switching on for card ROM 1.5**; otherwise you get 3.6.
- Banks 1–2: the UI. Banks 3–4 and 5–6: the two engines. Bank 7: the glue page and the two swap blocks.
- Glue (`src/glue_v1.asm`, about 1.2 KB at `$7000`):
  - context switch: 10 MMU slots plus a full zero-page swap;
  - bytes for the card run the engine's own NMI handler at once;
  - waits yield;
  - CIA 2 timer slices: 2 ms after a byte or while the UI waits, 16 ms once per frame from the UI's main loop;
  - IRQ bridge: UI interrupts during engine time.
- Zero page: outside its own context, each side's zero page is kept in the glue page (`ZPE`, `ZPU`). Every switch
  (main switch, bridge in and out, nested calls) swaps all 254 bytes with unrolled code. That code lives in two
  4 KB blocks, mapped into `$6000` (MMU slot 6) only while it runs.

**Bugs found and fixed in the simulation**, each caught by a check or a trace:
1. **Engine starved at boot.** The UI's "ready?" loop got instant replies but never gave the engine time. Fixed
   by the time slices.
2. **Wrong frame clock.** The UI doesn't run the KERNAL jiffy clock; the main-loop slice now uses the raster.
3. **Slice timer stopped too early.** A nested delivery stopped the outer slice timer, and the UI froze.
4. **Incomplete bridge list.** The bridge first swapped a measured list of zero-page bytes. The traps found three
   misses (`$4F`, `$06`, `$5E`); the last came through an indexed array (`$4F,Y`) reached via the UI's
   self-modified dispatch jump. A complete list can't be proven, so the bridge now swaps the whole zero page.
5. **Status-block reads inside a UI interrupt.** The engine has to run between bytes; it may now do so from the
   bridge when it's inside its own NMI handler.
6. **Overlapping stacks.** The UI side reached into the engine's half of page 1. The split is now engine
   `$012C–$017F`, UI and bridge `$0180–$01FF`; the UI keeps code at `$0100–$012B`.
7. **UI interrupt mask not respected.** While the UI was in a transfer with interrupts masked, the engine ran
   unmasked and UI interrupts slipped in. The engine now runs masked whenever the UI that handed it time was
   masked, or when it's inside its own NMI handler.
8. **The timer NMI handler destroyed X** when it deferred, which corrupted the engine's search. That led to bad
   status replies, then misread commands, and in the end a write to the 6510 processor port.

**Measured in the simulation** (turbo modelled as 10× for instructions without I/O; two games of 8 and 5 moves):

| | |
|---|---|
| Engine view while thinking | 79–93% of the time, of which the bridge takes 22–28% |
| UI interrupt latency | about 400 cycles on average; a few per move wait 26,000–33,000 cycles (1–2 frames: possible sprite flicker) |
| Traps (`$00/$01`, stacks, page-1 code, EasyFlash RAM, engine memory, zero page) | none |
| Engine choice | `1` held at power-on → 1.5 in memory, otherwise 3.6 (checked byte for byte) |

**Before trying it on your Chameleon**
- Use core Beta-9r and **leave the REU off**: the loader may put the engine's memory in the REU area.
- Load `TFCC_Chameleon_port_TEST.crt` as a cartridge from the Chameleon menu, then reset.
- **Things the simulation can't prove**:
  - that the MMU registers stay mapped while config mode stays on (the loader leaves it on on purpose);
  - that `$0F0000–$0FBFFF` is really free on your core;
  - real turbo speed and sprite timing;
  - EasyFlash banking on the real core.
- **Signs to report back**:
  - a red border means no Chameleon was detected;
  - a board but no reply from the computer means the engine isn't getting time;
  - a crash right after a move probably means a memory clash;
  - a sluggish pointer or flickering pieces while it thinks means scheduling or latency.

**Not done yet**
- Loading and saving games, opening books and piece sets from disk, setup mode and printing have not been
  exercised in the single-CPU build.
- Saved settings (the card's battery RAM) aren't kept between power-ons yet; step 4 would write them to the
  EasyFlash.
- The occasional long interrupt wait isn't explained yet (explained and fixed in step 4a below).
- One latent risk: the engine's `STA $0100,Y` at `$87D9` (never executed so far) writes into page 1, where the UI
  keeps code.

## Step 4a results: graphical glitches (26 Nov 2026)

**`build/TFCC_CHAMELEON.crt`**, copied to `crt/TFCC_Chameleon_port_TEST2.crt`
(SHA-1 `e3594a986ccffb79808684167c82c68832172efc`). The step 3 build stays available, unchanged: as
`crt/TFCC_Chameleon_port_TEST.crt` and `build/TFCC_CHAMELEON_step3.crt`, with source `src/glue_v1_step3.asm` and
`src/engine_helpers_v1_step3.asm`.

**What caused the dashes.** The UI's raster interrupt (`$1900`) repositions the sprites for 8 board ranks per frame.
Each interrupt fires about 5 lines before its rank starts. It writes the Y positions first, then about 3 lines' worth of
X, pointer and colour writes. Any delay shows up as wrong colours or shapes at the top of a rank's pieces.
The simulation found three sources of delay:
1. **Report blocks read inside the interrupt.** While the engine thinks, the UI's interrupt reads its 22-byte search
   report about 4 times a second. On the card that's one command (types 4–9, `$FEF3`): the card sends one byte per index the
   UI sends. In the port every byte needed two full context switches, so one read held interrupts off for 31,000–38,000
   cycles (1.6–1.9 frames).
2. **Every interrupt during engine time paid a full zero-page swap** (254 bytes in and out) before the handler
   started: a median 6.7 lines late. The swaps also took 22% of all time.
3. **Masked engine slices.** After a command sent from inside the interrupt, the glue gave the engine a 2 ms
   slice with interrupts masked.

**Fixes** (`src/glue_v1.asm`, `src/engine_helpers_v1.asm`, `tools/build_crt.py`; the step 2 files are unchanged):
- **Report blocks served by the glue.** In the single-CPU engine, `$FEF3` jumps to a new helper `g_tbl`
  (`$7E90`). It copies `$5F00–$5FFF` to `TBUF` (`$7B00`), sends the type byte and yields once (state `ST_TBL`).
  The glue answers each index byte from `TBUF` with the same toggle bit, until the UI sends 0. The engine then
  finishes the command as before. One read now costs 2 engine runs instead of 23.
- **Fast bridge.** When the UI's IRQ vector is `$1900`, the bridge swaps only `$40`, the one zero-page byte the
  multiplexer uses, and jumps to the handler directly (VIEW = 2). The handler's two calls into UI code
  (`JSR $9546` for index 7, `JSR $94E8` for index 0) are patched, in the single-CPU UI image only, to call
  `U_HC1`/`U_HC2` (`$7030`/`$7033`). Those switch to the full bridge first.
- **No masked slices from the interrupt.** After a command sent from `U_HC1`/`U_HC2`, the glue doesn't run the
  engine's main code. Instead, if the UI's main code gave the engine no time during the last frame (it waits in a
  loop of its own, as at start-up), `U_HC1` runs the engine once a frame with interrupts on (4,000 cycles). UI
  interrupts during that run use the bridge.
- **Slice end not lost:** if the KERNAL's NMI path swallows the timer flag while a UI handler runs, the glue now
  sees that the one-shot timer has stopped (`TARMED`).

**Bugs the simulation caught on the way**
- At first, start-up never finished. Skipping masked slices starved the engine while the UI's main code waited in
  its own loop; the once-a-frame run in `U_HC1` fixed it.
- Then a crash and a hang. The UI's NMI vector points to an `RTI` at `$62B4`, in MMU slot 6, where the
  zero-page swap code is mapped while a swap runs. `U_HC1`'s swap ran with `$01 = $37`, so a slice-timer NMI went
  through the KERNAL into the middle of the swap code. All swaps now run with `$01 = $35`. A new trap flags any
  NMI taken while slot 6 holds swap code and the KERNAL is visible.

**Measured in the simulation** (turbo modelled as 10×; same moves, 5 s per move):

| | step 3 | step 4a |
|---|---|---|
| Multiplexer interrupts starting after their rank has begun (`tools/band_check.py`) | 58% | 0.04% (one per engine move) |
| Interrupt latency, median / 99% | 6.7 / 6.7 lines | 0.2 / 0.2 lines |
| Interrupt waits over 2,000 cycles per move | 7–10 (up to 33,000 cycles) | 0–1 (about 3,000 cycles) |
| Time spent in the bridge | 22% | 14–18% |
| Engine instructions per 5 s move | 10.8–12.7 M | 11.8–14.7 M |
| Traps (including the new fast-bridge zero-page and NMI checks) | none | none |

Also checked: boot traffic is identical to step 3. An 8-move game at 3 s per move and a 3-move game with card
ROM 1.5 ran with no traps. The boards and search display render correctly.

**Left over:** about once per engine move, the UI's interrupt sends two short commands with a parameter byte each,
and every byte still needs a full context switch, about 10,000 cycles in all. The next interrupt (the top rank) then
comes about 47 lines late, so one frame can show a glitch on the top rank. Removing it would need partial context
switches during card commands. That's risky: command 0 jumps from handler code straight into the engine's main code.
Worth doing only if the hardware still shows glitches.

**Things to look for on your Chameleon** (same settings as before)
- The dashes on squares while the computer thinks should be gone, or at most a rare flicker on the top rank when
  it moves.
- The pointer should feel at least as smooth; the computer may reply a little faster at the same level.
- If the build hangs at start-up or right after a move, report it; those paths changed.

**Hardware result (26 Nov 2026):** TEST2 plays fine, but the dashes are still there (photos and a 5 s video). They
are 1 raster line high, sit on the bottom row of a square, are static until the next move, and get bigger when the
mouse moves. Step 4a fixed a real problem, but not this one; see step 4b.

## Step 4b results: dashes from early sprite writes (26 Nov 2026)

**`build/TFCC_CHAMELEON.crt`**, copied to `crt/TFCC_Chameleon_port_TEST3.crt`
(SHA-1 `3b1eeb6d2d5c476ceeb7c97da6c10182f7fe0a1d`). The step 4a build stays available as
`crt/TFCC_Chameleon_port_TEST2.crt` and `build/TFCC_CHAMELEON_step4a.crt`. The only change from step 4a is 8 bytes in
the UI image: the multiplexer's raster line table.

**How the board is drawn.** The board and the piece outlines are a hires bitmap. The piece fill colours are sprites
behind the bitmap: sprites 4–7, X-expanded, each covering two squares, with a fresh shape per rank (pointers
`$30–$3F`). Sprites 0–3 carry the mouse pointer in several colour layers; while the pointer is free, the UI patches
the handler in RAM so that it sets up only sprites 2–7.

**What caused the dashes.** The interrupt that sets up rank k+1 fires on line R = Y(k) + 19 (table `$19DB`:
`4F 67 7F 97 AF C7 DF 21`). The rank above still draws its last sprite row on line R+2, fetched at the end of R+1
(sprites 0–2) and the start of R+2 (sprites 3–7). At 1 MHz the handler's pointer, X and colour writes come after
that. In turbo the whole handler runs within line R, so the last 1–2 rows of every rank were fetched with the next
rank's pointer and drawn at the next rank's X in its colour: a 1-line dash at the bottom of a square, wherever the
next rank's shape has pixels in its last rows. The dashes stay until the board changes because they depend only on
the piece layout. The pointer's sprites go through the same handler, which is why moving the mouse adds more.
Step 4a made the handler even faster, so it couldn't help.

**Fix** (`tools/build_crt.py`, `ui_v1`): the table now reads `52 6A 82 9A B2 CA E2 24`, 3 lines later. At R+3 the
rank above has finished, and the new rank's Y check (line R+5, cycle 55) is still more than 2 lines away. The handler
needs well under a line for its writes in turbo. The UI's init takes the first line from `$19E2`, so it follows. There
is no busy-waiting, so the engine loses no time.

**New simulation tools**
- `tools/sprview.py`: a line- and cycle-timed VIC-II sprite model. DMA starts when MxE is set and Y matches at cycle 55.
  Pointers are fetched at cycles 58+2k of the previous line (sprites 0–2) or 1+2(k−3) of the line (sprites 3–7).
  Colour and X are taken when the sprite is drawn. `render()` draws the bitmap plus sprites; `check()` compares every
  drawn sprite line with the band the handler set up (early, late or missing).
- `tools/spr_game.py`: plays moves (move input included, so the pointer phases count) and runs `check()` per move.
  `IOCOST=1` models I/O instructions costing 1 cycle in turbo instead of their full cycle count. The real Chameleon
  is probably between the two models.
- `tools/dbg_spr.py`: dumps the multiplexer tables and renders one frame at default timing, at `IOCOST=1` and at
  1 MHz.

**Measured** (same 3 moves, 5 s per move; about 412,000 sprite lines each):

| | TEST2 (step 4a) | TEST3 (step 4b) |
|---|---|---|
| Sprite lines with the next rank's values (default turbo model) | 21,954 (5.3%) | 0 |
| Same with I/O costing 1 cycle | 34,078 (8.3%) | 0 |
| Sprite lines with the previous rank's values (late) / ranks missing | 0 / 0 | 0 / 0 |
| Card traffic, IRQ latency, engine instructions (`run_cham.py`) | — | identical to step 4a |
| Traps | none | none |

The rendered boards match the photos: before the fix there were dashes at the bottom left of a7, a4 and a3 and under
f4; after it the same position is clean (`work/spr_fastio.png` vs `work/s4b_io1_move3.png`).

Note: `check()` builds a rank's expected lines from the handler run that set it up. A run so late that its whole
rank is skipped is not counted as missing. Late interrupts are what step 4a measured, and they're unchanged.

**Things to look for on your Chameleon** (same settings: turbo on, REU off)
- No dashes at the bottom of squares, with or without moving the mouse, during and after the computer's moves.
- The tops of pieces should be complete. A missing top row, or a top row in the wrong colour, would mean the later
  interrupt is now too late on the real hardware; please photograph it if you see it.

**Hardware result (26 Nov 2026):** TEST3 works on your Chameleon (same settings: turbo on, REU off). No more dashes;
you reported it as "perfect". So the later interrupt isn't too late on the real hardware either, and the fallback
(interrupt at R+2 plus a short wait) isn't needed.

**Still open in step 4** (none of them affect play):
- Saved settings: done as step 4c (TEST4c), see below.
- Disk access from the DISK menu (loading games, opening books) hasn't been tested on the hardware yet.
- The once-per-move late interrupt left over from step 4a (one band about 47 lines late during a context switch).
  It caused no visible glitch in TEST3, so it would only matter if something shows up later.

## Step 4c results: settings saved in the cartridge (27 Nov 2026)

**What the original does.** An earlier note here assumed the card keeps settings in its battery RAM. It doesn't.
The C64 side saves them as a disk file: DISK > SAVE SETTINGS opens a file dialog and writes a 37-byte `.SET` file to
drive 8 ("TCCM2" plus 32 bytes of the UI's zero page: `$20-$33`, `$62`, `$61`, `$65`, `$06`, `$68-$6F`; routine
`$A0FA` in UI bank 1). LOAD SETTINGS reads one back (`$A09B`). At power-on the UI loads `BOOT.SET` from drive 8, but
only while a key is held. Without a disk drive, settings are lost at every power-off, on the original as well.

**What the port does now**
- DISK > SAVE SETTINGS stores the same 37-byte record in the cartridge flash, with no file dialog, and shows
  "CARTRIDGE / Settings Saved" (or "Could not Save Settings").
- DISK > LOAD SETTINGS loads the stored record, with no file dialog, and applies it as the original does (`$82C5`).
  With nothing stored it shows "No Settings Saved".
- At power-on the stored settings load by themselves, at the point where the UI checks the keyboard for
  `BOOT.SET`. Holding a key still loads `BOOT.SET` from drive 8 afterwards, so a disk file wins, as before.

**Where they are kept.** EasyFlash bank 8, ROML (`$8000`), is the first bank of a 64 KB flash sector (banks 8-15
ROML) that holds nothing else. It is in the .crt as an erased 8 KB chip, so the sector exists in the image the
Chameleon writes back. Bank 8 is a log of 128 slots of 64 bytes: `[0]` marker `$53` (written last), `[1..37]` the
record exactly as the file has it, `[38]` the 8-bit sum of `[1..37]`. A save writes the first empty slot and checks
it by reading it back. When all 128 slots are used it erases the sector once and starts again at slot 0. A load
takes the last valid slot.

**How the flash is written.** Through EAPI, the standard EasyFlash flash driver. The .crt carries EAPI
"Am/M29F040 V1.4" at 00:1:1800, taken from your EasyFlash collection (38 of your .crt files have the identical
768 bytes; `build/eapi_am29f040_v1.4.bin`). The Chameleon finds the "eapi" signature in the first bank when it
loads the .crt and replaces it with its own driver, which writes into the Chameleon's cartridge RAM. EAPI must be
copied to page-aligned RAM in `$0200-$7FFF` or `$C000-$CFFF` (768 bytes), and it keeps its jump table and
flash-command code in the EasyFlash RAM at `$DF80-$DFFF`, which the port doesn't use otherwise. Reading needs no
driver: bank 8 is switched in at `$8000` and read directly.

**Hardware result for TEST4 (27 Nov 2026): it does not boot.** TEST4 called the flash driver at every power-on
(G_LOAD ran EAPIInit), and ran it from `$C000` with MMU slot 12 pointing to a private page. The Chameleon's own
driver is unpublished. A driver that writes into the Chameleon's RAM probably uses config mode and the MMU itself
and leaves config mode when it is done. The port needs config mode and the MMU registers to stay on: the loader
turns them on once and the glue switches MMU slots all the time. The simulation now has a pessimistic model of such
a driver (`chamsim`: `cham_eapi` replaces the signature at load time; with `mmu_needs_cfg` the MMU registers answer
only in config mode). With it, TEST3 still boots and TEST4 breaks the way the hardware did: after the driver
returns, the MMU writes go to the VIC colour registers (`$D0A0-$D0AF` mirror `$D020-$D02F`), slot 12 stays on the
private page and the engine can't be switched in (`tools/boot_check.py`, `work/repro4.txt`). That fits the report,
but it is not proof: the real driver may do something else.

**The fix (TEST4b)**
- Power-on and LOAD SETTINGS no longer call any driver: they only read bank 8.
- Only SAVE SETTINGS calls the driver. It runs with the normal C64 memory layout, as in any EasyFlash program: the
  UI's `$C000-$C2FF` is parked in a free 4 KB page of Chameleon memory (BASE+`$C000`, after the two zero-page swap
  blocks) through MMU slot 4, and EAPI is copied to `$C000`.
- After the driver: config mode on (`$D0FE=$2A`), MMU registers on (`$D0FA` bit 1), turbo `$D0F3=$80` as the loader
  sets them, then the UI's `$C000` bytes come back and all the slots the port moves are restored.
- While the driver runs, the border shows the stage: yellow = EAPIInit, light green = writing. It is restored at the
  end, so a hang inside the driver leaves a telling colour.
- `crt/TFCC_Chameleon_port_TEST4n.crt` is a diagnostic image: TEST4b without EAPI (built with `NO_EAPI=1`), so
  the Chameleon has nothing to replace. It boots and loads settings, and SAVE SETTINGS says "Could not Save
  Settings". Only needed if TEST4b doesn't boot either.

**Code**
- `src/settings_v1.asm` (glue page `$7600-$79AE`; entries `$7600` G_SAVE and `$7603` G_LOAD, carry set = done).
  Interrupts stay masked from entry to exit: the UI's raster IRQ banks UI code in, and the engine only runs from
  glue calls, so neither can get in. On exit it restores the cartridge bank and mode, the border, `$01`, and the two
  zero-page bytes it uses as a pointer (`$FB/$FC`); after a save also the Chameleon set-up and MMU slots (above).
- `src/ui_settings.asm` (UI bank 0 `$9B51-$9BEF`, a free area): the power-on and SAVE SETTINGS stubs and the three
  message boxes (the UI's own message box format, `$9C00`).
- `tools/build_crt.py`: EAPI at 00:1:1800, bank 8 ROML, settings code in the glue page, and four UI patches in bank
  0: `$871D` (power-on), `$8266` (SAVE SETTINGS), `$82A7` and `$82B5` (LOAD SETTINGS and its message). Each patch
  checks the original bytes first.

**Simulation**
- `tools/chamsim.py` models the two Am29F040 flash chips: in Ultimax mode, writes reach the chip's command interface
  (unlock `$AA/$555`, `$55/$2AA`; `$A0` program, `$80`+unlock+`$30` sector erase, `$90` autoselect, `$F0` reset), and
  program and erase finish at once. `crt_from_flash()` refills a .crt's CHIP packets from the flash, which is what
  writing the cartridge back to the file does. So the default test runs the real EAPI V1.4 code, as on an
  EasyFlash 3.
- It also has the pessimistic Chameleon-driver model described above (env `CHAM=cfg` or `CHAM=cfg,mmu` for
  `menu_explore`, `set_test`, `boot_check`).
- `tools/menu_explore.py` drives the UI's menus: hold fire in the strip above the board, drag down to an item, let go.
- `tools/set_test.py` runs five stages: (1) empty flash, LOAD SETTINGS gives "No Settings Saved" and writes nothing;
  (2) OPTIONS > PRESET LEVELS > 30 SECS / MOVE, then SAVE SETTINGS gives "Settings Saved", 39 programmed bytes, no
  erase, and the slot matches the UI's settings byte for byte; (3) .crt written back, new power-on, and the panel
  shows 30 SECS PER MOVE straight away; (4) 60 SECS, then LOAD SETTINGS, and back to 30; (5) all 128 slots used, so
  a save erases the sector once and writes slot 0, the next save writes slot 1, and a load takes the last one. After
  every operation it checks: no traps; cartridge bank and mode, slots 4 and 12 back; config mode, MMU registers
  and turbo on; no invalid flash commands. The preset level is kept in `$69` (seconds), `$6B` and `$6C`.

**TEST4b results:** all 44 checks pass with each driver model: real EAPI V1.4 (`work/set_test_b_eapi.txt`),
Chameleon model leaving config mode (`work/set_test_b_cfg.txt`), and the same plus unmapping the MMU registers
(`work/set_test_b_mmu.txt`). TEST4n boots, and SAVE SETTINGS shows "Could not Save Settings" without writing
anything. Play is unchanged (same 3 moves at 5 s, `work/meas_step4c_b.txt`): the same card traffic (411/495/408
bytes), IRQ latency (median 0.2 lines) and traps (none) as TEST3. The engine instruction counts differ by 9-21 out
of 11-15 million per move, because start-up takes a little longer.

**Builds**
- `build/TFCC_CHAMELEON.crt` = `crt/TFCC_Chameleon_port_TEST4b.crt` (139,600 bytes, banks 0-8; SHA-1
  `5ca1c4825aa7e24915b6a61387754ef0455b95ea`).
- `build/TFCC_CHAMELEON_4n.crt` = `crt/TFCC_Chameleon_port_TEST4n.crt` (no EAPI; SHA-1
  `6c19bf8e6cc2f58782f716d34920c0f970f29ecb`).
- `build/TFCC_CHAMELEON_step4c_v1.crt` = `crt/TFCC_Chameleon_port_TEST4.crt` (does not boot on the hardware).
- TEST3 stays as `build/TFCC_CHAMELEON_step4b.crt` and `crt/TFCC_Chameleon_port_TEST3.crt`.

**Things to try on your Chameleon** (same settings: turbo on, REU off; load the .crt from the SD card)
1. Start TEST4b. It should start like TEST3. If it doesn't, try TEST4n and note what you see with each (black
   screen, colours, how far it gets).
2. Keep a copy of the .crt: once the Chameleon writes the cartridge back, the file changes.
3. Change something you'll recognise, e.g. OPTIONS > PRESET LEVELS > 30 SECS / MOVE, then DISK > SAVE SETTINGS.
   "CARTRIDGE / Settings Saved" should appear. While the driver runs the border is yellow, then light green. If it
   hangs, note the border colour; "Could not Save Settings" means the driver reported an error.
4. Have the Chameleon write the .crt back: enter the menu with the option to update EasyFlash .crt files
   automatically turned on (Beta-9r), or save the cartridge from the file browser's F4 menu.
5. Switch off, switch on, start the .crt again. The panel should show 30 SECS PER MOVE straight away.
6. DISK > LOAD SETTINGS after changing the level should bring the saved level back.

**Hardware result for TEST4b (27 Nov 2026):** TEST4b and TEST4n both boot. On TEST4b, SAVE SETTINGS shows "Settings
Saved"; on TEST4n it shows "Could not Save Settings", as intended. The Chameleon's "Cartridge image(s) have changed
- ignore / update" prompt appeared on entering its menu, and "update" went through without errors. After a power
restart the saved level came back by itself. Play is fast, with clean graphics and no glitches. So the cause was the
flash driver being called at power-on, and running it only from SAVE SETTINGS works.
Mounting the same TEST4b .crt again brought back the defaults. You copied the files from the SD card (auto-updated
`TFCC_Chameleon_port_TEST4b.crt`, F4-saved `test4b-sd.crt`), and `tools/crt_settings.py` shows why. The Chameleon
writes a changed EasyFlash image back **in place, from the first CHIP packet on, and leaves out chips that are all
$FF**. TEST4b's bank 0 ROML was empty, so every packet moved one place forward
(`0H 1L 1H ... 7H 8L` over `0L 0H ... 7L 7H`), and the old last packet (bank 8 ROML, empty) stayed at the end of
the file. The first bank 8 packet held all three saves; on loading, the later, empty one wins. The F4-saved file is
written from scratch (16 packets, no 0L), so it's correct and holds the settings. The Chameleon also writes its own
flash driver into 00:1:1800 ("CHAMELEON 0.0.3"), and leaves the header name empty.

**Fix (TEST4c):** no chip in the image may be all $FF, so the Chameleon's rewrite keeps the layout.
- Bank 0 ROML carries a short text.
- Bank 8 ROML has a marker in slot 127. The settings code treats it as used but invalid, so the log holds 127
  records before the first erase, and the erase removes the marker.
- `build_crt.py` asserts that no chip is empty.

The code is identical to TEST4b; only those two data areas differ (126 bytes).

`chamsim.crt_from_flash_cham()` models the Chameleon's write-back. Given TEST4b plus your three saved records, it
reproduces your auto-updated file byte for byte (same packet layout, same size, the same two bank 8 packets at the
end). `set_test.py` with `WRITEBACK=cham`:
- TEST4b fails stage 3 as on the hardware: settings lost after the write-back (`work/set_test_4b_wb.txt`).
- TEST4c passes all 44 checks with the real EAPI V1.4 (`work/set_test_4c_wb_eapi.txt`) and with the pessimistic
  Chameleon driver model (`CHAM=cfg,mmu`, `work/set_test_4c_wb_mmu.txt`).
- Two write-back cycles in a row keep both records.

Build: `build/TFCC_CHAMELEON.crt` = `crt/TFCC_Chameleon_port_TEST4c_final.crt` (renamed by you; also in `release/`) (SHA-1
`d68028b17596765fd57b715a882b66a9dc8523d4`). TEST4b stays as `build/TFCC_CHAMELEON_step4c_b.crt`.

REU: your saved Chameleon config shows the 16 MB REU was on during the TEST4b test, and saving worked. The port
doesn't use the REU. Its registers use only `$DF00-$DF0A`, and the flash driver's area is `$DF80-$DFFF`. The
port's memory may lie in the REU's last megabyte (when the cartridge image is in the low megabyte, BASE =
`$1F00000`), but only a REU transfer or BOOT.REU loading could touch it, and nothing runs those while the game
runs.
Slots (Chameleon manual 5.3.1): slots 1 and 2 hold at most 64 KB and are kept in the Chameleon's flash; slots 3 and
4 hold up to 1 MB and are filled at power-on from the SD card (`CHAM64/SLOT3.ROM`, `SLOT4.ROM`, Chameleon ROM
format) or by mounting a .crt. EasyFlash carts are only allowed in slots 3 and 4. The port is an EasyFlash cart of
136 KB, so it can't go into slot 1 or 2 as it is.

**Hardware result for TEST4c (27 Nov 2026): saving works, including re-mounting.** You saved settings, answered
"update", and mounted the same TEST4c file again: the settings were back. The written-back file
(the file from the SD card, checked with `tools/crt_settings.py`) keeps the original layout:
17 CHIP packets `0L 0H ... 7L 7H 8L`, with no leftover packet. Bank 8 ROML has one valid record in slot 0 and the
marker in slot 127. Bank 0 ROMH differs only by the Chameleon's own flash driver ("CHAMELEON 0.0.3"). Step 4c
(saved settings) is done.

## Step 4d: disk access, reset, crash screen (TEST5, 30 Nov 2026)

**Hardware report on v1.0 (TEST4c_final):**
- DISK > LOAD / SAVE A GAME stop with a striped border after "read dir", "Load" or "Save". The name couldn't be
  typed in the save dialog.
- The red button (reset) gave the same striped border on the start position.
- Returning from the Chameleon menu (F11) works. Switching to slot 3 and back to 4 restarts chess.
- The white button does nothing.

**What the striped border is.** The UI points its BRK vector (`$0316`, set at UI bank 1 `$92C2`) at
`$19D1: LDA #7 / STA $01 / INC $D020 / JMP $19D1`. So the stripes mean the CPU executed a `$00` byte: code ran into
memory it shouldn't, not a wait for the card.

**Reset: found and fixed.** The MMU keeps its slots through a reset. A reset during the engine's turn (most of the
time while it thinks) left slots 4, 5, 6 and 8-15 on engine memory. The .crt loader read those as the UI's normal
map (MMU_U), so the UI then ran on engine memory and hit a BRK. `tools/reset_test.py <crt> think` reproduced it
(MMU_U slot 4 = `$0F0000`). The loader (`src/ef_loader.asm`) now sets those slots back to the standard map (`$k000`)
before reading them. Reset while idle and while thinking now both pass, and the next move plays normally.

**Disk: not reproduced in the simulation.**
- `tools/vdrive.py` is a virtual 1541 at the KERNAL level. It traps the eight serial calls the UI uses (LISTEN,
  SECOND, CIOUT, UNLSN, TALK, TKSA, ACPTR, UNTLK; nothing else) and serves a .d64: directory "$", files, the error
  channel, and writes kept in memory. Its traps only act while the KERNAL is visible, because in the engine's turn
  `$E000-$FFFF` is engine code.
- With it, "read dir" lists disk 1 (CLASSIC-001...), and SAVE A GAME writes the game file (22 bytes, "TCCM0"
  header) once you click into the name field, type, press RETURN and press Save (`tools/save_type.py`). An empty
  disk and "74, DRIVE NOT READY" are also handled (`tools/dir_cases.py`).
- The UI writes no shared memory during this (`tools/ram_watch.py`: nothing in `$7000-$7FFF` but the glue's own
  swap code). No interrupt source is live during a transfer: CIA 1 timer A is stopped at UI start, and the raster
  interrupt is masked by `$A279`.
- Typing works in the simulation once the name field is clicked. The robot's key table had rows and columns
  swapped; fixed in `tools/menu_explore.py`.

So the crash depends on something only the real machine has: real serial-bus timing with the turbo on, or the
drive's actual answers.

**TEST5** (`crt/TFCC_Chameleon_port_TEST5.crt`, SHA-1 `846fac0fba14c6f317bdeb960c5e782e3e6bbbf4`) adds two things
on top of the reset fix:
- **Disk transfers at 1 MHz.** The UI's "transfer starts" (`$A279`) and "transfer ends" (`$A28A`) now call D_ON /
  D_OFF (`src/diag_v1.asm`, glue `$79B0`), which switch the turbo off and back to `$80`. That's how the FC III+
  project got FC3's loader working with the turbo on.
- **A crash screen instead of the stripes.** The BRK vector points at a stub (glue `$79B6`) that saves `$01` and S,
  switches to cartridge bank 0 and runs the report code in bank 0 ROML (`$8100`, that chip was unused). It shows on
  a text screen: BRK address, S, `$01`, turbo, 12 stack bytes, the glue's view / engine state / NMI depth / UI
  bank / engine S, and MMU slots 4, 6, 8, 12 (`tools/crash_test.py`).

Simulation, TEST5: reset (thinking) passes, save works, `set_test.py` 44/44, and `run_cham.py` shows the same engine
work as v1.0 (14.31M vs 14.34M instructions for move 2; 2 fewer context switches, so a few fewer status-poll bytes).

**On hardware, 1 Dec 2026 (TEST5):** the disk directory, SAVE GAME (name typed after clicking the field) and LOAD A
GAME all work. A loaded game "always showing the start position" is the original UI's design, not a port bug: the
Load dialog's handler (UI bank 0 `$8397`) loads the file (bank 1 `$A004`: "TCCM0", board or `$FF`, count, current,
3 bytes per move into `$5D00`, clocks, comment), keeps the saved current move in `$0200/$0201`, sets the board, and
replays moves up to it only when the dialog returns 3 = **Replay** (`$841B`). **Load** returns 1 and leaves the game
at the start with all moves in memory; the arrow under the move number steps forward. `tools/load_game.py` (env
`ADD=file=NAME.GAM`, `BTN=141,206` for Replay, `AFTER=` extra robot actions) shows both with the user's saves.

**Info line** (INFO MODE, on by default). During a search the top line shows the computer's expected main line, its
own move first, then the search depth in half-moves (rising: 2, 3, 4...), then its evaluation in pawns (e.g.
`-00.2`). It moves up and down and can be negative, so it is not a clock; most likely seen from the computer's side.

## Step 4e: Load to the saved move, expansions, books, resume (TEST6/TEST7, 1 Dec 2026)

Hardware report on v1.1: (1) saving or loading during the computer's turn leaves the game "halted" (clocks stop, no
move); (2) wanted: Load goes to the latest move; (3) LOAD OPENING BOOK "does nothing"; (4) LOAD EXPANSION freezes,
and NO KINGS gave the crash screen (BRK at `$494B`, stack with `$704F`/`$701E` return addresses).

Findings, each run on the original two-CPU card (`cosim`) and on the port with the same robot script:
- **Halt after save/load = original behaviour.** Every DISK handler starts with `$8350`, which stops a running search
  (`$8541`: card cmd `$11`, wait for reply 7, cmd `$0E`; clears `$65` bit 6) and stops the clock; the common exit
  `$8446` does not start it again. `tools/think_save.py orig|<crt> <d64>` gives identical results on both. **Resume
  = OPTIONS > MOVE** (handler `$8633`: when `$65` bits 7+6 are not both set, it sets bit 7, starts the search
  (`$8616`) and the clock): `tools/resume_test.py <crt> <d64> menu` shows the computer's clock start and its move
  after loading a game saved during its turn. The M key did not trigger it in the simulation (menu path only tested).
- **Books work.** LOAD OPENING BOOK (`$827E` -> bank 1 `$9FA5`) loads the .OBK ("UGWS" header, 14-32 KB) to C64 RAM
  `$8002-`, with "BK" at `$8000`; the lookup code is copied from bank 1 `$9817` to `$1700` and runs with `$01=$34`.
  `tools/book_test.py`: on both systems the lookup runs after e2-e4 and the computer answers e7-e5 at once, info line
  "1 book". Nothing else is shown, as on the original.
- **Expansions cannot work in this design.** .EXP files (printer drivers 3.6-6.4 KB, NO KINGS 100 bytes) load to C64
  RAM `$7000` (bank 1 `$9F89`), carry "EXP" at `$7009`, and are called at `$7000/$7003/$7006` (`$9C5A`/`$9C75`, after
  the `$9C89` signature check). That is the glue page (MMU slot 7, shared by both contexts), so loading one
  overwrites the glue. Supporting them would mean moving the whole glue (about 3.5 KB) out of `$7000-$7FFF`.

TEST6 (`crt/TFCC_Chameleon_port_TEST6.crt`, SHA-1 `3a05ddc3d9225201bffd84ef9a32123d1b9c7b78`, `build_crt.py`
`ui_v11()`), 81 bytes changed from TEST5, all in UI bank 0:
- `$841B` `CMP #$03` -> `CMP #$01`: **Load** replays to the saved move, **Replay** opens the game at its start
  (the user asked for Load to go to the latest move).
- `$820B` (LOAD EXPANSION, after `JSR $8350`): message box "Expansions / Not available in the / Chameleon edition"
  (definition at `$BB3C`, free and unreferenced), then the common exit `$8446`.
Simulation: `load_game.py` with the user's save (Load button) ends at move 5; `exp_test.py` shows the message, the
glue at `$7000` intact, and a normal reply to e2-e4 afterwards.

TEST7 (`crt/TFCC_Chameleon_port_TEST7.crt`, SHA-1 `5575d0ec9e25a0790765c133f7e0b5bb40fa6ba9`): TEST6 plus
**auto-resume** (the user chose it over OPTIONS > MOVE). 20 bytes changed from TEST6:
- `$844B` (common DISK exit `LDA #$0F / JSR $0100 / JMP $8E57`) -> `JMP $BB80`;
- `$BB80` (after the expansion message, free): if current move `$36/$37` = number of moves `$38/$39`, `JSR $863A`;
  then `JMP $8E57` as before. `$863A` is what the UI runs after every move (`$8891`): bit 6 set -> nothing (always
  clear here: `$8541` clears it on every path); play mode `$65 & $0F` 0 -> player's turn (`$865A`: bit 7 clear,
  bit 6 set, the state after every computer move); 1/2 -> computer's turn when `$64` bit 7 is set/clear
  (`$8663`: set bit 7, `$8616` search or book move, `$8E5B` clock); 3 -> computer; other modes -> nothing. `$8E57`
  then starts the clock on the player's turn only, as before.
- The end-of-game condition keeps Replay (opens at move 0 with the moves in memory) from letting the computer play
  over the loaded game; stepping through with the arrows and then OPTIONS > MOVE still works as before.
Simulation (TEST7): save during the computer's turn -> it plays its move within 3 s, then the player's clock runs
(`think_save.py`); TEST6 under the same script stays halted. Load of a game saved on its turn (`resume_test.py <crt>
<d64> none`) -> e7-e5 at once, `$65=41`. Save on the player's turn, then d2-d4 (`THINK=500 THEN=d2-d4
think_save.py`) -> clock keeps running, computer answers. Load on the player's turn (`load_game.py`, ADD) -> move
2 of 2, no computer move. Replay -> move 0, no computer move. LOAD OPENING BOOK -> e2-e4 answered from the book at
once; LOAD EXPANSION message -> glue intact, e2-e4 answered.

**On hardware, 1 Dec 2026: TEST7 works** -> release v1.2 (`release/TFCC_Chameleon_port_v1.2.crt`, README v1.2).
