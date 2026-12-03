"""Zero page the UI's interrupt code can touch: measured over games (two-CPU simulation, original ROMs) plus a
static walk from every instruction seen in interrupt context (UI ROM banks, the UI's RAM copies, KERNAL).
The bridge in src/glue_v1.asm must swap all of these.
usage: irq_zp.py <think> "game1" ["game2" ...]   -> prints the list as .byte lines
"""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from robot import Robot, CRT_DIR
from paths import KERNAL
from m65 import table, disasm_one

think = float(sys.argv[1])
games = [[m.split('-') for m in g.split(',')] for g in sys.argv[2:]]
tab = table(False)
dyn = collections.Counter()
irq_pcs = set()                       # (pc, bank or None)
ram_img = None
crom = None
for ver in ('3.6', '1.5'):
    for g in games:
        r = Robot(open(CRT_DIR + 'TFCC_BROM_%s.bin' % ver, 'rb').read())
        s = r.s
        c64 = s.c64
        st = {'irq': 0}
        ur, uw, ui_int, ustep = s.c64_read, s.c64_write, c64.interrupt, c64.step

        def urd(a, s=s, st=st, ur=ur):
            if a < 0x100 and st['irq']:
                dyn[a] += 1
            return ur(a)

        def uwr(a, v, s=s, st=st, uw=uw):
            if a < 0x100 and st['irq']:
                dyn[a] += 1
            uw(a, v)

        def uint(vec, brk=False, st=st, ui_int=ui_int):
            if vec == 0xFFFE and not brk:
                st['irq'] += 1
            ui_int(vec, brk)

        def ustp(s=s, st=st, ur=ur, ustep=ustep, c64=c64):
            pc = c64.pc
            if st['irq']:
                bank = s.cart_bank if 0x8000 <= pc < 0xC000 and not s.cart_off else None
                irq_pcs.add((pc, bank))
            op = ur(pc)
            x = ustep()
            if op == 0x40 and st['irq']:
                st['irq'] -= 1
            return x
        c64.read, c64.write, c64.interrupt, c64.step = urd, uwr, uint, ustp
        r.boot()
        r.play(g, think)
        ram_img = bytes(s.ram)
        crom = s.crom
        print('%s %s: IRQ code instructions so far %d, zero page %d' % (
            ver, ','.join('-'.join(m) for m in g), len(irq_pcs), len(dyn)), file=sys.stderr)

kernal = open(KERNAL, 'rb').read()


def mem_for(bank):
    def m(a):
        if 0x8000 <= a < 0xC000 and bank is not None:
            return crom[bank * 0x4000 + (a & 0x3FFF)]
        if a >= 0xE000:
            return kernal[a - 0xE000]
        return ram_img[a]
    return m


static = collections.defaultdict(set)
seen = set()
stack = list(irq_pcs)
# targets of the UI's message dispatch (self-modified JMP at $62B5, table at $615D, 2 bytes per code)
for code in range(1, 16):
    w = ram_img[0x615D + 2 * code] | ram_img[0x615E + 2 * code] << 8
    if 0x0200 <= w < 0xD000:
        stack.append((w, None if not 0x8000 <= w < 0xC000 else 0))
        stack.append((w, None if not 0x8000 <= w < 0xC000 else 1))
while stack:
    pc, bank = stack.pop()
    while (pc, bank) not in seen and len(seen) < 60000:
        if 0xD000 <= pc < 0xE000:
            break
        seen.add((pc, bank))
        m = mem_for(bank)
        mn, mode, ln, op, text = disasm_one(m, pc, tab)
        if mn == '???':
            break
        if op is not None:
            if mode == 'zp':
                static[op].add(pc)
            elif mode in ('zpx', 'zpy') or (mode in ('abx', 'aby') and op < 0x100):
                for k in range(16):                       # indexed zero-page arrays: assume up to 16 entries
                    static[(op + k) & 0xFF].add(pc)
            elif mode in ('izx', 'izy'):
                static[op].add(pc)
                static[(op + 1) & 0xFF].add(pc)
            elif mode == 'abs' and op < 0x100 and mn not in ('JSR', 'JMP'):
                static[op].add(pc)
        nb = bank
        if mode == 'rel':
            stack.append((op, bank if 0x8000 <= op < 0xC000 else None))
        if mn == 'JSR' and op is not None:
            stack.append((op, bank if 0x8000 <= op < 0xC000 else None))
        if mn == 'JMP' and mode == 'abs':
            pc = op
            bank = bank if 0x8000 <= op < 0xC000 else None
            continue
        if mn in ('RTS', 'RTI', 'JMP', 'BRK'):
            break
        pc += ln
        if not 0x8000 <= pc < 0xC000:
            bank = None
both = (set(dyn) | set(static)) - {0, 1}
print('measured %d, static %d, union %d bytes' % (len(set(dyn) - {0, 1}), len(set(static) - {0, 1}), len(both)), file=sys.stderr)
srt = sorted(both)
for i in range(0, len(srt), 16):
    print('        .byte ' + ','.join('$%02X' % a for a in srt[i:i + 16]))
