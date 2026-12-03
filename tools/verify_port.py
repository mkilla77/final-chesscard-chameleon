"""Step 2 checks: original ChessCard against the port pieces, two CPUs, timing-exact.

usage: verify_port.py <ui orig|port> <engine orig|port> <brom 3.6|1.5> <think secs> "e2-e4,d2-d4" [...]

ui port:     patched UI in an EasyFlash model (card bank b = EF bank b+1, starts in 16K mode at bank 1),
             glue (build/glue_ui_v0_7000.bin) at C64 $7000, MAIN mirror at $7FF9. A C64 access to $DF00 from outside
             the glue, or to $DE00-$DEFF from outside the glue (except reads), is a trap.
engine port: port engine image on an NMOS 6502 card with the mailbox (see verify2.py).
C64 and card cycles follow the cost tables, so the latch traffic must equal the original's byte for byte.
"""
import sys, os, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cosim import System, load_crom
from m65 import CPU
from robot import Robot, CRT_DIR
from verify2 import port_system

BUILD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'build') + '/'
MAIN = 0x7FF9


def make_system(ui, engine, ver):
    base = System
    if engine == 'port':
        helpers = open(BUILD + 'glue_engine_v0_7E00.bin', 'rb').read()
        cost = {int(k, 16): v for k, v in json.load(open(BUILD + 'TFCC_ENGINE_%s.bin.json' % ver))['cost'].items()}
        base = port_system(helpers, cost)
    if ui == 'orig':
        return base
    meta = json.load(open(BUILD + 'TFCC_UI_1.3e_port.bin.json'))
    glue = open(BUILD + 'glue_ui_v0_7000.bin', 'rb').read()
    gbase = int(meta['glue_base'], 16)
    site_cost = {}
    for k, v in meta['sites'].items():
        b, a = k.split(':')
        site_cost[(int(b), int(a, 16))] = v
    glue_cost = {int(k, 16): v for k, v in meta['glue'].items()}

    class EFSystem(base):
        def __init__(self, crom, brom, **k):
            flash = bytearray(0x4000) + bytearray(crom[:0x8000]) + bytearray(0x4000)   # EF banks 0..3
            super().__init__(bytes(flash), brom, **k)
            self.cart_bank, self.cart_off = 1, False
            self.ram[gbase:gbase + len(glue)] = glue
            self.traps_c64 = collections.Counter()
            c64 = self.c64
            orig_step = c64.step
            mark = {}

            def hook(cpu, pc, op):
                mark['pc'], mark['cyc'] = pc, cpu.cycles
            c64.trace_hook = hook

            def step():
                r = orig_step()
                pc = mark['pc']
                c = None
                if gbase <= pc < gbase + len(glue):
                    c = glue_cost.get(pc)
                else:
                    # patch sites wherever the UI runs them (ROM or its RAM copies): JSR into the glue costs nothing,
                    # and so do the NOPs padding the site after it
                    rd = self.peek64
                    op = rd(pc)
                    if op == 0x20 and gbase >> 8 == rd(pc + 2):
                        c = 6 if rd(pc + 1) == 0x18 else 0     # U_POLL replaces JSR $8BDD (6 cycles)
                    elif op == 0xEA and ((rd(pc - 3) == 0x20 and rd(pc - 1) == gbase >> 8) or
                                         (rd(pc - 4) == 0x20 and rd(pc - 2) == gbase >> 8 and rd(pc - 1) == 0xEA)):
                        c = 0
                if c is not None:
                    c64.cycles = mark['cyc'] + c
                return r
            c64.step = step

        def reset(self):
            self.cart_bank, self.cart_off = 1, False
            super().reset()

        def c64_read(self, a):
            # timing fidelity for the check only: in the original every read of the latch clears the card's
            # "reply pending" flag, so each reply raises an NMI on the C64 (the UI's handler is RTI). Reads of MAIN
            # take that role here, so the harmless NMIs happen at the same cycles as before.
            if a == MAIN:
                self.main_pending = False
            return super().c64_read(a)

        def peek64(self, a):
            a &= 0xFFFF
            if a == MAIN:
                return self.ram[MAIN]
            if 0xD000 <= a < 0xE000:
                return 0
            return System.c64_read(self, a)

        def peek64_unused(self, a):
            a &= 0xFFFF
            if 0xD000 <= a < 0xE000:
                return 0
            return self.c64_read(a)

        def in_glue(self):
            return gbase <= self.c64.pc < gbase + len(glue)

        def io_read(self, a):
            if 0xDF00 <= a < 0xE000 and not self.in_glue():
                self.traps_c64['read $%04X at $%04X' % (a, self.c64.pc)] += 1
            return super().io_read(a)

        def io_write(self, a, v):
            if 0xDE00 <= a < 0xDF00:
                if not self.in_glue():
                    self.traps_c64['write $%04X at $%04X' % (a, self.c64.pc)] += 1
                    return
                if (a & 0xFF) == 0x00:
                    self.cart_bank = v & 0x3F
                elif (a & 0xFF) == 0x02:
                    m = v & 7
                    if m not in (4, 7):
                        self.traps_c64['EF mode %d' % m] += 1
                    self.cart_off = (m == 4)
                return
            if 0xDF00 <= a < 0xE000 and not self.in_glue():
                self.traps_c64['write $%04X at $%04X' % (a, self.c64.pc)] += 1
            super().io_write(a, v)

        def card_write(self, a, v):
            super().card_write(a, v)
            # mirror the card's reply into MAIN in C64 RAM (orig card: latch at $7Fxx; port card: MAIN)
            if engine == 'port':
                if a == MAIN:
                    self.ram[MAIN] = v
            elif (a & 0x7F00) == 0x7F00 and not (a & 0x8000) and a >= 0x2000:
                self.ram[MAIN] = v
    return EFSystem


if __name__ == '__main__':
    ui, engine, ver, think = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
    games = [[m.split('-') for m in g.split(',')] for g in sys.argv[5:]]
    orig_brom = open(CRT_DIR + 'TFCC_BROM_%s.bin' % ver, 'rb').read()
    test_brom = open(BUILD + 'TFCC_ENGINE_%s.bin' % ver, 'rb').read() if engine == 'port' else orig_brom
    test_crom = open(BUILD + 'TFCC_UI_1.3e_port.bin', 'rb').read() if ui == 'port' else None
    cls = make_system(ui, engine, ver)
    ok_all = True
    for g in games:
        name = ','.join('-'.join(m) for m in g)
        ra = Robot(orig_brom)
        rb = Robot(test_brom, crom_bytes=test_crom, system_cls=cls)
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
        traps = dict(getattr(rb.s, 'traps', {}) or {})
        traps.update(dict(getattr(rb.s, 'traps_c64', {}) or {}))
        ok = same and not traps and not err
        ok_all &= ok
        print('%s  ui=%s engine=%s %s: latch %d/%d %s; traps %s%s' % (
            'PASS' if ok else 'FAIL', ui, engine, name, len(la), len(lb), 'identical' if same else 'differ at #%s' % first,
            traps or 'none', ('; ERROR ' + err) if err else ''))
        if not same and first is not None:
            print('   orig:', ' '.join('%s%02X' % (d, v) for _, d, v in la[max(0, first - 4):first + 8]))
            print('   test:', ' '.join('%s%02X' % (d, v) for _, d, v in lb[max(0, first - 4):first + 8]))
        rb.png(BUILD + '../work/port_%s_%s_%s.png' % (ui, engine, name.replace(',', '_')))
    print('ALL PASS' if ok_all else 'SOME FAILED')
