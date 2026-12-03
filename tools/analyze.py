"""Static + dynamic analysis of the card ROM using the co-sim profile of one search."""
import sys, pickle, collections
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
from m65 import table, disasm_one, CMOS_EXTRA, NMOS, cmos_nop_len

brom_path, pkl = sys.argv[1], sys.argv[2]
rom = open(brom_path, 'rb').read()
d = pickle.load(open(pkl, 'rb'))
cram = d['cram']
tab = table(True)


def mem(a):
    if a & 0x8000:
        return rom[a & 0x7FFF]
    if a < 0x2000:
        return cram[a]
    return 0xFF


pcs = d['card_pcs']
total = sum(pcs.values())
idle = sum(pcs.get(a, 0) for a in (0x8008, 0x800A, 0xFF7C, 0xFF7F))
print('card instructions in window: %d (idle loop %d, %.0f%%)' % (total, idle, 100 * idle / total))
ram_pcs = {a: n for a, n in pcs.items() if a < 0x8000}
print('instructions executed from card RAM: %d at %d PCs: %s' % (sum(ram_pcs.values()), len(ram_pcs),
      ' '.join('$%04X' % a for a in sorted(ram_pcs))))

# dynamic opcode mix
dyn = collections.Counter()
cmos_dyn = collections.Counter()
mode_dyn = collections.Counter()
low_abs = []
dec = 0
for a, n in pcs.items():
    op = mem(a)
    ent = tab.get(op)
    if ent is None:
        dyn['undef_%02X' % op] += n
        continue
    mn, mode, cyc = ent
    dyn[mn] += n
    mode_dyn[mode] += n
    if op in CMOS_EXTRA:
        cmos_dyn['%s %s' % (mn, mode)] += n
busy = total - idle
c_tot = sum(cmos_dyn.values())
print('65C02-only instructions executed: %d of %d busy (%.1f%%)' % (c_tot, busy, 100 * c_tot / max(busy, 1)))
for k, n in cmos_dyn.most_common():
    print('   %-10s %9d  %.2f%%' % (k, n, 100 * n / busy))
print('top mnemonics:', ', '.join('%s %.1f%%' % (k, 100 * v / total) for k, v in dyn.most_common(14)))

# static: recursive descent from vectors, command table, and every executed PC
starts = set(a for a in pcs if a >= 0x8000)
starts |= {0xFF4A, 0xFDC3}
code = {}
stack = sorted(starts)
calls = set()
while stack:
    pc = stack.pop()
    while 0x8000 <= pc <= 0xFFFF and pc not in code:
        op = mem(pc)
        mn, mode, ln, opnd, text = disasm_one(mem, pc, tab)
        if mn == '???':
            break
        code[pc] = (op, mn, mode, ln, opnd)
        if mode == 'rel':
            stack.append(opnd)
        if mn in ('JSR',):
            stack.append(opnd)
            calls.add(opnd)
        if mn == 'JMP' and mode == 'abs':
            pc = opnd
            continue
        if mn in ('RTS', 'RTI', 'BRA', 'BRK') or (mn == 'JMP'):
            break
        pc += ln
code_bytes = set()
for a, (op, mn, mode, ln, opnd) in code.items():
    code_bytes.update(range(a, a + ln))
print('static code reached: %d instructions, %d bytes of 32768 (%.0f%%); executed in this search: %d instr' %
      (len(code), len(code_bytes), 100 * len(code_bytes) / 32768, len([a for a in pcs if a >= 0x8000])))
# where is code? 1KB map
line = ''
for k in range(32):
    n = len([b for b in code_bytes if 0x8000 + k * 1024 <= b < 0x8000 + (k + 1) * 1024])
    line += ' %X' % min(15, n * 16 // 1024) if True else ''
print('code density per KB ($8000..$FFFF, 0-F):' + line)

cmos_static = collections.Counter()
abs_low = collections.Counter()
ind_jmp = []
for a, (op, mn, mode, ln, opnd) in code.items():
    if op in CMOS_EXTRA:
        cmos_static['%s %s' % (mn, mode)] += 1
    if mode in ('abs', 'abx', 'aby') and opnd is not None and opnd < 0x2000 and mn not in ('JSR', 'JMP'):
        abs_low['ZP-area' if opnd < 0x100 else ('stack' if opnd < 0x200 else 'RAM $0200-$1FFF')] += 1
    if mode in ('ind', 'iax'):
        ind_jmp.append('$%04X %s' % (a, disasm_one(mem, a, tab)[4]))
print('65C02-only instructions in reached code: %d' % sum(cmos_static.values()))
print('   ' + ', '.join('%s %d' % kv for kv in cmos_static.most_common()))
print('absolute-mode operands pointing into card RAM:', dict(abs_low))
print('indirect jumps:', ind_jmp)
sed = [a for a, v in code.items() if v[1] == 'SED']
print('SED (decimal mode) at:', ' '.join('$%04X' % a for a in sed))
tsx = [a for a, v in code.items() if v[1] == 'TSX']
print('TSX at:', ' '.join('$%04X' % a for a in tsx))


def ranges(addrs, gap=0):
    r = []
    for a in sorted(addrs):
        if r and a <= r[-1][1] + 1 + gap:
            r[-1][1] = a
        else:
            r.append([a, a])
    return r


w, r = d['card_ram_w'], d['card_ram_r']
used = set(w) | set(r)
print('card RAM touched while thinking: %d bytes (written %d)' % (len(used), len(w)))
print('   zero page: %d bytes, stack page: %d, $0200-$1FFF: %d' % (len([a for a in used if a < 0x100]),
      len([a for a in used if 0x100 <= a < 0x200]), len([a for a in used if a >= 0x200])))
print('   ranges (gap<=8):', ' '.join('$%04X-$%04X' % tuple(x) for x in ranges(used, 8)))
print('   min S:', '$%02X' % d['min_s'])
