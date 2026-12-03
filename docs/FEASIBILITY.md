# The Final ChessCard without the card: feasibility

> Working notes, written while the port was made and tested. "You" is the tester with the real Chameleon.
> Paths such as `crt/`, `release/` and `build/TFCC_CHAMELEON_v1.x.crt` refer to the original working folders;
> in this repository, `python make.py` builds `build/TFCC_CHAMELEON.crt` (see the README).

> **Status (26 Nov 2026):** the first target is the Turbo Chameleon 64 V2; the build plan is in
> `CHAMELEON_PLAN.md`. Phase 1 (engine RAM relocation) is done; results at the end of this file.

Goal: run The Final ChessCard on a C64 with no ChessCard hardware, as one cartridge image, on the Turbo
Chameleon 64 V2 and the Ultimate 64 / C64 Ultimate, using their turbo, REU and (where it exists) SuperCPU features.

## Verdict

**Feasible.** The surprise is where the difficulty lies:

- **The CPU is not the problem.** The chess engine on the card is almost pure NMOS 6502 code. In the 18.9 KB of
  card ROM code reachable from what ran, only 4 instructions are 65C02-only (PHX, PHY, PLX, PLY). All four sit in the
  card's communication block, which a port replaces anyway. There is no decimal mode and no stack peeking (TSX).
  So the engine runs on a 6510 unchanged, at its own addresses.
- **The time control is not the problem.** The card has no clock. The C64 sends it a tick byte (`$FD`), and the card
  counts those ticks. So the engine's thinking time doesn't depend on CPU speed, and a faster CPU means a deeper
  search in the same time.
- **The hard part is sharing one 64 KB machine and one CPU.** The UI and the engine each assume they own the
  machine. The UI uses nearly all 64 KB, runs 8 raster IRQs per frame, and its screen colour matrix (`$0400–$07FF`)
  sits where the engine keeps search data. That is solvable, and the solution differs per platform (below).

Rough effort: 5–8 working sessions like today's, plus your testing on the Chameleon and the Ultimate.

## How this was measured

