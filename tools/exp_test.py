"""DISK > LOAD EXPANSION in the simulation: the message box, Continue, then a move and the computer's answer.
usage: exp_test.py <crt> [png prefix]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M

r = M.make(sys.argv[1])
s = r.s
pfx = sys.argv[2] if len(sys.argv) > 2 else 'ex'
r.boot(150)
for a in ['g200,43', 'F', 'w10', 'G200,86', 'w5', 'R', 'w60', 'p1', 'g183,164', 'f', 'w40', 'p2']:
    M.act(r, a, pfx, 0)
glue = bytes(s.ram[0x7000 + i] for i in range(16))
print('glue $7000:', glue.hex(' '))
r.move('e2', 'e4')
for i in range(8):
    r.frames(50)
print('after e2-e4 + 8 s: moves %d, engine state %d, traps %s' % (s.ram[0x38] | s.ram[0x39] << 8, s.ram[0x7F85],
                                                                 dict(s.traps) or 'none'))
M.act(r, 'p3', pfx, 0)
