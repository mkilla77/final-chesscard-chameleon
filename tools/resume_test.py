"""Load a game saved during the computer's turn (Load button), then OPTIONS > MOVE via the menu or the M key.
usage: resume_test.py <crt> <d64> menu|key|none [png prefix]   (none: no MOVE, see whether it carries on by itself)"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M
from vdrive import attach

AB = bytes.fromhex('5443434d30ff00010001342400200000000000')      # e2-e4 saved while the computer thought
r = M.make(sys.argv[1])
s = r.s
vd = attach(s, sys.argv[2])
how = sys.argv[3]
pfx = sys.argv[4] if len(sys.argv) > 4 else 'rs'
vd.disk.files[b'AB.GAM'] = (0x82, AB)
vd.disk.order.insert(0, b'AB.GAM')


def state(label):
    m = s.ram
    print('%-18s moves %d current %d $65=%02X clocks %s engine %d' % (label, m[0x38] | m[0x39] << 8,
          m[0x36] | m[0x37] << 8, m[0x65], ''.join('%X' % m[a] for a in range(0x4C, 0x60)), m[0x7F85]))


r.boot(150)
for a in ['g200,43', 'F', 'w10', 'G200,54', 'w5', 'R', 'w40', 'g213,135', 'f', 'w100', 'g40,88', 'f', 'w20',
          'g66,206', 'f', 'w200']:
    M.act(r, a, pfx, 0)
state('loaded')
r.frames(150)
state('  +3 s')
acts = {'menu': ['g45,43', 'F', 'w10', 'G45,70', 'w5', 'R', 'w10'], 'key': ['km'], 'none': []}[how]
for a in acts:
    M.act(r, a, pfx, 0)
for i in range(4):
    r.frames(150)
    state('  MOVE +%d s' % (3 * (i + 1)))
M.act(r, 'p1', pfx, 0)
