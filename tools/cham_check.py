"""Facts the Chameleon (MMU) plan depends on, measured on the C64 side during play:
- VIC bank and screen/bitmap addresses
- what the UI's IRQ handler touches (memory ranges, zero-page bytes, stack depth)
- the UI's own stack depth
- every C64 RAM access by the UI in $4000-$5FFF and $8000-$FFFF (the areas the engine context would remap)
"""
import sys, collections
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
from robot import Robot, CRT_DIR

ver, think = sys.argv[1], float(sys.argv[2])
moves = [m.split('-') for m in sys.argv[3].split(',')]
r = Robot(open(CRT_DIR + 'TFCC_BROM_%s.bin' % ver, 'rb').read())
s = r.s
c64 = s.c64
state = {'irq': 0, 'irq_entries': 0, 'min_s': 0xFF, 'irq_min_s': 0xFF}
irq_mem = collections.Counter()
ui_hi = collections.Counter()
irq_pcs = collections.Counter()
orig_read, orig_write, orig_int, orig_step = s.c64_read, s.c64_write, c64.interrupt, c64.step


def note(a, w):
    if state['irq']:
        irq_mem[(a, w)] += 1
    if 0x4000 <= a < 0x6000 or a >= 0x8000:
        ui_hi[(a >> 8, w, bool(state['irq']))] += 1


def rd(a):
    v = orig_read(a)
    note(a, 'r')
    return v


def wr(a, v):
    note(a, 'w')
    orig_write(a, v)


def intr(vec, brk=False):
    if vec == 0xFFFE and not brk:
        state['irq'] += 1
        state['irq_entries'] += 1
    orig_int(vec, brk)


def step():
    if state['irq']:
        irq_pcs[c64.pc] += 1
        state['irq_min_s'] = min(state['irq_min_s'], c64.s)
    else:
        state['min_s'] = min(state['min_s'], c64.s)
    op = orig_read(c64.pc)
    r_ = orig_step()
    if op == 0x40 and state['irq']:
        state['irq'] -= 1
    return r_


c64.read, c64.write, c64.interrupt, c64.step = rd, wr, intr, step
r.boot()
r.play(moves, think)
pra = (s.cia2.pra | ~s.cia2.ddra) & 3
bank = (3 - pra) * 0x4000
d018 = s.vic[0x18]
print('VIC bank $%04X, screen $%04X, bitmap $%04X, $D011=%02X $D016=%02X' % (
    bank, bank + (d018 >> 4) * 0x400, bank + (0x2000 if d018 & 8 else 0), s.vic[0x11], s.vic[0x16]))
sp = [s.ram[bank + (d018 >> 4) * 0x400 + 0x3F8 + i] for i in range(8)]
print('sprite pointers:', ' '.join('$%04X' % (bank + p * 64) for p in sp))
print('IRQ entries %d; UI min S outside IRQ $%02X, inside IRQ $%02X' % (state['irq_entries'], state['min_s'], state['irq_min_s']))


def ranges(addrs, gap=0):
    out = []
    for a in sorted(addrs):
        if out and a <= out[-1][1] + 1 + gap:
            out[-1][1] = a
        else:
            out.append([a, a])
    return out


io = [a for a, w in irq_mem if 0xD000 <= a < 0xE000]
ram = [a for a, w in irq_mem if not 0xD000 <= a < 0xE000]
zp = sorted({a for a in ram if a < 0x100})
print('IRQ handler zero page:', ' '.join('$%02X' % a for a in zp))
print('IRQ handler RAM/ROM (gap 8):', ' '.join('$%04X-$%04X' % tuple(x) for x in ranges([a for a in ram if a >= 0x100], 8)))
print('IRQ handler I/O:', ' '.join('$%04X-$%04X' % tuple(x) for x in ranges(io, 0)))
print('IRQ code pages:', ' '.join('$%02Xxx' % p for p in sorted({pc >> 8 for pc in irq_pcs})))
print('UI accesses in $4000-$5FFF / $8000-$FFFF (page, r/w, in IRQ): count')
for (pg, w, inirq), n in sorted(ui_hi.items()):
    if 0x40 <= pg < 0x60 or (pg >= 0x80 and not (0xD0 <= pg < 0xE0)):
        print('   $%02Xxx %s %s %d' % (pg, w, 'IRQ' if inirq else '   ', n))
