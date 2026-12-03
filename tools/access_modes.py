import sys, collections, pickle
here = '.'
OUTDIR = 'out'
sys.argv = ['x', OUTDIR, '3.6', '1', '0']
exec(open('run_play.py').read().split("x0, y0 = ptr_pos()")[0])
from m65 import table
tab = table(True)
acc = collections.Counter()        # (mode, region) -> count
ptr_sites = collections.Counter()  # pc of (zp),Y / (zp,X) accesses into RAM pages >= 2
ptr_pages = collections.defaultdict(set)
cur = {'pc': 0}
orig_read, orig_write = s.card_read, s.card_write
def region(a):
    return 'zp' if a < 0x100 else ('stack' if a < 0x200 else ('ram' if a < 0x2000 else None))
def note(a):
    r = region(a)
    if r is None: return
    pc = cur['pc']
    op = s.brom[pc & 0x7FFF] if pc & 0x8000 else s.cram[pc]
    mode = tab.get(op, ('?', '?', 0))[1]
    mn = tab.get(op, ('?', '?', 0))[0]
    if mn in ('PHA','PLA','PHP','PLP','JSR','RTS','RTI','PHX','PHY','PLX','PLY'): mode = 'stackop'
    if pc == s.card.pc and False: pass
    acc[(mode, r)] += 1
    if mode in ('izy', 'izx', 'izp') and r == 'ram':
        ptr_sites[pc] += 1; ptr_pages[pc].add(a >> 8)
def rd(a):
    v = orig_read(a)
    if a < 0x2000: note(a)
    return v
def wr(a, v):
    if a < 0x2000: note(a)
    orig_write(a, v)
s.card.read = rd; s.card.write = wr
orig_step = s.card.step
def st():
    cur['pc'] = s.card.pc
    return orig_step()
s.card.step = st
def topleft(sq):
    return 24 + 'abcdefgh'.index(sq[0]) * 32, 50 + (8 - int(sq[1])) * 25
for a, b in (('e2','e4'), ('d2','d4')):
    x, y = topleft(a); goto(x + 16, y + 12); set_joy(fire=True); frames(3)
    x, y = topleft(b); goto(x + 4, y + 3, fire=True, tol=2); set_joy(); frames(6)
    s.run(int(985248 * 6), profile=False)
tot = sum(acc.values())
print('engine RAM accesses by addressing mode (2 moves):')
for (m, r), n in sorted(acc.items(), key=lambda kv: -kv[1]):
    print('  %-8s %-6s %10d  %5.1f%%' % (m, r, n, 100 * n / tot))
print('pointer-based access sites into $0200-$1FFF: %d' % len(ptr_sites))
for pc, n in ptr_sites.most_common(40):
    print('   $%04X  %8d  pages %s' % (pc, n, ' '.join('%02X' % p for p in sorted(ptr_pages[pc]))))
