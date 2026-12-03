"""Play several moves with the joystick robot; collect footprint and load data over the whole game."""
import sys, time, collections, pickle
here = __file__.replace('\\', '/').rsplit('/', 1)[0]
OUTDIR, BROM, THINK = sys.argv[1], sys.argv[2], float(sys.argv[3])
MOVES = [m.split('-') for m in sys.argv[4].split(',')]
sys.argv = ['x', OUTDIR, BROM, '1', '0']
exec(open(here + '/run_play.py').read().split("x0, y0 = ptr_pos()")[0])


def topleft(sq):
    col = 'abcdefgh'.index(sq[0])
    row = 8 - int(sq[1])
    return 24 + col * 32, 50 + row * 25


card_w, card_r, c64_w_all = collections.Counter(), collections.Counter(), collections.Counter()
c64_think_pcs = collections.Counter()
card_think_pcs = collections.Counter()
think_cycles = 0
min_s = [0xFF]
orig_step = s.card.step


def step_track():
    if s.card.s < min_s[0]:
        min_s[0] = s.card.s
    return orig_step()


s.card.step = step_track
s.c64_w.clear()
for i, (a, b) in enumerate(MOVES):
    x, y = topleft(a)
    goto(x + 16, y + 12)
    set_joy(fire=True)
    frames(3)
    x, y = topleft(b)
    goto(x + 4, y + 3, fire=True, tol=2)
    set_joy()
    frames(6)
    s.card_ram_w.clear(); s.card_ram_r.clear(); s.card_pcs.clear(); s.c64_pcs.clear()
    c0 = s.c64.cycles
    n0 = len(s.log)
    s.run(int(985248 * THINK), profile=True)
    think_cycles += s.c64.cycles - c0
    card_w.update(s.card_ram_w); card_r.update(s.card_ram_r)
    c64_think_pcs.update(s.c64_pcs); card_think_pcs.update(s.card_pcs)
    render_png(s, '%s/game_%d.png' % (OUTDIR, i + 1))
    print('move %d %s-%s: latch bytes %d, status polls %d' % (i + 1, a, b, len(s.log) - n0,
          sum(1 for _, d, v in s.log[n0:] if d == '>' and v == 0xFF)))
c64_w_all.update(s.c64_w)
pickle.dump({'card_w': dict(card_w), 'card_r': dict(card_r), 'c64_w': dict(c64_w_all), 'c64_think_pcs': dict(c64_think_pcs),
             'card_think_pcs': dict(card_think_pcs), 'think_cycles': think_cycles, 'min_s': min_s[0], 'log': s.log,
             'cram': bytes(s.cram), 'ram': bytes(s.ram), 'stats': dict(s.stats)}, open('%s/game_%s.pkl' % (OUTDIR, BROM), 'wb'))
print('min card S over game: $%02X' % min_s[0])
