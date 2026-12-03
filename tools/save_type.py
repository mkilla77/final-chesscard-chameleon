"""SAVE A GAME in the simulation with the virtual drive: open the dialog, type a name, press Save; report the drive
traffic and whether the file was written.  usage: save_type.py <crt> <d64> [png prefix]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M
from vdrive import attach

r = M.make(sys.argv[1])
s = r.s
vd = attach(s, sys.argv[2])
pfx = sys.argv[3] if len(sys.argv) > 3 else 'st'
r.boot(150)
r.move('e2', 'e4')
s.run(985248 * 6)
for a in ['g200,43', 'F', 'w10', 'G200,62', 'w5', 'R', 'w40', 'p1']:
    M.act(r, a, pfx, 0)
for a in ['g100,184', 'f', 'w20']:                   # click into the name field
    M.act(r, a, pfx, 0)
for ch in 'ab':
    M.act(r, 'k' + ch, pfx, 0)
    r.frames(10)
M.act(r, 'kreturn', pfx, 0)
r.frames(20)
M.act(r, 'p2', pfx, 0)
before = set(vd.disk.files)
for a in ['g66,206', 'f', 'w150', 'p3']:              # Save button
    M.act(r, a, pfx, 0)
new = set(vd.disk.files) - before
print('drive:', ' '.join(str(e) for e in vd.log if e[0] in ('OPEN', 'CLOSE', 'CMD')))
for n in new:
    print('new file', n, len(vd.disk.files[n][1]), 'bytes:', vd.disk.files[n][1][:24].hex())
print('engine state %d, view %d, pc $%04X, traps %s' % (s.ram[0x7F85], s.ram[0x7F83], s.cpu.pc, dict(s.traps) or 'none'))
