"""Trace a DISK menu action in the Chameleon simulation: card commands the UI sends (bytes written to the mailbox),
block commands (address/length), the glue's engine state, and whether the UI comes back (pointer still moves).
usage: disk_trace.py <crt> <load|save|loadset> [png prefix]"""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M
from vdrive import attach

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
r = M.make(sys.argv[1])
s = r.s
what = sys.argv[2]
pfx = sys.argv[3] if len(sys.argv) > 3 else 'dt'
HOOKS = {0xFE41: 'cmd2 addr', 0xFE48: 'cmd2 len-1', 0xFE86: 'cmd3 addr', 0xFE8D: 'cmd3 len-1', 0xFE37: 'cmd1 addr',
         0xFF2D: 'cmd26 halt'}
ev = []
for a, n in HOOKS.items():
    def mk(n):
        return lambda sysm: ev.append((sysm.cycles, n, sysm.cpu.x | sysm.cpu.y << 8)) if sysm.slot[8] != 0x8000 else None
    s.kernal_traps[a] = mk(n)
vd = attach(s, os.environ['DISK']) if os.environ.get('DISK') else None     # env DISK=x.d64: virtual 1541 as drive 8
r.boot(150)
s.log.clear()
item = {'load': 54, 'save': 62}[what]
for a in ['g200,43', 'F', 'w10', 'G200,%d' % item, 'w5', 'R', 'w40', 'p1', 'g213,135', 'f', 'w100', 'p2']:
    M.act(r, a, pfx, 0)
print('UI -> card bytes after the dialog opened:', ' '.join('%s%02X' % (d, v) for c, d, v in s.log[:80]))
for c, n, v in ev:
    print('  %10d  %-11s $%04X' % (c, n, v))
print('engine state %d (0 run, 1 idle, 2 wait byte, 3 halted, 4 table), view %d, pc $%04X' % (
    s.ram[0x7F85], s.ram[0x7F83], s.cpu.pc))
try:
    p0 = r.ptr()
    r.joy(right=True); r.frames(20); r.joy()
    print('pointer moves: %s -> %s' % (p0, r.ptr()))
except RuntimeError as e:
    print('pointer: %s (UI not running its interrupt?)' % e)
if vd:
    print('drive:', ' '.join(str(e) for e in vd.log[:40]), '...' if len(vd.log) > 40 else '')
    print('drive status:', vd.status)
print('kernal traps hit:', {k: v for k, v in s.stats.items() if k.startswith('kernal_trap')})
print('traps', dict(s.traps) or 'none')
