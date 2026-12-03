"""Which RAM the UI writes during a DISK menu action (virtual drive attached): writes by UI code (not the glue page's
own code, not the engine) into the pages it shares with the glue and the engine ($7000-$7FFF, $0100-$01FF).
usage: ram_watch.py <crt> <d64> <load|save>"""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M
from vdrive import attach

r = M.make(sys.argv[1])
s = r.s
vd = attach(s, sys.argv[2])
r.boot(150)
w0 = s.cpu.write
hits = collections.Counter()
pages = collections.Counter()
on = [False]


def wr(a, v):
    pc = s.cpu.pc
    if on[0] and s.slot[8] == 0x8000 and not 0x7000 <= pc < 0x8000:
        if 0x7000 <= a < 0x8000:
            hits['$%04X by $%04X' % (a & 0xFFF0, pc)] += 1
        pages[a >> 8] += 1
    w0(a, v)


s.cpu.write = wr
item = {'load': 54, 'save': 62}[sys.argv[3]]
for a in ['g200,43', 'F', 'w10', 'G200,%d' % item, 'w5', 'R', 'w40']:
    M.act(r, a, 'rw', 0)
on[0] = True
for a in ['g213,135', 'f', 'w100']:
    M.act(r, a, 'rw', 0)
on[0] = False
print('UI writes into the glue page $7000-$7FFF during read dir:')
for k, n in sorted(hits.items())[:40]:
    print('  ', k, n)
print('pages written (high byte: count):', ' '.join('%02X:%d' % (p, n) for p, n in sorted(pages.items())))
print('traps', dict(s.traps) or 'none')
