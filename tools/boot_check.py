"""Boot a .crt in the Chameleon simulation and report whether the UI came up (env CHAM as in menu_explore.make).
usage: boot_check.py <crt> <png name>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M
from sprview import record, render
from robot import FRAME

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
r = M.make(sys.argv[1])
s = r.s
try:
    r.boot(150)
    r.frames(50)
    ok = True
except Exception as e:                      # e.g. the robot can't find the pointer
    print('boot exception:', type(e).__name__, e)
    ok = False
rec = record(s, 2 * FRAME)
render(s, rec, os.path.join(ROOT, 'work', sys.argv[2] + '.png'))
print('pc $%04X view %d slot8 %06X slot12 %06X cfg_mode %s mmu_regs %s ef bank %d mode %d' % (
    s.cpu.pc, s.ram[0x7F83], s.slot[8], s.slot[12], s.cfg_mode, s.mmu_regs(), s.ef_bank, s.ef_mode))
print('VIC $D020-$D023: %s' % s.vic[0x20:0x24].hex(), 'driver calls', dict(s.ceapi_calls))
print('traps', dict(s.traps) or 'none')
print('BOOTED' if ok and not s.traps else 'NOT BOOTED (or traps)')
