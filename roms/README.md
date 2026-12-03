# ROM files (not included)

Put these files here, or set env `TFCC_ROMS` to the folder that has them. `make.py` checks each SHA-1 and refuses
other dumps, because the relocation and patch lists are made for these exact ROMs.

## For the build

| File | SHA-1 | What |
|---|---|---|
| `TFCC_BROM_3.6.bin` | `fa8170606313adeaadad3bbf1ca18cae567e4207` | card ROM 3.6 (32 KB), the newer engine |
| `TFCC_BROM_1.5.bin` | `a9912f82364bb424df9eced39fb709b3ba8a7f9e` | card ROM 1.5 (32 KB), the original 1990 engine (MAME's `brom_1.5`) |
| `TFCC_CROM_1.3e.bin` | `054c2cbb5096d0dca917cc27ba0de6882585dda4` | C64 ROM 1.3e, English by jani (32 KB: bank 0 then bank 1) |
| `eapi_am29f040_v1.4.bin` | `e9e62503c2a5ad0ea66161a1a1049210cd09fe75` | EasyFlash flash driver "Am/M29F040 V1.4" (`$300` bytes) |

- If you have the C64 ROM as a 16K cartridge `TFCC_CROM_1.3e.crt` (two CHIP packets at `$8000`), put that here
  instead; `make.py` takes the `.bin` out of it.
- EAPI is in bank 0 of most EasyFlash `.crt` files made with the EasyFlash tools:
  `python tools/eapi_extract.py some_easyflash.crt` copies it here and checks the SHA-1.

## For the simulators only

`tools/cosim.py` and `tools/chamsim.py` also need the stock C64 ROMs (env `TFCC_C64ROMS` for another folder):

| File | SHA-1 |
|---|---|
| `kernal.901227-03.bin` | `1d503e56df85a62fee696e7618dc5b4e781df1bb` |
| `basic.901226-01.bin` | `79015323128650c742a3694c9429aa91f355905e` |
| `chargen.901225-01.bin` | `adc7c31e18c7c7413d54802ef2f4193da14711aa` |

The disk-menu checks (`think_save.py`, `load_game.py`, ...) take a `.d64` of the original ChessCard disk 1 as an
argument.
