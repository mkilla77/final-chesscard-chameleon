"""Co-simulation: C64 (6510, CROM cartridge, KERNAL) + Final ChessCard (65SC02, BROM) linked by two latches.

Hardware as in Denise/MAME:
  C64 $DE00 write: bit0 bank, bit1 cart off (EXROM=GAME=1), bit7 lock.  $DF00 read = mainlatch, write = sublatch.
  Card: RAM $0000-$1FFF, $7Fxx read = sublatch (clears card NMI), write = mainlatch (asserts C64 NMI), ROM $8000-$FFFF.
C64 I/O is stubbed: raster counter, CIA timers + TOD, keyboard/joystick inputs, SID pots.
"""
import collections, struct, sys, zlib
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
from m65 import CPU

from paths import KERNAL, BASIC, CHARGEN     # stock C64 ROMs, see paths.py
PAL_CYCLES_LINE, PAL_LINES = 63, 312
CARD_RATIO = 5_000_000 / 985_248


class CIA:
    def __init__(self, name):
        self.name = name
        self.ta = self.tb = 0xFFFF
        self.la = self.lb = 0xFFFF
        self.cra = self.crb = 0
        self.icr_mask = 0
        self.icr = 0
        self.pra = self.prb = 0xFF
        self.ddra = self.ddrb = 0
        self.tod = [0, 0, 0, 1]   # tenths, sec, min, hr (BCD), running
        self.tod_latch = None
        self.tod_acc = 0

    def tick(self, n):
        fired = False
        if self.cra & 1:
            self.ta -= n
            if self.ta < 0:
                self.icr |= 1
                self.ta = self.la if not (self.cra & 8) else self.la
                if self.cra & 8:
                    self.cra &= ~1
                fired = True
        if self.crb & 1 and not (self.crb & 0x40):
            self.tb -= n
            if self.tb < 0:
                self.icr |= 2
                self.tb = self.lb
                if self.crb & 8:
                    self.crb &= ~1
        self.tod_acc += n
        while self.tod_acc >= 98525:          # 1/10 s at PAL
            self.tod_acc -= 98525
            self._tod_step()
        return bool(self.icr & self.icr_mask & 0x1F)

    def _tod_step(self):
        def bcd_inc(v, lim):
            v = ((v >> 4) * 10 + (v & 15)) + 1
            return (0 if v >= lim else v), v >= lim
        t = self.tod
        t[0] = (t[0] + 1) % 10
        if t[0] == 0:
            s, c = bcd_inc(t[1], 60)
            t[1] = (s // 10) << 4 | s % 10
            if c:
                m, c = bcd_inc(t[2], 60)
                t[2] = (m // 10) << 4 | m % 10
                if c:
                    h = t[3] & 0x1F
                    h = ((h >> 4) * 10 + (h & 15)) % 12 + 1
                    t[3] = (t[3] & 0x80) | ((h // 10) << 4 | h % 10)

    def read(self, r, inputs=0xFF):
        r &= 15
        if r == 0:
            return (self.pra | ~self.ddra) & 0xFF & (inputs if self.name == 'cia1a' else 0xFF)
        if r == 4: return max(self.ta, 0) & 0xFF
        if r == 5: return max(self.ta, 0) >> 8 & 0xFF
        if r == 6: return max(self.tb, 0) & 0xFF
        if r == 7: return max(self.tb, 0) >> 8 & 0xFF
        if r == 8:
            v = (self.tod_latch or self.tod)[0]
            self.tod_latch = None
            return v
        if r == 9: return (self.tod_latch or self.tod)[1]
        if r == 10: return (self.tod_latch or self.tod)[2]
        if r == 11:
            self.tod_latch = list(self.tod)
            return self.tod[3]
        if r == 13:
            v = self.icr
            if v & self.icr_mask & 0x1F:
                v |= 0x80
            self.icr = 0
            return v
        if r == 14: return self.cra
        if r == 15: return self.crb
        if r == 2: return self.ddra
        if r == 3: return self.ddrb
        return 0xFF

    def write(self, r, v):
        r &= 15
        if r == 0: self.pra = v
        elif r == 1: self.prb = v
        elif r == 2: self.ddra = v
        elif r == 3: self.ddrb = v
        elif r == 4: self.la = (self.la & 0xFF00) | v
        elif r == 5:
            self.la = (self.la & 0xFF) | v << 8
            if not self.cra & 1: self.ta = self.la
        elif r == 6: self.lb = (self.lb & 0xFF00) | v
        elif r == 7:
            self.lb = (self.lb & 0xFF) | v << 8
            if not self.crb & 1: self.tb = self.lb
        elif r == 8: self.tod[0] = v & 15
        elif r == 9: self.tod[1] = v & 0x7F
        elif r == 10: self.tod[2] = v & 0x7F
        elif r == 11: self.tod[3] = v & 0x9F
        elif r == 13:
            if v & 0x80: self.icr_mask |= v & 0x1F
            else: self.icr_mask &= ~v & 0x1F
        elif r == 14:
            if v & 0x10: self.ta = self.la
            self.cra = v & 0xEF
        elif r == 15:
            if v & 0x10: self.tb = self.lb
            self.crb = v & 0xEF


class System:
    def __init__(self, crom, brom, log=True):
        self.crom = crom
        self.brom = brom
        self.kernal = open(KERNAL, 'rb').read()
        self.basic = open(BASIC, 'rb').read()
        self.char = open(CHARGEN, 'rb').read()
        self.ram = bytearray(0x10000)
        self.color = bytearray(0x400)
        self.vic = bytearray(0x40)
        self.sid = bytearray(0x20)
        self.cia1 = CIA('cia1a')
        self.cia2 = CIA('cia2')
        self.cart_bank = 0
        self.cart_off = False
        self.cart_locked = False
        self.cram = bytearray(0x2000)          # card RAM
        self.main_latch = 0                    # card -> C64
        self.main_pending = False
        self.sub_latch = 0                     # C64 -> card
        self.sub_pending = False
        self.joy1 = 0xFF                       # $DC01 lines (port 1)
        self.joy2 = 0xFF                       # $DC00 lines (port 2)
        self.keys = set()                      # (col,row) pressed
        self.log = []                          # (c64cycle, dir, byte)
        self.c64 = CPU(self.c64_read, self.c64_write, cmos=False)
        self.card = CPU(self.card_read, self.card_write, cmos=True)
        self.stats = collections.Counter()
        self.c64_pcs = collections.Counter()
        self.card_pcs = collections.Counter()
        self.card_ram_w = collections.Counter()
        self.card_ram_r = collections.Counter()
        self.c64_w = collections.Counter()
        self.raster_irq_line = 0
        self.vic_irq = False
        self.kernal_traps = {}
        self.ram[0] = 0x2F
        self.ram[1] = 0x37

    # ---------------- C64 memory
    def cfg(self):
        p = self.ram[1] | (~self.ram[0] & 0x07)   # inputs float high
        lo, hi, ch = p & 1, p & 2, p & 4
        game = exrom = not (not self.cart_off)    # 16K mode when cart on: GAME=0 EXROM=0
        cart = not self.cart_off
        return lo, hi, ch, cart

    def c64_read(self, a):
        if a >= 0xA000 or 0x8000 <= a < 0xA000 or 0xD000 <= a < 0xE000:
            lo, hi, ch, cart = self.cfg()
            if 0x8000 <= a < 0xA000:
                if cart and lo and hi:
                    return self.crom[(self.cart_bank << 14) | (a & 0x3FFF)]
                return self.ram[a]
            if 0xA000 <= a < 0xC000:
                if cart and hi:
                    return self.crom[(self.cart_bank << 14) | (a & 0x3FFF)]
                if not cart and lo and hi:
                    return self.basic[a - 0xA000]
                return self.ram[a]
            if 0xD000 <= a < 0xE000:
                if (lo or hi):
                    if ch:
                        return self.io_read(a)
                    return self.char[a - 0xD000]
                return self.ram[a]
            if a >= 0xE000:
                if hi:
                    return self.kernal[a - 0xE000]
                return self.ram[a]
        return self.ram[a]

    def c64_write(self, a, v):
        if 0xD000 <= a < 0xE000:
            lo, hi, ch, cart = self.cfg()
            if (lo or hi) and ch:
                self.io_write(a, v)
                return
        self.ram[a] = v
        self.c64_w[a] += 1

    def raster(self):
        return (self.c64.cycles // PAL_CYCLES_LINE) % PAL_LINES

    def io_read(self, a):
        if a < 0xD400:
            r = a & 0x3F
            if r == 0x12: return self.raster() & 0xFF
            if r == 0x11: return (self.vic[0x11] & 0x7F) | (0x80 if self.raster() > 255 else 0)
            if r == 0x19: return self.vic[0x19] | (0x80 if self.vic[0x19] & self.vic[0x1A] & 0x0F else 0) | 0x70
            return self.vic[r]
        if a < 0xD800:
            r = a & 0x1F
            if r == 0x19 or r == 0x1A: return 0xFF if r == 0x19 else 0xFF
            if r == 0x1B: return (self.c64.cycles * 1103515245 >> 16) & 0xFF
            return 0
        if a < 0xDC00:
            return self.color[a - 0xD800] | 0xF0
        if a < 0xDD00:
            r = a & 15
            if r == 0:
                return self.cia1.read(0) & self.joy2
            if r == 1:
                sel = self.cia1.pra | ~self.cia1.ddra
                v = 0xFF
                for (col, row) in self.keys:
                    if not (sel >> col) & 1:
                        v &= ~(1 << row)
                return v & self.joy1
            return self.cia1.read(r)
        if a < 0xDE00:
            r = a & 15
            if r == 0:
                return (self.cia2.pra | ~self.cia2.ddra) & 0x3F | 0xC0   # serial lines released
            return self.cia2.read(r)
        if a < 0xDF00:
            self.stats['c64_io1_read'] += 1
            return 0xFF
        # IO2: latch from card
        self.stats['c64_latch_read'] += 1
        self.main_pending = False
        return self.main_latch

    def io_write(self, a, v):
        if a < 0xD400:
            r = a & 0x3F
            if r == 0x19:
                self.vic[0x19] &= ~v & 0x0F
                return
            self.vic[r] = v
            if r == 0x12: self.raster_irq_line = (self.raster_irq_line & 0x100) | v
            if r == 0x11: self.raster_irq_line = (self.raster_irq_line & 0xFF) | ((v & 0x80) << 1)
            return
        if a < 0xD800:
            self.sid[a & 0x1F] = v
            return
        if a < 0xDC00:
            self.color[a - 0xD800] = v & 15
            return
        if a < 0xDD00:
            self.cia1.write(a, v)
            return
        if a < 0xDE00:
            self.cia2.write(a, v)
            return
        if a < 0xDF00:
            self.stats['c64_de_write'] += 1
            if not self.cart_locked:
                self.cart_bank = v & 1
                self.cart_off = bool(v & 2)
                self.cart_locked = bool(v & 0x80)
            return
        self.stats['c64_latch_write'] += 1
        self.log.append((self.c64.cycles, '>', v))
        self.sub_latch = v
        self.sub_pending = True
        self.card.nmi_pending = True

    # ---------------- card memory
    def card_read(self, a):
        if a & 0x8000:
            return self.brom[a & 0x7FFF]
        if a < 0x2000:
            self.card_ram_r[a] += 1
            return self.cram[a]
        if (a & 0x7F00) == 0x7F00:
            self.sub_pending = False
            return self.sub_latch
        return 0xFF

    def card_write(self, a, v):
        if a < 0x2000:
            self.cram[a] = v
            self.card_ram_w[a] += 1
        elif (a & 0x7F00) == 0x7F00:
            self.log.append((self.c64.cycles, '<', v))
            self.main_latch = v
            if not self.main_pending:
                self.c64.nmi_pending = True
            self.main_pending = True

    # ---------------- run
    def reset(self):
        self.c64.reset()
        self.card.reset()

    def run(self, c64_cycles, profile=True):
        end = self.c64.cycles + c64_cycles
        c64, card = self.c64, self.card
        last_raster_line = -1
        while c64.cycles < end:
            pc = c64.pc
            if profile:
                self.c64_pcs[pc] += 1
            if pc in self.kernal_traps:
                self.kernal_traps[pc](self)
            before = c64.cycles
            c64.step()
            n = c64.cycles - before
            irq = self.cia1.tick(n)
            if self.cia2.tick(n):
                if not getattr(self, '_cia2_nmi', False):
                    c64.nmi_pending = True
                self._cia2_nmi = True
            else:
                self._cia2_nmi = False
            line = self.raster()
            if line != last_raster_line:
                if line == self.raster_irq_line:
                    self.vic[0x19] |= 1
                last_raster_line = line
            self.vic_irq = bool(self.vic[0x19] & self.vic[0x1A] & 0x0F)
            c64.irq_line = irq or self.vic_irq
            target = c64.cycles * CARD_RATIO
            while card.cycles < target:
                if profile:
                    self.card_pcs[card.pc] += 1
                card.step()


def load_crom(path):
    d = open(path, 'rb').read()
    if d[:16] == b'C64 CARTRIDGE   ':
        off, out = 0x40, bytearray(0x8000)
        while off < len(d):
            bank, addr, size = struct.unpack('>HHH', d[off + 10:off + 16])
            out[bank * 0x4000:bank * 0x4000 + size] = d[off + 16:off + 16 + size]
            off += 16 + size
        return bytes(out)
    return d


# ---------------- screen render (for checking what the UI shows)
def render_png(sysm, path):
    vic, ram = sysm.vic, sysm.ram
    bank = (3 - (sysm.cia2.pra | ~sysm.cia2.ddra) & 3) * 0x4000
    d018 = vic[0x18]
    scr = bank + ((d018 >> 4) & 15) * 0x400
    bmp_mode = vic[0x11] & 0x20
    mc = vic[0x16] & 0x10
    pal = [(0, 0, 0), (255, 255, 255), (136, 57, 50), (103, 182, 189), (139, 63, 150), (85, 160, 73), (64, 49, 141),
           (191, 206, 114), (139, 84, 41), (87, 66, 0), (184, 105, 98), (80, 80, 80), (120, 120, 120), (148, 224, 137),
           (120, 105, 196), (159, 159, 159)]
    W, H = 320, 200
    px = bytearray(W * H * 3)

    def vread(a):
        a &= 0xFFFF
        if (a & 0x7000) == 0x1000 and (a & 0xC000) in (0x0000, 0x8000):
            return sysm.char[a & 0x0FFF]
        return ram[a]
    for cy in range(25):
        for cx in range(40):
            sc = vread(scr + cy * 40 + cx)
            col = sysm.color[cy * 40 + cx]
            for r in range(8):
                if bmp_mode:
                    base = bank + (0x2000 if d018 & 8 else 0)
                    b = vread(base + (cy * 40 + cx) * 8 + r)
                else:
                    cbase = bank + ((d018 >> 1) & 7) * 0x800
                    b = vread(cbase + sc * 8 + r)
                for x in range(8):
                    if bmp_mode and mc:
                        pair = (b >> (6 - (x & 6))) & 3
                        c = [vic[0x21] & 15, sc >> 4, sc & 15, col][pair]
                    elif bmp_mode:
                        c = (sc >> 4) if (b >> (7 - x)) & 1 else (sc & 15)
                    elif mc and col & 8:
                        pair = (b >> (6 - (x & 6))) & 3
                        c = [vic[0x21] & 15, vic[0x22] & 15, vic[0x23] & 15, col & 7][pair]
                    else:
                        c = col if (b >> (7 - x)) & 1 else (vic[0x21] & 15)
                    o = ((cy * 8 + r) * W + cx * 8 + x) * 3
                    px[o:o + 3] = bytes(pal[c])
    raw = b''.join(b'\x00' + bytes(px[y * W * 3:(y + 1) * W * 3]) for y in range(H))

    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xFFFFFFFF)
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)) + \
        chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b'')
    open(path, 'wb').write(png)
