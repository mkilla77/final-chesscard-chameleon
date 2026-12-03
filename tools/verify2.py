"""Step 2 check: the port engine image (relocated + communication patches) against the original card ROM.

usage: verify2.py <brom 3.6|1.5> <think secs> "e2-e4,d2-d4" ["game2" ...]

Port side: the card CPU is a plain NMOS 6502 (a 65C02 instruction stops the run). Card memory: RAM $0000-$01FF,
the old range $0200-$1FFF is a trap, RAM at $4200-$5FFF, the shared page $7000-$7FFF (helpers at $7E00, mailbox
SUB $7FF8 / MAIN $7FF9), the engine image at $8000-$FFFF (writes trapped). The C64 still talks to its latch at $DF00;
a write there lands in SUB and raises the card NMI, a card write to MAIN lands in the C64's latch.
Helper cycles follow the cost table from engine_patch.py, so timing equals the original and the latch traffic must
match byte for byte.
"""
import sys, json, collections
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
from cosim import System
from m65 import CPU
from robot import Robot, CRT_DIR

BUILD = __file__.replace('\\', '/').rsplit('/', 2)[0] + '/build/'
SUB, MAIN = 0x7FF8, 0x7FF9


def port_system(helpers, cost):
    class PortSystem(System):
        def __init__(self, crom, brom, **k):
            super().__init__(crom, brom, **k)
            self.card = CPU(self.card_read, self.card_write, cmos=False)
            self.shared = bytearray(0x1000)
            self.shared[0xE00:0xE00 + len(helpers)] = helpers
            self.reloc = bytearray(0x2000)       # card RAM $4200-$5FFF stored at $0200-$1FFF offsets
            self.traps = collections.Counter()
            orig_step = self.card.step
            card = self.card
            mark = {}

            def hook(cpu, pc, op):
                mark['pc'] = pc
                mark['cyc'] = cpu.cycles
            card.trace_hook = hook

            def step():
                r = orig_step()
                c = cost.get(mark['pc'])
                if c is not None:
                    card.cycles = mark['cyc'] + c
                return r
            card.step = step

        def card_read(self, a):
            if a & 0x8000:
                return self.brom[a & 0x7FFF]
            if a < 2:
                self.traps['6510 port $%04X read at $%04X' % (a, self.card.pc)] += 1
            if a < 0x200:
                return self.cram[a]
            if 0x4200 <= a < 0x6000:
                return self.cram[a - 0x4000]
            if 0x7000 <= a < 0x8000:
                if a == SUB:
                    self.sub_pending = False
                return self.shared[a - 0x7000]
            self.traps['read $%04X at $%04X' % (a, self.card.pc)] += 1
            return 0xFF

        def card_write(self, a, v):
            if a < 2:
                self.traps['6510 port $%04X write at $%04X' % (a, self.card.pc)] += 1
            if a < 0x200:
                self.cram[a] = v
            elif 0x4200 <= a < 0x6000:
                self.cram[a - 0x4000] = v
            elif 0x7000 <= a < 0x8000:
                self.shared[a - 0x7000] = v
                if a == MAIN:
                    self.log.append((self.c64.cycles, '<', v))
                    self.main_latch = v
                    if not self.main_pending:
                        self.c64.nmi_pending = True
                    self.main_pending = True
            else:
                self.traps['write $%04X at $%04X' % (a, self.card.pc)] += 1

        def io_write(self, a, v):
            if 0xDF00 <= a < 0xE000:                 # C64 -> card: into SUB, card NMI
                self.stats['c64_latch_write'] += 1
                self.log.append((self.c64.cycles, '>', v))
                self.sub_latch = v
                self.shared[SUB - 0x7000] = v
                self.sub_pending = True
                self.card.nmi_pending = True
                return
            super().io_write(a, v)
    return PortSystem


if __name__ == '__main__':
    ver, think = sys.argv[1], float(sys.argv[2])
    games = [[m.split('-') for m in g.split(',')] for g in sys.argv[3:]]
    orig = open(CRT_DIR + 'TFCC_BROM_%s.bin' % ver, 'rb').read()
    eng = open(BUILD + 'TFCC_ENGINE_%s.bin' % ver, 'rb').read()
    helpers = open(BUILD + 'glue_engine_v0_7E00.bin', 'rb').read()
    cost = {int(k, 16): v for k, v in json.load(open(BUILD + 'TFCC_ENGINE_%s.bin.json' % ver))['cost'].items()}
    ok_all = True
    for g in games:
        name = ','.join('-'.join(m) for m in g)
        ra = Robot(orig)
        rb = Robot(eng, system_cls=port_system(helpers, cost))
        err = None
        for r in (ra, rb):
            try:
                r.boot()
                r.play(g, think)
            except RuntimeError as e:
                err = str(e)
        la, lb = ra.s.log, rb.s.log
        same = la == lb
        first = next((i for i, (x, y) in enumerate(zip(la, lb)) if x != y), None if len(la) == len(lb) else min(len(la), len(lb)))
        diffs = [(a, ra.s.cram[a], rb.s.cram[a]) for a in range(0x2000) if ra.s.cram[a] != rb.s.cram[a]]
        stack = [d for d in diffs if 0x100 <= d[0] < 0x200]
        other = [d for d in diffs if (d[2] - d[1]) & 0xFF != 0x40 and not 0x100 <= d[0] < 0x200]
        ok = same and not rb.s.traps and not err and not other
        ok_all &= ok
        print('%s  %s: latch %d/%d %s; traps %s; RAM diffs %d (stack page %d, pointer %d, other %d)%s' % (
            'PASS' if ok else 'FAIL', name, len(la), len(lb), 'identical' if same else 'differ at #%s' % first,
            dict(rb.s.traps) or 'none', len(diffs), len(stack), len(diffs) - len(stack) - len(other), len(other),
            ('; ERROR ' + err) if err else ''))
        if other:
            print('   non-pointer RAM diffs:', ' '.join('$%04X:%02X/%02X' % d for d in other[:16]))
        if not same and first is not None:
            print('   orig:', ' '.join('%s%02X' % (d, v) for _, d, v in la[max(0, first - 4):first + 8]))
            print('   port:', ' '.join('%s%02X' % (d, v) for _, d, v in lb[max(0, first - 4):first + 8]))
    print('ALL PASS' if ok_all else 'SOME FAILED')