A two-CPU simulation (`tools/cosim.py`): a 6510 C64 (your C64 ROM 1.3e, Denise's KERNAL, stub VIC/CIA/SID) and the
card's 65SC02 (card ROM 3.6, 8 KB RAM), linked by the two latches exactly as Denise and MAME emulate them. It boots
to the same screen as Denise. A joystick "robot" played 1.e4 e5 2.d4 exd4 3.Nf3 c5 4.Bd3 Nc6 5.Nc3, and the card
searched to depth 4 at "5 secs per move" (`screens/sim_game_brom36_move5.png`). With card ROM 1.5 the same moves came
from its built-in opening book (`screens/sim_game_brom15_book.png`).

### Card side (engine), card ROM 3.6

| Item | Measured |
|---|---|
| Code reachable | 8,652 instructions, 18.9 KB of 32 KB. No reachable code in `$DC00–$FBFF` or `$A400–$A7FF` (data). |
| 65C02-only instructions | 5: PHX/PHY/PLY/PLX in the NMI handler (`$FDD7`, `$FE27`) and a PLX at `$FED7` (the first count found 4). Card ROM 1.5: the same 5. |
| Decimal mode, TSX | none |
| Indirect jumps | 1 (`JMP ($1F84)`, in the communication block) |
| Latch accesses (`$7FF8`) | 13, all in `$FDC4–$FF4E` (communication block) |
| Engine main loop | `$8008`: waits for a command in `$05`, then dispatches |
| Time base | `$FD` from the C64 increments `$A1/$A2` in the NMI handler |
| RAM touched in 5 moves | 2,279 bytes in 21 of 32 pages (`$00–$0F`, `$12`, `$13`, `$1D–$1F`); zero page 210 bytes |
| Stack depth | at most 26 bytes (S never below `$E6`) |
| RAM addressing | 99.8% direct operands (zp, abs, abs,X/Y). Only 10 pointer-based (`(zp),Y`) sites reach `$0200–$1FFF`: `$A8C9 $A8D3 $AAD4 $AAEF $BA4B $BA55 $BA5F $BBBC $BBC6 $BBD0` (pages `$02–$08`) |
| Absolute operands into card RAM | 1,180 (ROM 3.6), 1,304 (ROM 1.5): what a relocation tool has to patch |

Protocol: one byte at a time with a toggle bit (bit 7) as handshake. Commands index a jump table (`$1F90`, copied
from `$FFB0`). `$FF`/`$FE` read status. While thinking, the C64 polls a 22-byte status block about once a second
(depth, score, principal variation) and sends `$FD` ticks.

### C64 side (UI), C64 ROM 1.3e

| Item | Measured |
|---|---|
| Code | runs from two 16 KB banks at `$8000–$BFFF` (16K mode), copies code to RAM (`$1900` IRQ, `$5D00–$63FF`) |
| RAM written | `$0000–$1C72` (zero page, KERNAL, `$0400` colour matrix, sprite data, IRQ code), `$1F80–$1FA5`, bitmap `$2000–$3FFF`, `$4000–$4167`, `$5D00–$63FF`, `$6CC0–$6FFF`, 2 bytes at `$CF00`, `$FD30–$FD4F`, vectors `$FFE7–$FFFF` |
| Apparently unused so far | `$4168–$5CFF`, `$6400–$6CBF`, `$7000–$7FFF` (about 13 KB, still to be confirmed against all UI features) |
| RAM under the cartridge | a routine (`$BC73`) copies `$2000–$5FFF` (16 KB) into the RAM at `$8000–$BFFF` with `$01=$34`; not yet seen running |
| Interrupts | NMI unused (vector points to `RTI`). 8 raster IRQs per frame (sprite multiplexer at `$1900`), about 16% of C64 time |
| Main loop | mostly polling; the real work is small (pointer, clocks, the status poll once a second) |
| Patch sites | 23 latch accesses (`$DF00`) around `$BCB3–$BEAB`; 15 bank-register writes (`$DEFC`) |

## Platforms

Engine speed relative to the real card (65SC02 at 5 MHz). These are estimates from the measurements above: the
engine's share of the CPU after the UI's IRQs, video DMA and context switches.

| Platform | What the engine runs on | Memory helpers | Engine speed vs card |
|---|---|---|---|
| Real C64 + EasyFlash 3 + REU | 6510 at 0.985 MHz | REU | about 1/7 |
| **Turbo Chameleon 64 V2** | 6510 core, turbo "10–14× for tight loops that only access memory" (Chameleon FAQ); set in `$D0F3` (bit 7 on, bits 3–0 = limit, 0 = maximum); I/O always at 1 MHz. Beta-9r adds 125–275% steps; the V2 has a level-1 cache for turbo | **MMU**: 16 slots of 4 KB, each placeable anywhere in 32 MB (slots can be made read-only); REU up to 16 MB, cycle-exact and usable with turbo on; Beta-9r can write EasyFlash `.crt` files back to the SD card | about 2–2.5× |
| **Ultimate 64 / C64 Ultimate** | 6510 core, turbo up to 48 MHz (U64) or 64 MHz (Elite II / C64U) via `$D031` (+`$D030`) in "U64 Turbo Registers" or "Turbo Enable Bit" mode; SuperCPU-style speed registers `$D07A/$D07B`; I/O and cartridge bus at 1 MHz | REU up to 16 MB; no MMU found | about 8× (48 MHz) to 11× (64 MHz) |
| SuperCPU (65816, 20 MHz) | runs the 65C02 instructions natively; banks, DBR and the movable direct page could isolate the engine | SuperRAM | about 4× |
| Denise, emulated card | the card itself; Denise's ChessCard jumpers overclock it up to 115 MHz | – | up to 23×, **no port needed** |

About the SuperCPU: neither of your machines has one. The Chameleon's author says "We don't have a 65816
compatible emulator yet", and the Ultimate only offers SuperCPU-*compatible speed registers*, not a 65816. A
SuperCPU build would only help real SuperCPU owners and emulators (VICE xscpu64, Denise). I'd treat it as optional
and last.

What speed buys: as a rule of thumb for engines of this kind, about 6–8× more speed is worth roughly one more ply at
the same time per move. So the C64 Ultimate version should play clearly stronger than the original card. The
Chameleon version should play a bit stronger, and a stock C64 one about a ply weaker.

## Design: a "software ChessCard"

1. **Cartridge**: EasyFlash `.crt` (type 32). Banks 0–1 = the patched C64 ROM. Further banks = both card ROMs (3.6
   and 1.5, selectable), the glue code and the start-up code. Runs on the Chameleon, the Ultimate, EasyFlash 3, VICE
   and Denise.
2. **Engine stays at `$8000–$FFFF`**, copied from flash to the RAM there at start. It runs with the cartridge off and
   `$01=$34` (all RAM; part of the engine sits under the I/O area). Its code needs no relocation.
3. **Glue replaces the card's communication block** (`$FDC3–$FFFF`, about 600 bytes). It emulates the handshake and
   the command table, and turns `$FD` ticks into increments of the engine's counter directly. Most protocol bytes then
   need no context switch at all. The UI's 23 latch accesses and 15 bank writes are patched to call the glue. The
   EasyFlash banks replace the card's bank bit and cartridge-off bit.
4. **Scheduler**: the UI's raster IRQs always run at once. The engine's IRQ vector points to a stub that turns I/O
   on, saves the few zero-page bytes the UI's handler uses, runs it and returns to the engine. The UI's main loop gets
   a short slice every frame (a few ms). When the engine idles in its `$8008` loop, the UI gets everything.
5. **Engine RAM relocation** (needed on every platform, because engine pages `$04–$07` are the UI's visible colour
   matrix). A tool shifts the 1,180 direct operands and the 10 pointer sites by whole pages. Zero page (210 bytes) is
   swapped at each context switch, and page 1 is split into two stacks. Where the 8 KB goes:
   - **Chameleon**: in the engine's context the MMU maps `$4000–$7FFF` (which the VIC doesn't use in bank 0) to
     private engine memory. That costs about a dozen register writes per switch. The MMU also holds the UI's 16 KB
     screen copy. (The Chameleon's MMU also changes what the VIC sees, so it can't simply swap `$0000–$0FFF` away.)
   - **Ultimate / others**: free C64 RAM (`$4168–$5CFF`, `$6400–$6CBF`, `$7000–$7FFF`, about 13 KB, to be confirmed).
     The UI's 16 KB screen copy goes to the REU instead of the RAM under the cartridge.
