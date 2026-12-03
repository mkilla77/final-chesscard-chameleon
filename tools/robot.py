"""Joystick robot for the co-simulation: boot the ChessCard UI and play moves by drag and drop (port 1)."""
from cosim import System, load_crom, render_png

FRAME = 19656
from paths import ROMS as CRT_DIR      # roms/ (see paths.py)


def trap_fail(sysm):
    """KERNAL OPEN/LOAD/etc. via the jump table: report 'device not present'."""
    c = sysm.c64
    sysm.stats['kernal_trap_%04X' % c.pc] += 1
    c.a = 5
    c.p |= 1
    lo = c.pull()
    hi = c.pull()
    c.pc = ((hi << 8) | lo) + 1 & 0xFFFF


class Robot:
    def __init__(self, brom_bytes, crom_bytes=None, system_cls=System, **kw):
        crom = crom_bytes or load_crom(CRT_DIR + 'TFCC_CROM_1.3e.bin')
        self.s = system_cls(crom, brom_bytes, **kw)
        for v in (0xFFC0, 0xFFD5, 0xFFD8, 0xFFC6, 0xFFC9):
            self.s.kernal_traps[v] = trap_fail
        self.s.reset()

    def frames(self, n, profile=False):
        self.s.run(FRAME * n, profile=profile)

    def sprites(self):
        v = self.s.vic
        return {i: (v[2 * i] | ((v[0x10] >> i & 1) << 8), v[2 * i + 1]) for i in range(8) if v[0x15] >> i & 1}

    def joy(self, up=False, down=False, left=False, right=False, fire=False):
        v = 0xFF
        if up: v &= ~1
        if down: v &= ~2
        if left: v &= ~4
        if right: v &= ~8
        if fire: v &= ~16
        self.s.joy1 = v

    def ptr(self):
        for _ in range(60):
            sp = self.sprites()
            for i in range(4):
                if i in sp:
                    return sp[i]
            self.joy(left=True)
            self.frames(1)
            self.joy()
            self.frames(1)
        raise RuntimeError('pointer not found')

    def goto(self, tx, ty, tol=3, fire=False, limit=500):
        for _ in range(limit):
            x, y = self.ptr()
            dx, dy = tx - x, ty - y
            if abs(dx) <= tol and abs(dy) <= tol:
                self.joy(fire=fire)
                self.frames(2)
                return True
            self.joy(left=dx < -tol, right=dx > tol, up=dy < -tol, down=dy > tol, fire=fire)
            self.frames(1)
        self.joy(fire=fire)
        return False

    @staticmethod
    def topleft(sq):
        return 24 + 'abcdefgh'.index(sq[0]) * 32, 50 + (8 - int(sq[1])) * 25

    def boot(self, frames=110):
        self.frames(frames)
        self.joy(right=True, down=True)
        self.frames(20)
        self.joy()
        self.frames(5)

    def move(self, a, b):
        x, y = self.topleft(a)
        self.goto(x + 16, y + 12)
        self.joy(fire=True)
        self.frames(3)
        x, y = self.topleft(b)
        self.goto(x + 4, y + 3, fire=True, tol=2)
        self.joy()
        self.frames(6)

    def play(self, moves, think_secs, on_think=None):
        for a, b in moves:
            self.move(a, b)
            self.s.run(int(985248 * think_secs), profile=False)
            if on_think:
                on_think(self)

    def png(self, path):
        render_png(self.s, path)
