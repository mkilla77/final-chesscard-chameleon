"""Reset (the Chameleon's red button) while the port runs: the EasyFlash restarts in Ultimax mode, the CPU and CIAs
reset, the MMU slots and the VIC keep their state. Then the port must start again and play.
usage: reset_test.py <crt> <when: idle|think>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M
from cosim import CIA

r = M.make(sys.argv[1])
s = r.s
r.boot(150)
if sys.argv[2] == 'think':
    r.move('e2', 'e4')
    s.run(985248)                               # one second into the engine's search
print('before reset: view %d, engine state %d, slot 4 %06X, slot 8 %06X, slot 6 %06X' % (
    s.ram[0x7F83], s.ram[0x7F85], s.slot[4], s.slot[8], s.slot[6]))
s.port_dir = 0
s.ef_mode, s.ef_bank = 5, 0
s.cia1, s.cia2 = CIA('cia1a'), CIA('cia2')
s.cpu.nmi_pending = False
s.cpu.reset()
r.boot(150)
print('after reset: view %d, engine state %d, slots 4/5/6/8 %06X %06X %06X %06X, MMU_U slot 4 = %02X%02X%02X' % (
    s.ram[0x7F83], s.ram[0x7F85], s.slot[4], s.slot[5], s.slot[6], s.slot[8],
    s.ram[0x7F93], s.ram[0x7F92], s.ram[0x7F91]))
s.log.clear()
r.move('d2', 'd4')
s.run(985248 * 6)
replies = [v for c, d, v in s.log if d == '<']
print('card traffic after a move: %d bytes, engine state %d' % (len(s.log), s.ram[0x7F85]))
r.png(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'work', 'reset_%s.png' % sys.argv[2]))
ok = len(s.log) > 100 and not s.traps
print('traps', dict(s.traps) or 'none')
print('PASS' if ok else 'FAIL')
