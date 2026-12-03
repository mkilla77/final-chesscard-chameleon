"""No-slot step 2 check: run the .crt and the no-slot .prg each until the loader calls the glue's START ($702A), then
compare what they set up: UI banks (EasyFlash image), engine RAM pages, engine image, zero-page swap blocks, the
glue page with its MMU tables, and the cartridge state.
usage: noslot_check.py <crt> <prg> <3.6|1.5>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chamsim import cham_system, load_crt, PHYS_SIZE

START = 0x702A


class AtStart(Exception):
    pass


def run_to_start(image):
    """Run until the loader calls START; stop before START's first instruction."""
    s = cham_system(image)
    s.reset()

    def stop(sysm):
        raise AtStart
    s.kernal_traps[START] = stop
    try:
        s.run(40000000)
    except AtStart:
        return s
    raise SystemExit('START not reached')


crt = open(sys.argv[1], 'rb').read()
prg = open(sys.argv[2], 'rb').read()
eng = sys.argv[3]
a = run_to_start(crt)
b = run_to_start(prg)
fl = load_crt(crt)
eb = {'3.6': 3, '1.5': 5}[eng]
CART = b.slot_ext[0x13]
BASE_A = a.ram[0x7FB8 + 2] << 16 | a.ram[0x7FB8 + 1] << 8      # engine base from MMU_E (slot 4) in each run
BASE_B = b.ram[0x7FB8 + 2] << 16 | b.ram[0x7FB8 + 1] << 8
ph = lambda s, off, n: bytes(s.phys[(off + i) % PHYS_SIZE] for i in range(n))
fails = []


def same(what, x, y):
    ok = x == y
    if not ok:
        diff = [i for i in range(min(len(x), len(y))) if x[i] != y[i]]
        what += ' (%d bytes differ, first at +$%04X)' % (len(diff), diff[0] if diff else 0)
        fails.append(what)
    print('  %s %s' % ('ok  ' if ok else 'FAIL', what))


print('engine base: crt run $%06X, prg run $%06X; prg cartridge image at $%06X' % (BASE_A, BASE_B, CART))
same('cartridge type EasyFlash in the prg run', bytes([b.cfg_crt]), bytes([0x20]))
for bank in (1, 2):
    for hi in (0, 1):
        o = bank * 0x4000 + hi * 0x2000
        same('UI bank %d %s' % (bank - 1, 'ROMH' if hi else 'ROML'), ph(b, CART + o, 0x2000), bytes(fl[o:o + 0x2000]))
same('bank 8 ROML: no valid settings record (all $FF)', ph(b, CART + 8 * 0x4000, 0x2000), bytes([0xFF]) * 0x2000)
same('engine RAM pages', ph(b, BASE_B, 0x2000), ph(a, BASE_A, 0x2000))
same('engine image $8000-$FFFF (= .crt banks %d-%d)' % (eb, eb + 1), ph(b, BASE_B + 0x2000, 0x8000),
     bytes(fl[eb * 0x4000:eb * 0x4000 + 0x8000]))
for k, name in ((0xA000, 'swap block zero page -> engine'), (0xB000, 'swap block zero page -> UI')):
    same(name, ph(b, BASE_B + k, 2541), ph(a, BASE_A + k, 2541))
same('glue page $7000-$7FFF incl. MMU tables', bytes(b.ram[0x7000 + i] for i in range(0x1000)),
     bytes(a.ram[0x7000 + i] for i in range(0x1000)))
same('UI view MMU slots 4-15', bytes(str(b.slot[4:16]), 'ascii'), bytes(str(a.slot[4:16]), 'ascii'))
print('traps: crt %s, prg %s' % (dict(a.traps) or 'none', dict(b.traps) or 'none'))
print('FAILED: %d' % len(fails) if fails else 'all checks passed')
if '-v' in sys.argv:
    ga = bytes(a.ram[0x7000 + i] for i in range(0x1000))
    gb = bytes(b.ram[0x7000 + i] for i in range(0x1000))
    d = [i for i in range(0x1000) if ga[i] != gb[i]]
    runs = []
    for i in d:
        if runs and i == runs[-1][1] + 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    for s0, e0 in runs:
        print('  $%04X-$%04X crt %s | prg %s' % (0x7000 + s0, 0x7000 + e0, ga[s0:e0 + 1][:16].hex(), gb[s0:e0 + 1][:16].hex()))
    print('  slots crt', ['%X' % v for v in a.slot])
    print('  slots prg', ['%X' % v for v in b.slot])
