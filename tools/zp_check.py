"""Zero-page facts for the single-CPU design, from the two-CPU simulation (original ROMs):
- every engine access to $0000/$0001 (the 6510's processor port on the C64), with PC
- engine ZP set, UI ZP set (outside IRQ), UI IRQ ZP set (incl. KERNAL IRQ code)
- static engine ZP operands (zp, zp,X, zp,Y, (zp),Y, (zp,X), abs < $100) from the code map
usage: zp_check.py <brom> <think> "moves" [...]   -> work/zp_<brom>.json
"""
import sys, os, json, collections, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from robot import Robot, CRT_DIR
from m65 import table
import reloc

ver, think = sys.argv[1], float(sys.argv[2])
games = [[m.split('-') for m in g.split(',')] for g in sys.argv[3:]]
eng = collections.Counter()
eng01 = collections.Counter()
ui = collections.Counter()
uiirq = collections.Counter()
for g in games:
    r = Robot(open(CRT_DIR + 'TFCC_BROM_%s.bin' % ver, 'rb').read())
    s = r.s
    st = {'irq': 0}
    cr, cw = s.card_read, s.card_write

    def crd(a):
        if a < 0x100:
            eng[a] += 1
            if a < 2:
                eng01[('r', a, s.card.pc)] += 1
        return cr(a)

    def cwr(a, v):
        if a < 0x100:
            eng[a] += 1
            if a < 2:
                eng01[('w', a, s.card.pc)] += 1
        cw(a, v)
    s.card.read, s.card.write = crd, cwr
    c64 = s.c64
    ur, uw, ui_int, ustep = s.c64_read, s.c64_write, c64.interrupt, c64.step

    def urd(a):
        if a < 0x100:
            (uiirq if st['irq'] else ui)[a] += 1
        return ur(a)

    def uwr(a, v):
        if a < 0x100:
            (uiirq if st['irq'] else ui)[a] += 1
        uw(a, v)

    def uint(vec, brk=False):
        if vec == 0xFFFE and not brk:
            st['irq'] += 1
        ui_int(vec, brk)

    def ustp():
        op = ur(c64.pc)
        x = ustep()
        if op == 0x40 and st['irq']:
            st['irq'] -= 1
        return x
    c64.read, c64.write, c64.interrupt, c64.step = urd, uwr, uint, ustp
    r.boot()
    r.play(g, think)

# static engine ZP operands
rom = open(CRT_DIR + 'TFCC_BROM_%s.bin' % ver, 'rb').read()
pk = {'3.6': ['taint_36.pkl', 'taint_36b.pkl'], '1.5': ['taint_15.pkl']}[ver]
W = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'work')
taints = [pickle.load(open(os.path.join(W, p), 'rb')) for p in pk]
out, code, bad, skipped, patches, review, pcs = reloc.build(rom, 0x40, taints)
static = collections.defaultdict(list)
for pc, (mn, mode, ln, op) in code.items():
    if op is None:
        continue
    if mode in ('zp', 'zpx', 'zpy'):
        static[op].append(pc)
    elif mode in ('izy', 'izx', 'izp'):
        static[op].append(pc)
        static[(op + 1) & 0xFF].append(pc)
    elif mode in ('abs', 'abx', 'aby') and op < 0x100 and mn not in ('JSR', 'JMP'):
        static[op].append(pc)
E, U, I = set(eng), set(ui), set(uiirq)
res = {
    'engine_dynamic': sorted(E), 'engine_static': sorted(static), 'ui_main': sorted(U), 'ui_irq': sorted(I),
    'engine_00_01': sorted('%s $%02X at $%04X x%d' % (k[0], k[1], k[2], n) for k, n in eng01.items()),
    'static_00_01': {('$%02X' % a): ['$%04X' % p for p in sorted(static.get(a, []))] for a in (0, 1, 2, 3)},
}
json.dump(res, open(os.path.join(W, 'zp_%s.json' % ver), 'w'), indent=1)
Es = E | set(static)
print('engine ZP: dynamic %d, static %d, union %d' % (len(E), len(static), len(Es)))
print('UI ZP: main %d, IRQ %d, union %d' % (len(U), len(I), len(U | I)))
print('engine accesses to $00/$01 in play:', res['engine_00_01'] or 'none')
print('static engine references to $00-$03:', res['static_00_01'])
print('overlap engine(union) & UI IRQ: %d bytes: %s' % (len(Es & I), ' '.join('$%02X' % a for a in sorted(Es & I))))
print('overlap engine(union) & UI all: %d bytes' % len(Es & (U | I)))
free = sorted(set(range(2, 256)) - Es - U - I)
print('ZP used by neither (in these runs): %d bytes: %s' % (len(free), ' '.join('$%02X' % a for a in free)))
