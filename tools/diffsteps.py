"""Find the first C64 instruction boundary (cycle count after a step) where the port UI and the original differ.
usage: diffsteps.py <ui> <engine> <brom> <c64 cycles>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify_port import make_system, BUILD
from robot import Robot, CRT_DIR
ui, engine, ver, n = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
orig = open(CRT_DIR + 'TFCC_BROM_%s.bin' % ver, 'rb').read()
crom = open(BUILD + 'TFCC_UI_1.3e_port.bin', 'rb').read() if ui == 'port' else None
brom = open(BUILD + 'TFCC_ENGINE_%s.bin' % ver, 'rb').read() if engine == 'port' else orig
ra = Robot(orig)
rb = Robot(brom, crom_bytes=crom, system_cls=make_system(ui, engine, ver))
seqs = []
for r in (ra, rb):
    c = r.s.c64
    st = c.step
    out = []
    def wrap(st=st, c=c, out=out):
        pc = c.pc
        x = st()
        if not out or out[-1][0] != c.cycles:
            out.append((c.cycles, pc))
        return x
    c.step = wrap
    r.s.run(n, profile=False)
    seqs.append(out)
a, b = seqs
i = next((k for k, (x, y) in enumerate(zip(a, b)) if x[0] != y[0]), None)
print('boundaries orig %d, test %d; first difference at #%s' % (len(a), len(b), i))
if i is not None:
    for k in range(max(0, i - 8), i + 4):
        print('  orig %-16s test %s' % ('%d @$%04X' % a[k] if k < len(a) else '-', '%d @$%04X' % b[k] if k < len(b) else '-'))
