"""SAVE GAME while the computer is thinking, then LOAD it back (Replay), on the original two-CPU card or the port.
Reports after each step whether the clocks run and whether the computer made its move.
usage: think_save.py orig|<crt> <d64> [png prefix]     env THINK=frames to wait after e2-e4 before opening the menu, THEN=d2-d4 a move after saving"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M
from robot import Robot, CRT_DIR
from vdrive import attach, VDrive, D64, ENTRIES

target, d64 = sys.argv[1], sys.argv[2]
pfx = sys.argv[3] if len(sys.argv) > 3 else 'ts'
ORIG = target == 'orig'


def new_system():
    if ORIG:
        r = Robot(open(CRT_DIR + 'TFCC_BROM_3.6.bin', 'rb').read())
        s = r.s
        s.cpu = s.c64                                   # what vdrive calls the C64's CPU
        vd = VDrive(s, D64(open(d64, 'rb').read()))
        for addr, name in ENTRIES.items():
            s.kernal_traps[addr] = getattr(vd, name)
    else:
        r = M.make(target)
        vd = attach(r.s, d64)
    return r, vd


def png(r, name):
    path = os.path.join(M.ROOT, 'work', '%s_%s.png' % (pfx, name))
    if ORIG:
        r.png(path)
    else:
        M.act(r, 'p' + name, pfx, 0)
    print('png', path)


def state(r, label):
    s = r.s
    m = s.ram
    clocks = ''.join('%X' % m[a] for a in range(0x4C, 0x60))
    extra = '' if ORIG else '  engine state %d view %d' % (m[0x7F85], m[0x7F83])
    print('%-26s moves %d  current %d  clocks %s%s' % (label, m[0x38] | m[0x39] << 8, m[0x36] | m[0x37] << 8,
                                                         clocks, extra))


def run(r, acts):
    for a in acts:
        if a[0] == 'p':
            png(r, a[1:])
        else:
            M.act(r, a, pfx, 0)


# ---- 1: save while thinking
r, vd = new_system()
r.boot(150)
r.move('e2', 'e4')
r.frames(int(os.environ.get('THINK', '25')))
state(r, 'thinking, before menu')
run(r, ['g200,43', 'F', 'w10', 'G200,62', 'w5', 'R', 'w40'])
state(r, 'save dialog open')
run(r, ['g100,184', 'f', 'w20', 'ka', 'w10', 'kb', 'w10', 'kreturn', 'w20', 'g66,206', 'f', 'w150'])
state(r, 'after Save')
for i in range(4):
    r.frames(150)
    state(r, '  +%d s' % (3 * (i + 1)))
if os.environ.get('M'):                                  # OPTIONS > MOVE by its key
    run(r, ['km'])
    for i in range(3):
        r.frames(150)
        state(r, '  after M +%d s' % (3 * (i + 1)))
if os.environ.get('THEN'):                               # then a player's move, e.g. THEN=d2-d4
    a, b = os.environ['THEN'].split('-')
    r.move(a, b)
    for i in range(4):
        r.frames(150)
        state(r, '  after %s +%d s' % (os.environ['THEN'], 3 * (i + 1)))
png(r, 'saved')
saved = [n for n in vd.disk.files if n.startswith(b'AB')]
print('drive:', ' '.join(str(e) for e in vd.log if e[0] in ('OPEN', 'CLOSE')))
if not saved:
    sys.exit('no file saved')
data = vd.disk.files[saved[0]][1]
print('saved', saved[0], len(data), 'bytes:', data.hex())

# ---- 2: load it (Replay) in a fresh machine
r, vd = new_system()
vd.disk.files[b'AB.GAM'] = (0x82, data)
vd.disk.order.insert(0, b'AB.GAM')
r.boot(150)
run(r, ['g200,43', 'F', 'w10', 'G200,54', 'w5', 'R', 'w40', 'g213,135', 'f', 'w100', 'g40,88', 'f', 'w20',
        'g141,206', 'f', 'w200'])
state(r, 'after Replay')
for i in range(4):
    r.frames(150)
    state(r, '  +%d s' % (3 * (i + 1)))
print('$65 = %02X' % r.s.ram[0x65])
if os.environ.get('M'):
    run(r, ['km'])
    for i in range(3):
        r.frames(150)
        state(r, '  after M +%d s' % (3 * (i + 1)))
png(r, 'loaded')
