"""Boot, then play 1.e4 with a joystick robot on port 1 (or mouse-free), and watch the card think."""
import sys, time, collections, pickle
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
from cosim import System, load_crom, render_png

from paths import ROMS as O
OUT = sys.argv[1]
brom = sys.argv[2] if len(sys.argv) > 2 else '3.6'
port = int(sys.argv[3]) if len(sys.argv) > 3 else 1
think_secs = float(sys.argv[4]) if len(sys.argv) > 4 else 8.0
s = System(load_crom(O + 'TFCC_CROM_1.3e.bin'), open(O + 'TFCC_BROM_%s.bin' % brom, 'rb').read())


def trap_fail(sysm):
    c = sysm.c64
    sysm.stats['kernal_trap_%04X' % c.pc] += 1
    c.a = 5
    c.p |= 1
    lo = c.pull(); hi = c.pull()
    c.pc = ((hi << 8) | lo) + 1 & 0xFFFF


for v in (0xFFC0, 0xFFD5, 0xFFD8, 0xFFC6, 0xFFC9):
    s.kernal_traps[v] = trap_fail
s.reset()
FRAME = 19656


def frames(n, profile=False):
    s.run(FRAME * n, profile=profile)


def sprites():
    v = s.vic
    out = []
    for i in range(8):
        if v[0x15] >> i & 1:
            x = v[2 * i] | ((v[0x10] >> i & 1) << 8)
            out.append((i, x, v[2 * i + 1]))
    return out


frames(110)
print('sprites after boot:', sprites())


def set_joy(up=False, down=False, left=False, right=False, fire=False):
    v = 0xFF
    if up: v &= ~1
    if down: v &= ~2
    if left: v &= ~4
    if right: v &= ~8
    if fire: v &= ~16
    if port == 1:
        s.joy1 = v
    else:
        s.joy2 = v


# probe: which sprite moves with the joystick?
before = sprites()
set_joy(right=True, down=True)
frames(25)
set_joy()
frames(5)
after = sprites()
print('after right+down:', after)
moved = [a for a, b in zip(after, before) if a != b]
print('moved:', moved)
if not moved:
    render_png(s, OUT + '/play_nomove.png')
    sys.exit('pointer did not move')
ptr = moved[0][0]


def ptr_pos():
    sp = {i: (x, y) for i, x, y in sprites()}
    if ptr in sp:
        return sp[ptr]
    for i in range(4):          # pointer or carried piece (sprites 0-3)
        if i in sp:
            return sp[i]
    for _ in range(50):         # pointer hides when idle: nudge the joystick
        set_joy(left=True)
        frames(1)
        set_joy()
        frames(1)
        sp = {i: (x, y) for i, x, y in sprites()}
        for i in range(4):
            if i in sp:
                return sp[i]
    print('no pointer sprite; sprites:', sprites())
    return None


# board: 8 columns of 32 px from screen x=0, 8 rows of 25 px from y=0; sprite coords: x+24, y+50 (hotspot guessed)
def goto(tx, ty, tol=3, limit=400, fire=False):
    for _ in range(limit):
        x, y = ptr_pos()
        dx, dy = tx - x, ty - y
        if abs(dx) <= tol and abs(dy) <= tol:
            set_joy(fire=fire)
            frames(2)
            return True
        set_joy(left=dx < -tol, right=dx > tol, up=dy < -tol, down=dy > tol, fire=fire)
        frames(1)
    set_joy(fire=fire)
    return False


def click():
    set_joy(fire=True)
    frames(4)
    set_joy()
    frames(6)


HOT = (0, 0)   # hotspot offset (sprite pos of pointer tip relative to screen px + border)


def square(file, rank):
    col = 'abcdefgh'.index(file)
    row = 8 - rank
    return 24 + col * 32 + 16 + HOT[0], 50 + row * 25 + 12 + HOT[1]


x0, y0 = ptr_pos()
print('pointer sprite', ptr, 'at', (x0, y0))
ok1 = goto(*square('e', 2)); print('at e2', ok1, ptr_pos())
set_joy(fire=True); frames(3)
render_png(s, OUT + '/play_e2.png')
ok2 = goto(*square('e', 4), fire=True, tol=6); print('dragged to e4', ok2, ptr_pos())
set_joy(); frames(6)
render_png(s, OUT + '/play_e4.png')
n0 = len(s.log)
c0 = s.card.cycles
s.card_ram_w.clear(); s.card_ram_r.clear(); s.card_pcs.clear()
t0 = time.time()
mins = [0xFF]
orig_step = s.card.step


def step_track():
    if s.card.s < mins[0]:
        mins[0] = s.card.s
    return orig_step()


s.card.step = step_track
op_counts = collections.Counter()
s.run(int(985248 * think_secs), profile=True)
print('thinking window: %.1f s emulated, %.1f s real; card cycles %d' % (think_secs, time.time() - t0, s.card.cycles - c0))
print('latch after move:', ' '.join('%s%02X' % (d, v) for _, d, v in s.log[n0:n0 + 300]))
print('min card S during window: $%02X' % mins[0])
render_png(s, OUT + '/play_after.png')
pickle.dump({'log': s.log, 'card_pcs': dict(s.card_pcs), 'card_ram_w': dict(s.card_ram_w), 'card_ram_r': dict(s.card_ram_r),
             'c64_pcs': dict(s.c64_pcs), 'c64_w': dict(s.c64_w), 'cram': bytes(s.cram), 'ram': bytes(s.ram), 'min_s': mins[0],
             'ptr': ptr}, open(OUT + '/play_%s.pkl' % brom, 'wb'))
