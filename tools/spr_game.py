"""Play moves in the Chameleon simulation and check every sprite line the VIC would draw against what the UI's
multiplexer meant (sprview.check): early = the next band's values in a band's last rows (turbo writes too soon),
late = the previous band's values in the first rows (handler too late), missing = band not drawn.
usage: spr_game.py <crt> <think secs> "e2-e4,g1-f3"     env IOCOST=1: I/O instructions cost 1 cycle in turbo
                                                          env PNG=prefix: also render the last frame of each move"""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm6502 import assemble
from chamsim import ChamSystem, cham_system, make_bridge_watch
from robot import Robot, FRAME
from sprview import SPR_REGS, check, render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
crt = open(sys.argv[1], 'rb').read()
think = float(sys.argv[2])
moves = [m.split('-') for m in sys.argv[3].split(',')]
segs, gsym = assemble(open(os.path.join(ROOT, 'src', os.environ.get('GLUE', 'glue_v1.asm')), encoding='utf-8').read())
gsym = {k.upper(): v for k, v in gsym.items()}
blist = list(range(2, 256))
r = Robot(b'', system_cls=lambda crom, brom, **k: cham_system(crt, gsym, blist))
s = r.s
make_bridge_watch(s, gsym, blist)
if os.environ.get('IOCOST'):
    s.io_cost = int(os.environ['IOCOST'])
r.boot(150)
w0 = s.cpu.write
rec = None


def wlog(a, v):
    if (0xD000 <= a <= 0xD02E and s.cfg()[2] and s.ef_mode & 3 != 1 and (s.cfg()[0] or s.cfg()[1])) \
            or 0x07F8 <= a <= 0x07FF:
        rec['log'].append((s.cycles + 3, a, v))
    w0(a, v)


def new_rec():
    return {'start': s.cycles, 'regs0': {a: s.vic[a & 0x3F] for a in SPR_REGS},
            'ptr0': {a: s.ram[a] for a in range(0x07F8, 0x0800)}, 'log': []}


s.cpu.write = wlog
total = collections.Counter()
for i, (a, b) in enumerate(moves):
    rec = new_rec()
    r.move(a, b)
    s.run(int(985248 * think))
    rec['end'] = s.cycles
    res = check(s, rec)
    total += res
    n = sum(res.values())
    print('move %d %s-%s: sprite lines %d; ok %d, early %d, late %d, missing %d, free %d; traps %s' % (
        i + 1, a, b, n, res['ok'], res['early'], res['late'], res['missing'], res['free'], dict(s.traps) or 'none'))
    sys.stdout.flush()
    if os.environ.get('PNG'):
        r2 = new_rec()
        rec = r2
        s.run(2 * FRAME)
        r2['end'] = s.cycles
        render(s, r2, os.path.join(ROOT, 'work', '%s_move%d.png' % (os.environ['PNG'], i + 1)))
n = sum(total.values())
print('total: sprite lines %d; early %d (%.3f%%), late %d (%.3f%%), missing %d' % (
    n, total['early'], 100 * total['early'] / max(1, n), total['late'], 100 * total['late'] / max(1, n), total['missing']))
