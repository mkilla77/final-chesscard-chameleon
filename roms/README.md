# ROM files

The four files the build needs are here. `make.py` checks each SHA-1 and refuses other dumps, because the relocation
and patch lists are made for these exact ROMs. To build from another folder, set env `TFCC_ROMS`.

## For the build (included)

| File | SHA-1 | What |
|---|---|---|
| `TFCC_BROM_3.6.bin` | `fa8170606313adeaadad3bbf1ca18cae567e4207` | card ROM 3.6 (32 KB), the newer engine |
| `TFCC_BROM_1.5.bin` | `a9912f82364bb424df9eced39fb709b3ba8a7f9e` | card ROM 1.5 (32 KB), the original 1990 engine (MAME's `brom_1.5`) |
| `TFCC_CROM_1.3e.bin` | `054c2cbb5096d0dca917cc27ba0de6882585dda4` | C64 ROM 1.3e, English by jani (32 KB: bank 0 then bank 1) |
| `eapi_am29f040_v1.4.bin` | `e9e62503c2a5ad0ea66161a1a1049210cd09fe75` | EasyFlash flash driver "Am/M29F040 V1.4" (`$300` bytes) |

### Where they come from

The three ChessCard ROMs are byte for byte the downloads on jani's page
**[The Final Chesscard - World of Jani](https://blog.worldofjani.com/?p=3460)**, only renamed:

| File here | Download on that page | File in the zip |
|---|---|---|
| `TFCC_CROM_1.3e.bin` | English crom 1.3e / brom 1.5: `TheFinalChesscardROM13en.zip` | `Chesscard_ROM1_en_CROM_1.3e_16-07-90.bin` |
| `TFCC_BROM_1.5.bin` | the same zip | `Chesscard_ROM2_BROM_1.5_22-05-90.bin` |
| `TFCC_BROM_3.6.bin` | brom 3.6: `Chesscard_ROM2_BROM_3.6_22-05-90.zip` | `Chesscard_ROM2_BROM_3.6_22-05-90.bin` |

- The Final ChessCard and its ROMs are TASC's software (Rotterdam, 1989/1990). The English C64 ROM 1.3e is jani's
  translation of TASC's German C64 ROM 1.3 (16-07-90).
- jani's page also has the original ChessCard disks (`TFCC_TheFinalChessCard_Disk.zip`), the German manual and the
  extras, and older ROM versions.
- MAME (`src/devices/bus/c64/fcc.cpp`) and Denise emulate the card with the same ROMs.

The EasyFlash driver is EAPI "Am/M29F040 V1.4" by Thomas 'skoe' Giesel (zlib license), assembled from
`eapi-am29f040.s` of the EasyFlash project: [gitlab.com/easyflash/eapi](https://gitlab.com/easyflash/eapi)
([GitHub mirror](https://github.com/easyflash-mirror/eapi)), [skoe.de/easyflash](https://skoe.de/easyflash/).
The same 768 bytes are in bank 0 of most EasyFlash `.crt` files; `python tools/eapi_extract.py some_easyflash.crt`
takes them out of one and checks the SHA-1.

If you have the C64 ROM as a 16K cartridge `TFCC_CROM_1.3e.crt` (two CHIP packets at `$8000`) instead of the `.bin`,
`make.py` takes the `.bin` out of it.

## For the simulators only (not included)

`tools/cosim.py` and `tools/chamsim.py` also need the stock C64 ROMs. They come with the
[VICE emulator](https://vice-emu.sourceforge.io/): folder `C64` of a VICE install, where they are called `kernal`,
`basic` and `chargen` (VICE 3.6) or `kernal-901227-03.bin` and so on (newer versions). Copy them here under these
names, or set env `TFCC_C64ROMS` to a folder that has them under these names:

| File | SHA-1 |
|---|---|
| `kernal.901227-03.bin` | `1d503e56df85a62fee696e7618dc5b4e781df1bb` |
| `basic.901226-01.bin` | `79015323128650c742a3694c9429aa91f355905e` |
| `chargen.901225-01.bin` | `adc7c31e18c7c7413d54802ef2f4193da14711aa` |

The disk-menu checks (`think_save.py`, `load_game.py`, ...) take a `.d64` of the original ChessCard disk 1 as an
argument (`TFCC_Disk1.d64` from jani's disk zip).
