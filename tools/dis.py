import sys
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from m65 import disasm_one, table
f, base = sys.argv[1], int(sys.argv[2], 16)
rom = open(f,'rb').read()
cmos = sys.argv[3] == 'c'
tab = table(cmos)
mem = lambda a: rom[a - base] if base <= a < base + len(rom) else 0
for spec in sys.argv[4:]:
    s, n = spec.split(':'); pc = int(s, 16); n = int(n)
    print('---', s)
    for _ in range(n):
        mn, mode, ln, op, text = disasm_one(mem, pc, tab)
        print('  $%04X  %-9s %s' % (pc, ' '.join('%02X' % mem(pc+k) for k in range(ln)), text))
        pc += ln
