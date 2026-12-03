# The Final ChessCard on the Turbo Chameleon 64

The Final ChessCard (TASC, 1989/90) was a C64 cartridge with its own chess computer: a 65SC02 at 5 MHz with its own
ROM and RAM. The C64 drew the board and menus; the card did the thinking. This project runs the card's chess engine
on the Turbo Chameleon 64's own CPU in turbo mode, next to the original C64 program, as an EasyFlash `.crt`. No
ChessCard hardware is needed.

Neither program was rewritten. The Chameleon's MMU gives the C64 program and the engine each their own memory map,
and a small "glue" layer stands in for the card's hardware: the two latches, the bank register and the second CPU.

Status: **v1.2**, tested on a Turbo Chameleon 64 V2 (docking station, core Beta-9r). The user manual of the
cartridge is [docs/RELEASE_README.txt](docs/RELEASE_README.txt).

## Download

The ready cartridge is on the [Releases page](https://github.com/mkilla77/final-chesscard-chameleon/releases/latest):
`TFCC_Chameleon_port_v1.2.crt`, or the zip with the `.crt`, the two original ChessCard disks and the manual. Copy
the `.crt` to the Chameleon's SD card and start it from the file browser in cartridge slot 3 or 4; the manual has the
details. It runs only on a Turbo Chameleon 64 (it needs the Chameleon's MMU), not in VICE, on an EasyFlash 3 or on an
Ultimate.

The ROMs the build needs are in [roms/](roms/), with where each one comes from. They are TASC's software (the
English C64 ROM 1.3e is jani's translation), from jani's page
[The Final Chesscard - World of Jani](https://blog.worldofjani.com/?p=3460), where they have been available for years.

https://csdb.dk/release/?id=266404

## Build

Python 3.7 or later, nothing else (the tools include their own 6502 assembler).

1. `python make.py` (it uses the ROMs in `roms/`; list and checksums in [roms/README.md](roms/README.md))

The result is `build/TFCC_CHAMELEON.crt`. With the listed ROMs it is byte for byte the released v1.2
(SHA-1 `5575d0ec9e25a0790765c133f7e0b5bb40fa6ba9`); `make.py` prints that.

What `make.py` does:

| Step | Tool | |
|---|---|---|
| 1 | `make.py` | checks the ROM files (SHA-1) |
| 2 | `tools/reloc_apply.py` | moves each engine's RAM `$0200-$1FFF` to `$4200-$5FFF` (`patches/reloc_3.6.json`, `reloc_1.5.json`) |
| 3 | `tools/engine_patch.py` | engine images: latch accesses, 65C02 instructions and wait loops call the glue (`src/engine_patch.asm`, `src/engine_helpers_v0.asm`) |
| 4 | `tools/ui_patch.py` | C64 program: all 46 `$DExx/$DFxx` accesses (31 latch, 15 bank register) call the glue (`src/ui_patch*.asm`, `src/glue_ui_v0.asm`) |
| 5 | `tools/build_crt.py` | the `.crt`: boot code and loader, glue page, both engines, later C64-side patches |

## How it works

**The engine is plain 6502.** Of the card ROM code that runs, only the communication block (`$FDC3-$FFFF`) uses
65C02 instructions (PHX/PHY/PLX/PLY). No decimal mode, no stack tricks. So the engine runs unchanged on the 6510,
at its own addresses; only its RAM moves. `tools/taint_run.py` plays games in a two-CPU simulation and tracks where
every RAM pointer's page byte comes from; `tools/reloc.py` then patches every operand and table byte that points
into `$0200-$1FFF` (1,204 bytes in ROM 3.6, 1,328 in 1.5). The patch lists in `patches/` are its output, so a build
doesn't need to repeat the analysis.

**Memory map** (MMU: 16 slots of 4 KB):

| Range | UI context | Engine context |
|---|---|---|
| `$0000-$01FF` | UI zero page and stack | engine zero page (swapped), engine stack `$0140-$01BF` |
| `$0200-$3FFF` | screen, sprites, IRQ code, bitmap | same (the VIC keeps showing it) |
| `$4000-$5FFF` | UI RAM | engine RAM (card `$0200-$1FFF`, relocated) |
| `$6000-$6FFF` | UI RAM code | same; the zero-page swap code is mapped here only while it runs |
| `$7000-$7FFF` | glue: latch mailbox, scheduler, IRQ bridge, settings code | same page |
| `$8000-$FFFF` | EasyFlash ROM (UI), I/O, KERNAL | engine image in RAM (`$01=$34`) |

**The glue** (`src/glue_v1.asm`, `src/engine_helpers_v1.asm`):
- a byte the C64 program sends to the card runs the engine's own NMI handler at once, as a nested context, as
  the hardware would; the reply is in the mailbox before the C64 program polls for it;
- the engine's wait loops yield instead of spinning;
- a CIA 2 timer NMI shares the CPU: the C64 program's main loop gets a slice of each frame, the engine the rest;
- the C64 program's raster interrupts (an 8-band sprite multiplexer) are served at once during engine time
  through a bridge that swaps in only the one zero-page byte the multiplexer uses;
- a full context switch rewrites 10 MMU slots, swaps the zero page and sets `$01` and the EasyFlash control
  register: about 2,500 cycles.

The time control comes from the C64 program, which sends the card a tick byte; a faster engine searches deeper in
the same time.

**C64-side patches added in `build_crt.py`:** raster table moved 3 lines later (in turbo the multiplexer wrote the
next band's sprite data too early), settings saved in EasyFlash bank 8 through EAPI instead of on disk, disk
transfers at 1 MHz, a crash report screen, Load/Replay swapped in the load dialog, a message instead of LOAD
EXPANSION (expansions load into `$7000`, the glue page), and the computer resumes after a DISK menu item.

**EasyFlash banks:** 0 boot code, loader, EAPI, crash report; 1-2 C64 program; 3-4 engine 3.6; 5-6 engine 1.5;
7 glue page and zero-page swap code; 8 saved settings. No chip is left empty, because the Chameleon drops empty
chips when it writes a changed `.crt` back to the SD card.

The full story, with every measurement and bug, is in [docs/FEASIBILITY.md](docs/FEASIBILITY.md) and
[docs/CHAMELEON_PLAN.md](docs/CHAMELEON_PLAN.md).

## Simulators and checks

Everything was developed against two simulators in `tools/` before it went onto the hardware:

- `cosim.py`: the original two-CPU machine, a 6510 C64 and the card's 65SC02 linked by the two latches, as Denise
  and MAME emulate the card. `robot.py` plays moves on it with a joystick robot.
- `chamsim.py`: a single-CPU Turbo Chameleon running the `.crt` (MMU, turbo, EasyFlash with Am29F040 flash, CIA
  timer NMIs). `vdrive.py` adds a virtual 1541 for the disk menus.

They need the stock C64 ROMs as well (see `roms/README.md`). Some of the checks:

| Tool | Checks |
|---|---|
| `run_cham.py <crt> 5 "e2-e4,g1-f3"` | boots and plays; interrupt latency, engine share, traps |
| `spr_game.py <crt> 5 "e2-e4"` | every sprite line the VIC draws against what the C64 program meant |
| `set_test.py <crt>` | saved settings in flash, including the Chameleon's write-back of the `.crt` |
| `verify_port.py` | the port's engine and C64 patches against the originals, two CPUs, timing-exact |
| `think_save.py`, `resume_test.py`, `load_game.py`, `book_test.py`, `exp_test.py` | disk menus (need a `.d64` of the original disks) |
| `reset_test.py`, `crash_test.py` | reset during thinking, the crash screen |

Each tool's docstring says what it does and how to call it. `tools/asm6502.py` is a small two-pass assembler for
the sources in `src/`; `tools/m65.py` is the 6502/65C02 core both simulators use.

The no-slot version in `docs/NOSLOT_PLAN.md` (`build_noslot.py`, `src/noslot_loader.asm`) is an experiment on hold.

## License

The tools, sources, patch lists and documents in this repository are under the MIT license ([LICENSE](LICENSE)).

It does not cover the files in `roms/` or a `.crt` built from them (the released one included):
- The Final ChessCard ROMs are TASC's software (1989/1990); the English C64 ROM 1.3e is jani's translation. They are
  here as published on jani's page, so the build works out of the box, and the `.crt` contains patched copies of
  them. If you hold the rights to them and want them removed, please open an issue.
- The EasyFlash driver EAPI is by Thomas 'skoe' Giesel, under the zlib license.

## Credits

- The Final ChessCard: TASC, Rotterdam, 1989/1990.
- English C64 ROM 1.3e, and the ROM and disk downloads: jani
  ([The Final Chesscard - World of Jani](https://blog.worldofjani.com/?p=3460)).
- Turbo Chameleon 64: Individual Computers.
- EasyFlash and its EAPI flash driver: Thomas 'skoe' Giesel ([skoe.de/easyflash](https://skoe.de/easyflash/)).
- Reference for the card's hardware: the ChessCard emulation in MAME (`src/devices/bus/c64/fcc.cpp`) and Denise.
- Chameleon port: 2026.

More about the card: [jani's page](https://blog.worldofjani.com/?p=3460) and
[Spacious Mind](https://www.spacious-mind.com/html/the_final_chess_card_for_commo.html).
