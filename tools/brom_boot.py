"""Run the card ROM from RESET in a simulated card (8K RAM, latch at $7Fxx) and report what it does."""
import sys, collections
sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0])
from m65 import CPU, disasm_one, table

rom = open(sys.argv[1], 'rb').read()
assert len(rom) == 0x8000
ram = bytearray(0x2000)
latch_in = [None]          # byte from C64 (sublatch)
latch_out = []             # bytes to C64 (mainlatch)
writes = collections.Counter()
reads = collections.Counter()
other = collections.Counter()


def rd(a):
    if a & 0x8000:
        return rom[a & 0x7FFF]
    if a < 0x2000:
        reads[a] += 1
        return ram[a]
    if (a & 0x7F00) == 0x7F00:
        other['latch_read'] += 1
        v = latch_in[0]
        return 0 if v is None else v
    other['open_read_%04X' % (a & 0xFF00)] += 1
    return 0xFF


def wr(a, v):
    if a < 0x2000:
        writes[a] += 1
        ram[a] = v
    elif (a & 0x7F00) == 0x7F00:
        latch_out.append(v)
        other['latch_write'] += 1
    else:
        other['open_write_%04X' % (a & 0xFF00)] += 1


cpu = CPU(rd, wr, cmos=True)
cpu.reset()
tab = table(True)
mem = lambda a: rd(a) if a >= 0x2000 else ram[a]
print('vectors: NMI=$%04X RESET=$%04X IRQ=$%04X' % (cpu.rd16(0xFFFA), cpu.rd16(0xFFFC), cpu.rd16(0xFFFE)))
seen = collections.Counter()
order = []
for i in range(int(sys.argv[2]) if len(sys.argv) > 2 else 3_000_000):
    pc = cpu.pc
    if pc not in seen:
        order.append(pc)
    seen[pc] += 1
    cpu.step()
print('instructions: %d, cycles %d, distinct PCs %d' % (i + 1, cpu.cycles, len(seen)))
print('final PC $%04X  S=$%02X' % (cpu.pc, cpu.s))
hot = seen.most_common(12)
print('hottest PCs:', ' '.join('$%04X:%d' % h for h in hot))
print('latch out bytes:', latch_out[:40])
print('other accesses:', dict(other))
used = sorted(writes)
print('RAM written: %d bytes; ranges:' % len(used))
rngs = []
for a in used:
    if rngs and a == rngs[-1][1] + 1:
        rngs[-1][1] = a
    else:
        rngs.append([a, a])
print('  ' + ' '.join('$%04X-$%04X' % (s, e) for s, e in rngs[:60]))


def dis(start, n):
    pc = start
    for _ in range(n):
        mn, mode, ln, opnd, text = disasm_one(mem, pc, tab)
        print('  $%04X  %-9s %s' % (pc, ' '.join('%02X' % mem(pc + k) for k in range(ln)), text))
        pc = (pc + ln) & 0xFFFF


print('--- RESET code')
dis(cpu.rd16(0xFFFC), 40)
print('--- NMI vector target')
dis(cpu.rd16(0xFFFA), 6)
print('--- idle loop region')
dis(hot[0][0] - 8, 14)
