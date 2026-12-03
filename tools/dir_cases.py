"""LOAD A GAME > read dir with unusual drive answers: an empty disk, and no disk ("74,DRIVE NOT READY": every open fails).
usage: dir_cases.py <crt> <empty|nodisk>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M
import vdrive

case = sys.argv[2]
blank = bytearray(174848)
o = vdrive.ts_offset(18, 0)
blank[o:o + 2] = b'\x12\x01'
blank[o + 0x90:o + 0xA0] = b'EMPTY'.ljust(16, b'\xa0')
blank[o + 0xA2:o + 0xA4] = b'00'
path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'work', '_blank.d64')
open(path, 'wb').write(blank)
r = M.make(sys.argv[1])
s = r.s
vd = vdrive.attach(s, path)
if case == 'nodisk':
    def nodisk_open(ch, name):
        vd.log.append(('OPEN', ch, name))
        if ch != 15:
            vd.chan[ch] = {'mode': 'x'}
            vd.status = b'74,DRIVE NOT READY,00,00\r'
    vd.open = nodisk_open
r.boot(150)
for a in ['g200,43', 'F', 'w10', 'G200,54', 'w5', 'R', 'w40', 'g213,135', 'f', 'w150', 'p%s' % case]:
    M.act(r, a, 'dc', 0)
print('drive:', vd.log)
print('pc $%04X, BRK vector $%02X%02X, traps %s' % (s.cpu.pc, s.ram[0x317], s.ram[0x316], dict(s.traps) or 'none'))
try:
    p0 = r.ptr(); r.joy(right=True); r.frames(20); r.joy()
    print('pointer moves: %s -> %s' % (p0, r.ptr()))
except RuntimeError as e:
    print('UI stopped:', e)
