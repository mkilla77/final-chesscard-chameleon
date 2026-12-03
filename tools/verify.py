"""Verify a relocated card ROM: play identical games with the original and the relocated engine and compare.

usage: verify.py <brom 3.6|1.5> <relocated.bin> <delta pages> <think secs> "e2-e4,d2-d4" ["game2" ...]

The relocated engine runs on a card whose RAM $0200-$1FFF answers at $0200+delta*256 instead. Any access to the
old range is recorded with its PC (a missed patch). The latch traffic of both runs must match byte for byte, cycle
for cycle, and the card RAM must match except for pointer high bytes (which differ by exactly delta).
"""
import sys, collections
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
from cosim import System
from robot import Robot, CRT_DIR

LO, HI = 0x0200, 0x2000


def reloc_system(delta):
    base = delta << 8

    class RelocSystem(System):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.old_hits = collections.Counter()

        def card_read(self, a):
            if a & 0x8000:
                return self.brom[a & 0x7FFF]
            if a < LO:
                return self.cram[a]
            if LO <= a < HI:
                self.old_hits[self.card.pc] += 1
                return 0xFF
            if LO + base <= a < HI + base:
                return self.cram[a - base]
            if (a & 0x7F00) == 0x7F00:
                self.sub_pending = False
                return self.sub_latch
            return 0xFF

        def card_write(self, a, v):
            if a < LO:
                self.cram[a] = v
            elif LO <= a < HI:
                self.old_hits[self.card.pc] += 1
            elif LO + base <= a < HI + base:
                self.cram[a - base] = v
            elif (a & 0x7F00) == 0x7F00:
                self.log.append((self.c64.cycles, '<', v))
                self.main_latch = v
                if not self.main_pending:
                    self.c64.nmi_pending = True
                self.main_pending = True
    return RelocSystem


if __name__ == '__main__':
    ver, rpath, delta, think = sys.argv[1], sys.argv[2], int(sys.argv[3], 0), float(sys.argv[4])
    games = [[m.split('-') for m in g.split(',')] for g in sys.argv[5:]]
    orig = open(CRT_DIR + 'TFCC_BROM_%s.bin' % ver, 'rb').read()
    relo = open(rpath, 'rb').read()
    ok_all = True
    for g in games:
        name = ','.join('-'.join(m) for m in g)
        ra = Robot(orig)
        rb = Robot(relo, system_cls=reloc_system(delta))
        for r in (ra, rb):
            r.boot()
            r.play(g, think)
        la, lb = ra.s.log, rb.s.log
        same_log = la == lb
        first = next((i for i, (x, y) in enumerate(zip(la, lb)) if x != y), None)
        diffs = [(a, ra.s.cram[a], rb.s.cram[a]) for a in range(0x2000) if ra.s.cram[a] != rb.s.cram[a]]
        ptr_like = [d for d in diffs if (d[2] - d[1]) & 0xFF == delta]
        other = [d for d in diffs if (d[2] - d[1]) & 0xFF != delta]
        hits = rb.s.old_hits
        ok = same_log and not hits and not other
        ok_all &= ok
        print('%s  %s: latch %d/%d bytes %s; old-range accesses %d at %s; RAM diffs %d (pointer bytes %d, other %d)' % (
            'PASS' if ok else 'FAIL', name, len(la), len(lb), 'identical' if same_log else 'differ at #%s' % first,
            sum(hits.values()), ' '.join('$%04X' % p for p in sorted(hits)[:12]) or '-', len(diffs), len(ptr_like), len(other)))
        if other:
            print('   other RAM diffs:', ' '.join('$%04X:%02X/%02X' % d for d in other[:16]))
        if ptr_like:
            print('   pointer-byte diffs:', ' '.join('$%04X' % d[0] for d in ptr_like[:16]))
        rb.png(rpath + '.%s.png' % name.replace(',', '_'))
    print('ALL PASS' if ok_all else 'SOME FAILED')
