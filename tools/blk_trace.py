"""Log the block commands (2 = C64 -> card RAM, 3 = card RAM -> C64) and command 1 in the Chameleon simulation.
usage: blk_trace.py <crt> [moves "e2-e4,..."] [think secs]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm6502 import assemble
from chamsim import ChamSystem
from robot import Robot, FRAME

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
crt = open(sys.argv[1], 'rb').read()
segs, gsym = assemble(open(os.path.join(ROOT, 'src', 'glue_v1.asm'), encoding='utf-8').read())
gsym = {k.upper(): v for k, v in gsym.items()}
r = Robot(b'', system_cls=lambda crom, brom, **k: ChamSystem(crt, gsym, list(range(2, 256))))
s = r.s
HOOKS = {0xFE41: 'cmd2 addr', 0xFE48: 'cmd2 len-1', 0xFE86: 'cmd3 addr', 0xFE8D: 'cmd3 len-1', 0xFE37: 'cmd1 addr'}
events = []


def mk(name):
    def h(sysm):
        c = sysm.cpu
        if sysm.slot[8] != 0x8000:          # engine view
            events.append((sysm.cycles, name, c.x | c.y << 8))
            print('%10d  %-11s $%04X' % (sysm.cycles, name, c.x | c.y << 8))
    return h


for a, n in HOOKS.items():
    s.kernal_traps[a] = mk(n)
r.boot(150)
print('-- booted')
if len(sys.argv) > 2:
    for mv in sys.argv[2].split(','):
        a, b = mv.split('-')
        r.move(a, b)
        s.run(int(985248 * float(sys.argv[3] if len(sys.argv) > 3 else 3)))
        print('-- moved', mv)
print('traps', dict(s.traps) or 'none')
