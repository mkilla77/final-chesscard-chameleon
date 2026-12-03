"""Sprite-multiplexer deadline check: at each entry of the UI's raster handler ($1900), how many raster lines are left
before the band it sets up starts (sprite Y from $19E3+X, X = $40)? The Y writes come first, then about 3 lines of
X/pointer/colour writes, so fewer than 3 lines left means a visible glitch in that band.
usage: band_check.py <crt> <think secs> <moves>   (env GLUE = glue source the crt was built from)"""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm6502 import assemble
from chamsim import ChamSystem
from robot import Robot
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
crt = open(sys.argv[1], 'rb').read()
segs, gsym = assemble(open(os.path.join(ROOT, 'src', os.environ.get('GLUE', 'glue_v1.asm')), encoding='utf-8').read())
gs = {k.upper(): v for k, v in gsym.items()}
r = Robot(b'', system_cls=lambda crom, brom, **k: ChamSystem(crt, gs, list(range(2, 256))))
s = r.s; cpu = s.cpu
slack = collections.Counter()
on = [False]
st0 = cpu.step
def step():
    if on[0] and cpu.pc == 0x1900:
        x = s.ram[0x40] & 7
        y = s.ram[0x19E3 + x]
        line = s.raster()
        d = y - line
        if d < -150: d += 312
        slack[max(-10, min(d, 40))] += 1
    return st0()
cpu.step = step
r.frames(150); r.joy(right=True, down=True); r.frames(20); r.joy(); r.frames(5)
on[0] = True
for mv in sys.argv[3].split(','):
    a, b = mv.split('-')
    r.move(a, b); s.run(int(985248 * float(sys.argv[2])))
tot = sum(slack.values())
bad = sum(n for d, n in slack.items() if d < 3)
print('handler entries %d; lines left before the band: %s' % (tot, ' '.join('%d:%d' % (d, n) for d, n in sorted(slack.items()))))
print('fewer than 3 lines left (glitch): %d (%.2f%%); fewer than 1 (band missed): %d' % (
    bad, 100 * bad / max(1, tot), sum(n for d, n in slack.items() if d < 1)))
print('traps:', dict(s.traps) or 'none')
