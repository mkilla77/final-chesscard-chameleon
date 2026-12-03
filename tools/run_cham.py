"""Boot the Chameleon port (.crt) in the single-CPU simulation and play moves with the joystick robot.
usage: run_cham.py <crt> <think secs> "e2-e4,d2-d4" [boot frames]"""
import sys, os, time, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm6502 import assemble
from chamsim import ChamSystem, cham_system, make_bridge_watch
from robot import Robot
from cosim import render_png

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
crt = open(sys.argv[1], 'rb').read()
think = float(sys.argv[2])
moves = [m.split('-') for m in sys.argv[3].split(',')] if len(sys.argv) > 3 and sys.argv[3] else []
boot_frames = int(sys.argv[4]) if len(sys.argv) > 4 else 150
hold_one = len(sys.argv) > 5 and sys.argv[5] == 'hold1'
GLUE = os.environ.get('GLUE', 'glue_v1.asm')          # glue source the .crt was built from (symbols)
segs, gsym = assemble(open(os.path.join(ROOT, 'src', GLUE), encoding='utf-8').read())
gsym = {k.upper(): v for k, v in gsym.items()}
blist = []
src = open(os.path.join(ROOT, 'src', GLUE), encoding='utf-8').read()
in_list = False
for line in src.splitlines():
    if line.strip().startswith('bz_list:'):
        in_list = True
        continue
    if in_list:
        s = line.split(';')[0].strip()
        if not s.startswith('.byte'):
            break
        blist += [int(x.strip().replace('$', ''), 16) for x in s[5:].split(',') if x.strip() not in ('0',)]
if not blist:
    blist = list(range(2, 256))          # full zero-page swap in the bridge
W = os.path.join(ROOT, 'work')
r = Robot(b'', system_cls=lambda crom, brom, **k: cham_system(crt, gsym, blist))
s = r.s
make_bridge_watch(s, gsym, blist)
t0 = time.time()
if hold_one:
    s.keys.add((7, 0))              # "1" held at power-on: card ROM 1.5
    r.frames(20)
    s.keys.discard((7, 0))
r.frames(boot_frames)
print('boot: %.1f s real; switches %d, bridged IRQs %d; EF bank %d mode %d; traffic %d bytes' % (
    time.time() - t0, s.ram[gsym['STAT_SW']], s.ram[gsym['STAT_IRQ']], s.ef_bank, s.ef_mode, len(s.log)))
render_png(s, os.path.join(W, os.environ.get('OUT', 'cham') + '_boot.png'))
print('first traffic:', ' '.join('%s%02X' % (d, v) for _, d, v in s.log[:24]))
print('traps:', dict(s.traps) or 'none')
if moves:
    r.joy(right=True, down=True); r.frames(20); r.joy(); r.frames(5)
    for i, (a, b) in enumerate(moves):
        n0 = len(s.log)
        lat0 = len(s.irq_lat)
        st0 = dict(s.stats)
        sw0, ir0, nm0 = s.ram[gsym['STAT_SW']], s.ram[gsym['STAT_IRQ']], s.ram[gsym['STAT_NMI']]
        r.move(a, b)
        t1 = time.time()
        s.run(int(985248 * think))
        render_png(s, os.path.join(W, os.environ.get('OUT', 'cham') + '_move%d.png' % (i + 1)))
        lat = s.irq_lat[lat0:]
        slow = [x for x in lat if x > 2000]
        print('move %d %s-%s: %.1f s real; traffic %d bytes; IRQ latency avg %.0f max %d cycles; traps %s' % (
            i + 1, a, b, time.time() - t1, len(s.log) - n0, sum(lat) / max(1, len(lat)), max(lat or [0]),
            dict(s.traps) or 'none'))
        d = {k: s.stats[k] - st0.get(k, 0) for k in ('engine_view_cycles', 'engine_view_instr', 'bridge_cycles')}
        tot = 985248 * think
        print('   IRQs %d, waited > 2000 cycles: %d (%s)' % (len(lat), len(slow), ' '.join(str(x) for x in slow[:8])))
        srt = sorted(lat) or [0]
        print('   IRQ latency in raster lines: median %.1f, 95%% %.1f, 99%% %.1f; over 4 lines: %d (%.1f%%)' % (
            srt[len(srt) // 2] / 63, srt[len(srt) * 95 // 100] / 63, srt[len(srt) * 99 // 100] / 63,
            sum(1 for x in lat if x > 4 * 63), 100 * sum(1 for x in lat if x > 4 * 63) / max(1, len(lat))))
        print('   engine view %.0f%% of time (%d instr), bridge %.0f%%; switches +%d, bridged IRQs +%d, timer slices +%d; state %d' % (
            100 * d['engine_view_cycles'] / tot, d['engine_view_instr'], 100 * d['bridge_cycles'] / tot,
            (s.ram[gsym['STAT_SW']] - sw0) & 255, (s.ram[gsym['STAT_IRQ']] - ir0) & 255, (s.ram[gsym['STAT_NMI']] - nm0) & 255,
            s.ram[gsym['E_STATE']]))
print('engine state %d, view %d' % (s.ram[gsym['E_STATE']], s.ram[gsym['VIEW']]))