6. **Turbo**: switched on at start. Chameleon: `$D0F3`, keeping Auto Speed on so disk access still works. Ultimate:
   `$D031` or `$D07B`. At 1 MHz it still works, just slower.
7. **EasyFlash vs REU**: EasyFlash keeps 256 bytes of RAM at `$DF00`, where the REU's registers are. On the Ultimate,
   use its "REU-aware" EasyFlash type. On the Chameleon, use the MMU and leave the REU off.

## Work plan

| Phase | Work | Done when |
|---|---|---|
| 1 | Relocation tool for the engine (all 32 pages, plus the 10 pointer sites); complete UI memory map (load/save, opening books from disk, setup, menus, printing, piece sets) | the relocated engine produces identical latch traffic and moves in the simulation over many games |
| 2 | Glue, scheduler and UI patches; build the EasyFlash `.crt` | a game plays in the simulation, then in VICE and Denise (EasyFlash + REU) at 1 MHz |
| 3 | Platform layer: Chameleon MMU + turbo; Ultimate turbo + REU | you play it on the Chameleon and the C64 Ultimate |
| (4) | Optional SuperCPU build | runs in VICE xscpu64 / Denise SuperCPU |

## Risks and open questions

- **UI features not exercised yet**: loading and saving games and settings, opening books from disk, setup mode,
  printing, piece sets ("figuren", 7.7 KB). The disk books are larger than the 16 KB under the cartridge (open.obk
  ≈14 KB, halfopen.obk ≈31 KB), so the UI must page them; how is not traced yet. These features could take more
  RAM and change the memory plan for the Ultimate. The Chameleon's MMU plan has plenty of headroom.
