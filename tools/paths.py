"""Where the tools find the ROMs and put their output.

roms/   your own ROM files (not in the repository, see roms/README.md); override with env TFCC_ROMS
build/  everything make.py produces
work/   screenshots and logs from the simulation tools
The simulators also need the stock C64 ROMs (kernal, basic, chargen); by default they are in roms/ too, override
with env TFCC_C64ROMS.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROMS = os.path.join(os.environ.get('TFCC_ROMS', os.path.join(ROOT, 'roms')), '')
C64ROMS = os.path.join(os.environ.get('TFCC_C64ROMS', ROMS), '')
BUILD = os.path.join(ROOT, 'build', '')
WORK = os.path.join(ROOT, 'work', '')

KERNAL = C64ROMS + 'kernal.901227-03.bin'
BASIC = C64ROMS + 'basic.901226-01.bin'
CHARGEN = C64ROMS + 'chargen.901225-01.bin'
