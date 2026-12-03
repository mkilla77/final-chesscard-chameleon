"""DISK > LOAD OPENING BOOK in the simulation (original two-CPU card or the port), then play e2-e4 and see whether the
book lookup runs (the UI's book code is copied to $1700) and how fast the computer answers.
usage: book_test.py orig|<crt> <d64> [entry row] [png prefix]"""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M
from robot import Robot, CRT_DIR
from vdrive import attach, VDrive, D64, ENTRIES

target, d64 = sys.argv[1], sys.argv[2]
row = int(sys.argv[3]) if len(sys.argv) > 3 else 0
pfx = sys.argv[4] if len(sys.argv) > 4 else 'bk'
ORIG = target == 'orig'
if ORIG:
    r = Robot(open(CRT_DIR + 'TFCC_BROM_3.6.bin', 'rb').read())
    s = r.s
    s.cpu = s.c64
    vd = VDrive(s, D64(open(d64, 'rb').read()))
    for addr, name in ENTRIES.items():
        s.kernal_traps[addr] = getattr(vd, name)
else:
    r = M.make(target)
    s = r.s
    vd = attach(s, d64)
hits = collections.Counter()


def hook(name):
    def f(sysm):
        hits[name] += 1
    return f


s.kernal_traps[0x1700] = hook('book lookup ($1700)')
s.kernal_traps[0x1721] = hook('book search ($1721)')


def png(name):
    path = os.path.join(M.ROOT, 'work', '%s_%s.png' % (pfx, name))
    if ORIG:
        r.png(path)
    else:
        M.act(r, 'p' + name, pfx, 0)


def run(acts):
    for a in acts:
        M.act(r, a, pfx, 0)


def state(label):
    m = s.ram
    print('%-22s moves %d  $06=%02X  $8000=%s  hits %s' % (label, m[0x38] | m[0x39] << 8, m[6],
          "%02X%02X" % (m[0x8000], m[0x8001]), dict(hits)))


r.boot(150)
state('booted')
run(['g200,43', 'F', 'w10', 'G200,78', 'w5', 'R', 'w40', 'g213,135', 'f', 'w100', 'g40,%d' % (88 + 8 * row), 'f',
     'w20'])
png('1')
run(['g66,206', 'f'])
for i in range(12):                                      # big files: give the load time
    r.frames(100)
    if any(e[0] == 'CLOSE' and e[2] != b'$' for e in vd.log):
        break
r.frames(100)
png('2')
print('drive:', ' '.join(str(e) for e in vd.log if e[0] in ('OPEN', 'CLOSE')))
state('book loaded')
s.log.clear()
r.move('e2', 'e4')
for i in range(8):
    r.frames(50)
    state('  e2-e4 +%d s' % (i + 1))
png('3')
