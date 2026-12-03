"""Play games with provenance tracking on the card CPU; save pointer origins, compares and coverage.
usage: taint_run.py <out.pkl> <brom 3.6|1.5> <think secs> "e2-e4,d2-d4" ["moves2" ...]
Each move list is a separate game from power-on.
"""
import sys, pickle, collections
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
from m65 import CPU, table
from robot import Robot, CRT_DIR
from taint import Taint

out, ver, think = sys.argv[1], sys.argv[2], float(sys.argv[3])
games = [[m.split('-') for m in g.split(',')] for g in sys.argv[4:]]
brom = open(CRT_DIR + 'TFCC_BROM_%s.bin' % ver, 'rb').read()
tab = table(True)
agg = {'ptr_hi': collections.defaultdict(set), 'ptr_unknown': collections.Counter(), 'compares': collections.Counter(),
       'idx_cross': collections.Counter(), 'direct': collections.defaultdict(set), 'pcs': collections.Counter(), 'logs': []}
for g in games:
    r = Robot(brom)
    s = r.s
    card = s.card

    def peek(a):
        if a & 0x8000:
            return s.brom[a & 0x7FFF]
        if a < 0x2000:
            return s.cram[a]
        return 0xFF

    t = Taint(card, peek)
    pcs = agg['pcs']

    def hook(cpu, pc, op):
        pcs[pc] += 1
        ent = tab.get(op)
        if ent:
            t.before(pc, ent)
    card.trace_hook = hook
    orig_int = card.interrupt

    def intr(vec, brk=False):
        t.interrupt()
        orig_int(vec, brk)
    card.interrupt = intr
    r.boot()
    r.play(g, think)
    for k in ('ptr_unknown', 'compares', 'idx_cross'):
        agg[k].update(getattr(t, k))
    for pc, v in t.ptr_hi.items():
        agg['ptr_hi'][pc] |= v
    for pc, v in t.direct.items():
        agg['direct'][pc] |= v
    agg['logs'].append(list(s.log))
    print('game %s: latch bytes %d' % (','.join('-'.join(m) for m in g), len(s.log)))
agg = {k: (dict(v) if isinstance(v, (collections.Counter, collections.defaultdict)) else v) for k, v in agg.items()}
pickle.dump(agg, open(out, 'wb'))
print('pointer sites:', len(agg['ptr_hi']), ' unknown-origin sites:', len(agg['ptr_unknown']),
      ' index-crossing sites:', len(agg['idx_cross']))
for pc, tags in sorted(agg['ptr_hi'].items()):
    print('  $%04X <- %s' % (pc, ', '.join('%s $%04X' % tg for tg in sorted(tags))))
for pc, n in agg['ptr_unknown'].items():
    print('  unknown origin at $%04X (%d)' % (pc, n))
for pc, n in agg['idx_cross'].items():
    print('  index crosses range edge at $%04X (%d)' % (pc, n))
