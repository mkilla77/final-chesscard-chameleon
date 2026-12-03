"""Run a .prg in the Chameleon simulation with no cartridge (as if started from the file browser): KERNAL reset
to BASIC, load the .prg, jump to its SYS address, run, then print the text screen and save a PNG.
usage: run_probe.py <prg> [sys address, default $080D] [png path]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chamsim import ChamSystem
from cosim import render_png

prg = open(sys.argv[1], 'rb').read()
entry = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x080D
s = ChamSystem(None)
s.reset()
s.run(3000000)                                   # KERNAL reset, BASIC ready
load = prg[0] | prg[1] << 8
for i, b in enumerate(prg[2:]):
    s.ram[load + i] = b
s.cpu.pc = entry
s.run(2000000)


def text(c):
    if 1 <= c <= 26:
        return chr(c + 0x40)
    if 0x20 <= c <= 0x3F:
        return chr(c)
    return '.'


for row in range(25):
    line = ''.join(text(s.ram[0x0400 + row * 40 + k]) for k in range(40)).rstrip()
    if line:
        print(line)
print('-- pc $%04X, cartridge type $%02X, EasyFlash mode %d bank %d, slot $12 %07X, slot $13 %07X' % (
    s.cpu.pc, s.cfg_crt, s.ef_mode & 3, s.ef_bank, s.slot_ext[0x12], s.slot_ext[0x13]))
if len(sys.argv) > 3:
    render_png(s, sys.argv[3])