- **Pointer sites**: the bases of the 10 pointer-based accesses must be found and shifted too. The simulation
  compares original against relocated, so mistakes show up.
- **IRQ timing**: the sprite multiplexer needs its IRQs within a few raster lines. The stub adds about 30–40 cycles at
  1 MHz, which is fine; a turbo makes it shorter.
- **Small clashes**: the UI writes 2 bytes at `$CF00`, `$FD30–$FD4F` and the vectors at `$FFE7–$FFFF`. All of these
  are inside the engine image and must be redirected.
- **Turbo and disk access**: the Chameleon slows down by itself on IEC access. On the Ultimate the glue switches turbo
  off around KERNAL disk calls.
- The card ROMs and the C64 ROM are TASC's software. A patched build is for your own use.

## Files

- `tools/m65.py`: 6502/65C02 disassembler and simulator.
- `tools/cosim.py`: the two-CPU C64 + ChessCard simulation, with a screen-to-PNG renderer.
- `tools/run_boot.py`, `run_play.py`, `run_game.py`: boot it / play moves with the joystick robot / play a game
  and save the profile. Example: `python run_game.py out 3.6 6 "e2-e4,d2-d4,g1-f3"`.
- `tools/analyze.py`, `access_modes.py`, `brom_boot.py`, `dis.py`: the measurements in this report.
- `tools/robot.py`: the joystick robot as a module (boot, drag-and-drop moves).
- `tools/taint.py`, `taint_run.py`: follow where each RAM pointer's page byte comes from while the engine plays.
- `tools/reloc.py`: the relocation tool. Example: `python reloc.py brom.bin 0x40 out.bin taint.pkl`.
- `tools/verify.py`: plays the same games with the original and the relocated engine and compares them.
- `tools/cham_check.py`: the Chameleon facts (VIC bank, IRQ footprint, stack depths).
- `build/`: the relocated card ROMs and their patch lists (every patched byte, old and new value, and why); the
  port engine images, patched UI, glue binaries and `TFCC_CHAMELEON.crt`.
- `src/`: patch sources (`engine_patch.asm`, `ui_patch.asm`, `ui_patch_b1.asm`, `ui_hooks.asm`), engine helpers
  (`engine_helpers_v0/v1.asm`), glue (`glue_ui_v0.asm` two-CPU, `glue_v1.asm` single-CPU), EasyFlash start-up
  (`ef_boot.asm`, `ef_loader.asm`).
- `tools/engine_patch.py`, `ui_patch.py`, `build_crt.py`: builders. `tools/verify_port.py`: two-CPU cycle-exact
  check. `tools/chamsim.py`, `run_cham.py`: single-CPU Chameleon simulation and test runner (example:
  `python run_cham.py ../build/TFCC_CHAMELEON.crt 5 "e2-e4,g1-f3"`; add `150 hold1` for card ROM 1.5).
  `tools/dbg_run*.py`, `irq_zp.py`, `zp_check.py`: the debugging and measurement tools used in step 3.
- `screens/`: simulated screens (the simulation draws the bitmap, not the sprites).

## Sources

