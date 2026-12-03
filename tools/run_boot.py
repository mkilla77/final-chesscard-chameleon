import sys, time
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
from cosim import System, load_crom, render_png

from paths import ROMS as O
OUT = sys.argv[1]
brom = sys.argv[2] if len(sys.argv) > 2 else '3.6'
secs = float(sys.argv[3]) if len(sys.argv) > 3 else 2.0
s = System(load_crom(O + 'TFCC_CROM_1.3e.bin'), open(O + 'TFCC_BROM_%s.bin' % brom, 'rb').read())


def trap_fail(sysm):                     # KERNAL OPEN/LOAD etc: "device not present"
    c = sysm.c64
    sysm.stats['kernal_trap_%04X' % c.pc] += 1
    c.a = 5
    c.p |= 1
    lo = c.pull(); hi = c.pull()
    c.pc = ((hi << 8) | lo) + 1 & 0xFFFF


for v in (0xFFC0, 0xFFD5, 0xFFD8, 0xFFC6, 0xFFC9):
    s.kernal_traps[v] = trap_fail
s.reset()
t0 = time.time()
step = 0.5
done = 0.0
while done < secs:
    s.run(int(985248 * step))
    done += step
    render_png(s, OUT + '/boot_%04.1f.png' % done)
print('sim %.1fs emulated in %.1fs real' % (secs, time.time() - t0))
print('stats', dict(s.stats))
print('C64 PC $%04X  card PC $%04X' % (s.c64.pc, s.card.pc))
print('cart bank %d off %s locked %s' % (s.cart_bank, s.cart_off, s.cart_locked))
log = s.log
print('latch log: %d bytes' % len(log))
line = []
for cyc, d, v in log[:400]:
    line.append('%s%02X' % (d, v))
print(' '.join(line))
print('card hot:', ' '.join('$%04X:%d' % kv for kv in s.card_pcs.most_common(8)))
print('c64 hot:', ' '.join('$%04X:%d' % kv for kv in s.c64_pcs.most_common(8)))
import pickle
pickle.dump({'log': log, 'card_pcs': dict(s.card_pcs), 'c64_pcs': dict(s.c64_pcs), 'card_ram_w': dict(s.card_ram_w),
             'card_ram_r': dict(s.card_ram_r), 'c64_w': dict(s.c64_w), 'cram': bytes(s.cram), 'ram': bytes(s.ram)},
            open(OUT + '/boot_%s.pkl' % brom, 'wb'))
