"""No-slot study: how the UI (not the engine) uses $8000-$BFFF, by cartridge mode and $01 setting, during boot,
a move and the menus. Shows whether an MMU stand-in for the cartridge (slots 8/9 + the BASIC ROM slot) would see
the same memory as the EasyFlash does.
usage: cart_use.py <crt>"""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M

r = M.make(sys.argv[1])
s = r.s
cnt = collections.Counter()
pcs = collections.defaultdict(set)
MODE = {0: 'off', 1: 'ultimax', 2: '8K', 3: '16K'}
r0, w0 = s.cpu.read, s.cpu.write
phase = ['boot']


def classify(a, rw):
    if not 0x8000 <= a < 0xC000:
        return
    if s.slot[8] != 0x8000:                          # engine image mapped: engine view or bridge
        if s.ram[0x7F83] == 0:
            return                                   # engine code
        who = 'bridge'
    else:
        who = 'UI'
    lo, hi, ch = s.cfg()
    port = (s.port | (~s.port_dir & 7)) & 7
    key = (phase[0], who, MODE[s.ef_mode & 3], '$01=%d%d%d' % (bool(ch), bool(hi), bool(lo)),
           '$8000' if a < 0xA000 else '$A000', rw)
    cnt[key] += 1
    if len(pcs[key]) < 6:
        pcs[key].add(s.cpu.pc)


def rd(a):
    classify(a, 'R')
    return r0(a)


def wr(a, v):
    classify(a, 'W')
    w0(a, v)


s.cpu.read, s.cpu.write = rd, wr
r.boot(150)
phase[0] = 'move'
r.move('e2', 'e4')
s.run(985248 * 3)
phase[0] = 'menus'
for a in ['g200,43', 'F', 'w10', 'G200,102', 'w5', 'R', 'w40', 'g183,164', 'f', 'w30',      # save settings
          'g140,43', 'F', 'w20', 'R', 'w10', 'g60,43', 'F', 'w10', 'G60,86', 'w10', 'G140,86', 'w5', 'G140,94', 'w5',
          'R', 'w30']:
    M.act(r, a, 'cu', 0)
print('%-6s %-6s %-8s %-9s %-6s %s %10s  sample PCs' % ('phase', 'who', 'cart', 'CHAREN/HIRAM/LORAM', 'area', 'rw', 'count'))
for k in sorted(cnt):
    print('%-6s %-6s %-8s %-18s %-6s %s %10d  %s' % (k + (cnt[k], ' '.join('$%04X' % p for p in sorted(pcs[k])))))
print('traps', dict(s.traps) or 'none')
