"""LOAD A GAME in the simulation with the virtual drive: read dir, pick an entry, Load; then show the board and what
the UI sent the card while loading.  usage: load_game.py <crt> <d64> <entry row 0..> [png prefix]"""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M
from vdrive import attach

r = M.make(sys.argv[1])
s = r.s
vd = attach(s, sys.argv[2])
for spec in filter(None, os.environ.get('ADD', '').split(';')):    # ADD="path=NAME.GAM;..." -> put at the top
    path, name = spec.rsplit('=', 1)
    vd.disk.files[name.encode()] = (0x82, open(path, 'rb').read())
    vd.disk.order.insert(0, name.encode())
row = int(sys.argv[3])
pfx = sys.argv[4] if len(sys.argv) > 4 else 'lg'
cmds = collections.Counter()
seq = []
HOOKS = {0xFE41: 'cmd2', 0xFE86: 'cmd3', 0xFE37: 'cmd1', 0xFF2D: 'cmd26'}
for a, n in HOOKS.items():
    s.kernal_traps[a] = (lambda n: lambda sysm: cmds.update([n]) if sysm.slot[8] != 0x8000 else None)(n)
calls = []
if os.environ.get('TRACE'):
    for a in (0x0100, 0x0111):
        s.kernal_traps[a] = (lambda a: lambda sysm: calls.append((a, sysm.cpu.a, sysm.ram[0x36], sysm.ram[0x37],
            sysm.ram[0x100 + ((sysm.cpu.s + 1) & 0xFF)] | sysm.ram[0x100 + ((sysm.cpu.s + 2) & 0xFF)] << 8)) if trace_on[0] else None)(a)
trace_on = [False]
r.boot(150)
for a in ['g200,43', 'F', 'w10', 'G200,54', 'w5', 'R', 'w40', 'g213,135', 'f', 'w100']:
    M.act(r, a, pfx, 0)
s.log.clear()
trace_on[0] = True
for a in ['g40,%d' % (88 + 8 * row), 'f', 'w20', 'p1', 'g' + os.environ.get('BTN', '66,206'), 'f', 'w300', 'p2']:
    M.act(r, a, pfx, 0)
for a in filter(None, os.environ.get('AFTER', '').split(';')):     # extra robot actions, e.g. AFTER="g323,133;f;w30;p3"
    M.act(r, a, pfx, 0)
ui = [v for c, d, v in s.log if d == '>']
polls = sum(1 for v in ui if v in (0xFF, 0xFE, 0xFD))
print('UI -> card while loading: %d bytes (%d status/tick bytes); first non-poll bytes: %s' % (
    len(ui), polls, ' '.join('%02X' % v for v in ui if v not in (0xFF, 0xFE, 0xFD))[:300]))
print('block/start commands:', dict(cmds) or 'none')
print('drive:', [e for e in vd.log if e[0] in ('OPEN', 'CLOSE')][-4:])
print('$0200-$0202 =', ' '.join('%02X' % s.ram[0x200 + i] for i in range(3)))
print('$36-$39 =', ' '.join('%02X' % s.ram[0x36 + i] for i in range(4)), ' $5D00:', ' '.join('%02X' % s.ram[0x5D00 + i] for i in range(18)))
if calls:
    print('$0100-$012F:', ' '.join('%02X' % s.ram[0x100 + i] for i in range(0x30)))
    for c in calls:
        print('  JSR $%04X A=%02X  $36/37=%02X %02X  from $%04X' % (c[0], c[1], c[2], c[3], c[4] - 2))
print('engine state %d, view %d, traps %s' % (s.ram[0x7F85], s.ram[0x7F83], dict(s.traps) or 'none'))