- MAME ChessCard driver: https://github.com/mamedev/mame/blob/master/src/devices/bus/c64/fcc.cpp
- Denise ChessCard emulation (jumpers, overclock): https://github.com/piciji/denise/blob/master/emulation/libc64/expansionPort/finalChessCard/chessCard.cpp
- Chameleon programmer's manual (Beta 9r): turbo `$D0F3`, MMU, REU, EasyFlash: https://wiki.icomp.de/w/images/b/bd/Chameleon_progmanual.pdf
- Chameleon FAQ (turbo factor, no 65816): https://syntiac.com/chameleon_faq.html
- Ultimate turbo registers: https://1541u-documentation.readthedocs.io/en/latest/config/turbo_mode.html
- Ultimate cartridge emulation (EasyFlash, REU-aware EasyFlash): https://1541u-documentation.readthedocs.io/en/latest/howto/cartridges.html
- C64 Ultimate specifications: https://c64u.org/dokuwiki/technical_specifications

## Phase 1 results: engine RAM relocation (26 Nov 2026)

The engine's RAM `$0200–$1FFF` now answers at `$4200–$5FFF`, the area the Chameleon plan gives the engine. Zero
page and the stack page stay where they are; the context switch handles them.

**How**
- `tools/taint_run.py` plays games and follows where every RAM pointer's page byte comes from. All 10
  pointer-based access sites, in both card ROMs, take their page from two 7-entry ROM tables (`$A620–$A626`,
  `$A62E–$A634`). No pointer of unknown origin was seen, and no indexed access crossed into or out of the range.
- `tools/reloc.py` patches every instruction operand that points into `$0200–$1FFF`, plus those table bytes. Its
  code map comes from the code that ran, followed statically through branches and jumps, the vectors and the
  card's command table (`$FFB0–$FFE5`). None of the instructions in the map overlap.

| | Card ROM 3.6 | Card ROM 1.5 |
|---|---|---|
| Operand patches | 1,190 (907 in code that ran) | 1,314 (920 in code that ran) |
| Pointer-table bytes | 14 (13 seen in play, 1 completed: `$A634`) | 14 (the same) |
| Result | `build/TFCC_BROM_3.6_ram4200.bin` | `build/TFCC_BROM_1.5_ram4200.bin` |

**Verification** (`tools/verify.py`): the original and the relocated engine play the same games in the simulation.
The relocated card has its RAM physically at `$4200–$5FFF`, and any access to the old range is a trap that reports
its address.
- **ROM 3.6**: 7 games pass, 6 of them not used to build the patch list. Latch traffic is identical byte for byte
  and cycle for cycle, there were no accesses to the old range, and the card RAM is identical except the pointer
  bytes in zero page (`$AD`, `$AF`), which differ by exactly `$40`.
- **ROM 1.5**: 3 unseen games pass the same way.
- **Data check** (`tools/dataread.py`): of 8,000–13,000 ROM bytes the original engine read as data, the only
  patched ones are the 13 pointer-table bytes, which are meant to change.

**Bugs found and fixed along the way**
- The tool first read the command table from the wrong range (`$FFC6–$FFEF`). In 1.5 that sent the static walk into
  the opening-book data and patched one book byte (`$DB4E`). The verification caught it: two 1.5 games diverged
  after about 130 latch bytes. With the correct range that patch is gone. Two real patches were also added, both
  in the block-upload command handler (`STX $1F80` / `STY $1F81` at `$FE50`), which no game had used yet.
- The second pointer table's last entry (`$A634`) was never used in play. The tool now completes a table to the
  length of the others when the next bytes are RAM pages.

**Not covered yet**
- Block commands 2 and 3, where the C64 sends a card RAM address, weren't used in these games. Their addresses must
  be translated in the glue (phase 2). Loading and saving games will exercise them.
- About 280 (3.6) and 390 (1.5) patches are in code that never ran. They pass the static checks (no overlapping
  instructions, no "always taken" branch in front, not read as data), but only wider play will prove them.
- So far the simulation runs the relocated engine on its own CPU. Running it on the C64's CPU is phase 2.
