"""Single-CPU simulation of a Turbo Chameleon 64 running an EasyFlash .crt.

Model (only what the port uses):
- 6510 (NMOS) with the C64 PLA: $01 LORAM/HIRAM/CHAREN, EasyFlash modes off / Ultimax / 8K / 16K
- EasyFlash: $DE00 bank, $DE02 mode (starts in Ultimax), 256 bytes RAM at $DF00; two Am29F040 flash chips (writes
  in Ultimax mode: program / sector erase / autoselect, see FlashChip); crt_from_flash() writes the image back
- Chameleon: config mode ($D0FE=$2A, reads the core version), $D0FA bit 1 maps the MMU registers $D0A0-$D0A3/$D0AF,
  16 MMU slots = 4 KB segments of the 64 KB that CPU and VIC see, anywhere in 32 MB; slot $13 = cartridge ROM
  (reported at $0110000); turbo $D0F3 bit 7: instructions without I/O cost 1/TURBO of their cycles
- VIC raster/IRQ, CIA 1/2 timers + TOD, SID pots, joystick/keyboard (from cosim.CIA)
Checks: engine code touching $00/$01; UI interrupt code in the bridge touching zero page outside the glue's list;
EasyFlash RAM ($DF00-$DFFF) accessed outside the glue; IRQ latency (IRQ start -> UI handler entry).
"""
import os, struct, collections
from m65 import CPU
from cosim import CIA, PAL_CYCLES_LINE, PAL_LINES
from paths import KERNAL, BASIC, CHARGEN

TURBO = 10
PHYS_SIZE = 0x2000000


def load_crt(data):
    flash = bytearray([0xFF] * 0x100000)
    if data is None:                                            # no cartridge
        return flash
    assert data[:16] == b'C64 CARTRIDGE   '
    off = struct.unpack('>I', data[0x10:0x14])[0]
    while off < len(data):
        size = struct.unpack('>I', data[off + 4:off + 8])[0]
        ctype, bank, addr, ln = struct.unpack('>HHHH', data[off + 8:off + 16])
        base = bank * 0x4000 + (0 if addr == 0x8000 else 0x2000)
        flash[base:base + ln] = data[off + 16:off + 16 + ln]
        off += size
    return flash


def crt_from_flash(data, flash):
    """The .crt `data` with every CHIP packet refilled from `flash` (what writing the cartridge back to the file does;
    banks that have no CHIP packet in the file are not kept)."""
    out = bytearray(data)
    off = struct.unpack('>I', data[0x10:0x14])[0]
    while off < len(data):
        size = struct.unpack('>I', data[off + 4:off + 8])[0]
        ctype, bank, addr, ln = struct.unpack('>HHHH', data[off + 8:off + 16])
        base = bank * 0x4000 + (0 if addr == 0x8000 else 0x2000)
        out[off + 16:off + 16 + ln] = flash[base:base + ln]
        off += size
    return bytes(out)


def crt_from_flash_cham(data, flash):
    """What the Chameleon's menu does when it writes a changed EasyFlash image back to the .crt it was loaded from
    (seen on the hardware with TEST4b, 27 Nov 2026): CHIP packets for every chip of banks 0-63 that is not all
    $FF, in bank order (ROML before ROMH), written over the file in place from the first packet on. A shorter
    result leaves the rest of the old file (its last packets) behind; loading takes the later packet."""
    out = bytearray()
    for bank in range(64):
        for hi in (0, 1):
            base = bank * 0x4000 + (0x2000 if hi else 0)
            chip = flash[base:base + 0x2000]
            if set(chip) == {0xFF}:
                continue
            out += b'CHIP' + struct.pack('>IHHHH', 0x2010, 2, bank, 0xA000 if hi else 0x8000, 0x2000) + bytes(chip)
    first = struct.unpack('>I', data[0x10:0x14])[0]
    new = bytearray(data)
    end = first + len(out)
    if end > len(new):
        new += bytes(end - len(new))
    new[first:end] = out
    return bytes(new)


class FlashChip:
    """Am29F040(B) command interface for one EasyFlash chip (ROML or ROMH, 64 banks of 8 KB): unlock $AA/$555,
    $55/$2AA; then $A0 = program one byte, $90 = autoselect (IDs), $80 + unlock + $30 = erase the 64 KB sector,
    $F0 = reset. Program and erase finish at once, so status polling sees the final data immediately."""
    MANUF, DEVICE = 0x01, 0xA4

    def __init__(self, s, hi):
        self.s, self.hi = s, hi
        self.seq, self.prog, self.auto = 0, False, False

    def idx(self, bank, off):
        return bank * 0x4000 + (0x2000 if self.hi else 0) + off

    def read(self, bank, off):
        if self.auto:
            return {0: self.MANUF, 1: self.DEVICE}.get(off & 3, 0)
        return self.s.flash[self.idx(bank, off)]

    def write(self, bank, off, v):
        s = self.s
        u = off & 0x7FF
        if self.prog:
            i = self.idx(bank, off)
            s.flash[i] &= v
            s.flash_log.append(('program', self.hi, bank, off, v, s.flash[i]))
            self.prog, self.seq = False, 0
            return
        if v == 0xF0:
            self.seq, self.auto = 0, False
            return
        if self.seq in (0, 3) and u == 0x555 and v == 0xAA:
            self.seq += 1
        elif self.seq in (1, 4) and u == 0x2AA and v == 0x55:
            self.seq += 1
        elif self.seq == 2 and u == 0x555 and v in (0xA0, 0x90, 0x80):
            self.seq = 3 if v == 0x80 else 0
            self.prog = v == 0xA0
            self.auto = self.auto or v == 0x90
        elif self.seq == 5 and v == 0x30:
            first = bank & ~7
            for b in range(first, first + 8):
                i = self.idx(b, 0)
                s.flash[i:i + 0x2000] = bytes([0xFF] * 0x2000)
            s.flash_log.append(('erase', self.hi, first))
            self.seq = 0
        else:
            s.flash_log.append(('bad command', self.hi, bank, off, v, self.seq))
            self.seq = 0


def cham_system(image, glue_sym=None, bridge_list=(), **kw):
    """ChamSystem for a .crt (EasyFlash cartridge mounted) or a .prg (no cartridge; reset() then starts it the way
    the Chameleon's file browser does: KERNAL reset to BASIC, program loaded, its SYS address run)."""
    if image[:16] == b'C64 CARTRIDGE   ':
        return ChamSystem(image, glue_sym, bridge_list, **kw)
    s = ChamSystem(None, glue_sym, bridge_list, **kw)
    s.prg = image
    return s


class MMUView:
    """What the CPU/VIC see as RAM at a C64 address."""
    def __init__(self, s):
        self.s = s

    def __getitem__(self, a):
        s = self.s
        a &= 0xFFFF
        return s.phys[(s.slot[a >> 12] + (a & 0xFFF)) % PHYS_SIZE]

    def __setitem__(self, a, v):
        s = self.s
        a &= 0xFFFF
        s.phys[(s.slot[a >> 12] + (a & 0xFFF)) % PHYS_SIZE] = v


class ChamSystem:
    def __init__(self, crt_bytes, glue_sym=None, bridge_list=(), cham_eapi=None, mmu_needs_cfg=False):
        self.flash = load_crt(crt_bytes)
        # Pessimistic model of the Chameleon's own flash driver (the real one is unpublished): with cham_eapi set,
        # an "eapi" signature at 00:1:1800 is replaced (as the Chameleon menu does) by a driver implemented here,
        # which on every call leaves config mode ('cfg' in cham_eapi) and/or unmaps the MMU registers ('mmu').
        # mmu_needs_cfg: the MMU registers at $D0A0-$D0AF answer only while config mode is on.
        self.cham_eapi = cham_eapi
        self.mmu_needs_cfg = mmu_needs_cfg
        # Cartridge type (CFGCRT, $D0F0). With a .crt the EasyFlash is on from the start and its ROM is self.flash.
        # Without one (crt_bytes None, a program started from the file browser) the type is no_cart_type (FC3 is not
        # modelled: the cartridge stays invisible); setting $20 switches on an EasyFlash whose ROM and RAM are the
        # Chameleon memory at MMU slots $13 and $12 (ef_phys), starting in Ultimax mode.
        self.no_cart = crt_bytes is None
        self.prg = None                                         # set by cham_system() for a .prg
        self.cfg_crt = 0x03 if self.no_cart else 0x20
        self.ef_phys = False
        self.ceapi_bank = 0
        self.ceapi_calls = collections.Counter()
        if cham_eapi is not None and self.flash[0x2000 + 0x1800:0x2000 + 0x1804] == b'eapi':
            blob = bytearray(b'eapi' + b'CHAMSIM'.ljust(16, bytes(1)))
            blob += bytes([0x02, 0x10, 0xEA])                 # +$14: EAPIInit trap
            blob += bytes([0xFF] * (0x300 - len(blob)))
            self.flash[0x2000 + 0x1800:0x2000 + 0x1B00] = blob
        self.chips = (FlashChip(self, 0), FlashChip(self, 1))
        self.flash_log = []
        self.kernal = open(KERNAL, 'rb').read()
        self.basic = open(BASIC, 'rb').read()
        self.char = open(CHARGEN, 'rb').read()
        self.phys = bytearray(PHYS_SIZE)
        self.slot = [k * 0x1000 for k in range(16)]
        self.slot_ext = {0x12: 0x0100000, 0x13: 0x0110000}
        self.ram = MMUView(self)
        self.color = bytearray(0x400)
        self.vic = bytearray(0x40)
        self.sid = bytearray(0x20)
        self.cia1 = CIA('cia1a')
        self.cia2 = CIA('cia2')
        self.ef_bank, self.ef_mode = 0, 5
        self.ef_ram = bytearray(0x100)
        self.cfg_mode = False
        self.cfg_mmu = False
        self.mmu_sel = 0
        self.turbo = 0
        self.port_dir, self.port = 0, 0x37
        self.joy1 = self.joy2 = 0xFF
        self.keys = set()
        self.kernal_traps = {}
        self.stats = collections.Counter()
        self.traps = collections.Counter()
        self.log = []
        self.raster_irq_line = 0
        self.cpu = CPU(self.read, self.write, cmos=False)
        self.c64 = self.cpu
        self.turbo_acc = 0
        self.io_touched = False
        self.irq_start = None
        self.irq_lat = []
        self.bridge_ok = set(bridge_list) | {0, 1}
        self.gs = glue_sym or {}
        self.cycles = 0
        self.io_cost = None             # None: an instruction that touches I/O costs its full cycles; n: n cycles

    # ---------------- memory map
    def cfg(self):
        p = (self.port | (~self.port_dir & 0x07)) & 0x07
        return p & 1, p & 2, p & 4

    def flash_rd(self, hi, a):
        if self.ef_phys:
            return self.phys[(self.slot_ext[0x13] + self.ef_bank * 0x4000 + (0x2000 if hi else 0) + (a & 0x1FFF))
                             % PHYS_SIZE]
        return self.chips[hi].read(self.ef_bank, a & 0x1FFF)

    def read(self, a):
        if a < 2:
            if a == 0:
                return self.port_dir
            return (self.port | ~self.port_dir) & 0xFF
        m = self.ef_mode & 3
        if m == 1:                                              # Ultimax
            if a < 0x1000:
                return self.ram[a]
            if 0x8000 <= a < 0xA000:
                return self.flash_rd(0, a)
            if 0xE000 <= a:
                return self.flash_rd(1, a)
            if 0xD000 <= a < 0xE000:
                return self.io_read(a)
            return 0xFF
        lo, hi, ch = self.cfg()
        if 0x8000 <= a < 0xA000:
            if m in (2, 3) and lo and hi:
                return self.flash_rd(0, a)
            return self.ram[a]
        if 0xA000 <= a < 0xC000:
            if m == 3 and hi:
                return self.flash_rd(1, a)
            if lo and hi:
                return self.basic[a - 0xA000]
            return self.ram[a]
        if 0xD000 <= a < 0xE000:
            if lo or hi:
                return self.io_read(a) if ch else self.char[a - 0xD000]
            return self.ram[a]
        if a >= 0xE000:
            return self.kernal[a - 0xE000] if hi else self.ram[a]
        return self.ram[a]

    def write(self, a, v):
        if a < 2:
            if a == 0:
                self.port_dir = v
            else:
                self.port = v
            self.check_port(a)
            return
        m = self.ef_mode & 3
        if m == 1:                                              # Ultimax: writes reach the flash chips
            if a < 0x1000:
                self.ram[a] = v
            elif 0xD000 <= a < 0xE000:
                self.io_write(a, v)
            elif 0x8000 <= a < 0xA000:
                self.chips[0].write(self.ef_bank, a & 0x1FFF, v)
            elif a >= 0xE000:
                self.chips[1].write(self.ef_bank, a & 0x1FFF, v)
            return
        lo, hi, ch = self.cfg()
        if 0xD000 <= a < 0xE000 and (lo or hi) and ch:
            self.io_write(a, v)
            return
        if a == 0x7FF8 or a == 0x7FF9:
            self.log.append((self.cycles, '>' if a == 0x7FF8 else '<', v))
        self.ram[a] = v

    def check_port(self, a):
        pc = self.cpu.pc
        if 0x8000 <= pc and self.ef_mode & 3 == 0 and self.slot[8] != 0x8000:
            self.traps['engine code wrote $%02X at $%04X' % (a, pc)] += 1

    # ---------------- I/O
    def raster(self):
        return (self.cycles // PAL_CYCLES_LINE) % PAL_LINES

    def io_read(self, a):
        self.io_touched = True
        if a < 0xD400:
            if self.mmu_regs() and 0xD0A0 <= a <= 0xD0AF:
                off = self.slot[self.mmu_sel] if self.mmu_sel < 16 else self.slot_ext.get(self.mmu_sel, 0)
                k = a - 0xD0A0
                if k < 4:
                    return (off >> (8 * k)) & 0xFF
                if a == 0xD0AF:
                    return self.mmu_sel
                return 0xFF
            if a == 0xD0FE:
                return 0xA1 if self.cfg_mode else 0xFF
            if self.cfg_mode and 0xD0F0 <= a <= 0xD0FF:
                return {0xD0F0: self.cfg_crt, 0xD0F3: self.turbo, 0xD0FA: 2 if self.cfg_mmu else 0}.get(a, 0)
            r = a & 0x3F
            if r == 0x12:
                return self.raster() & 0xFF
            if r == 0x11:
                return (self.vic[0x11] & 0x7F) | (0x80 if self.raster() > 255 else 0)
            if r == 0x19:
                return self.vic[0x19] | (0x80 if self.vic[0x19] & self.vic[0x1A] & 0x0F else 0) | 0x70
            return self.vic[r]
        if a < 0xD800:
            r = a & 0x1F
            if r in (0x19, 0x1A):
                return 0xFF
            if r == 0x1B:
                return (self.cycles * 1103515245 >> 16) & 0xFF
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
            if a & 15 == 0:
                return (self.cia2.pra | ~self.cia2.ddra) & 0x3F | 0xC0
            return self.cia2.read(a & 15)
        if a < 0xDF00:
            return 0xFF                                         # EasyFlash registers are write-only
        if not self.ef_ram_ok():
            self.traps['EasyFlash RAM read $%04X at $%04X' % (a, self.cpu.pc)] += 1
        if self.ef_phys:
            return self.phys[(self.slot_ext[0x12] + (a & 0xFF)) % PHYS_SIZE]
        if self.no_cart:
            return 0xFF
        return self.ef_ram[a & 0xFF]

    def ef_ram_ok(self):
        # glue page; EAPI: its code in EasyFlash RAM, or its copy at $C000-$C2FF (where G_SAVE runs it; no UI code
        # runs there)
        pc = self.cpu.pc
        return self.no_cart or 0x7000 <= pc < 0x8000 or 0xDF00 <= pc <= 0xDFFF or 0xC000 <= pc < 0xC300

    def io_write(self, a, v):
        self.io_touched = True
        if a < 0xD400:
            if a == 0xD0FE:
                if v == 0x2A:
                    self.cfg_mode = True
                elif v == 0xFF:
                    self.cfg_mode = False
                return
            if self.mmu_regs() and 0xD0A0 <= a <= 0xD0AF:
                if a == 0xD0AF:
                    self.mmu_sel = v
                elif a <= 0xD0A3 and self.mmu_sel < 16:
                    k = (a - 0xD0A0) * 8
                    off = self.slot[self.mmu_sel]
                    off = (off & ~(0xFF << k)) | (v << k)
                    self.slot[self.mmu_sel] = off & 0x1FFFFFF
                    self.stats['mmu_writes'] += 1
                elif a <= 0xD0A3 and self.mmu_sel in self.slot_ext:
                    k = (a - 0xD0A0) * 8
                    off = self.slot_ext[self.mmu_sel]
                    self.slot_ext[self.mmu_sel] = ((off & ~(0xFF << k)) | (v << k)) & 0x1FFFFFF
                return
            if self.cfg_mode and 0xD0F0 <= a <= 0xD0FF:
                if a == 0xD0FA:
                    self.cfg_mmu = bool(v & 2)
                elif a == 0xD0F3:
                    self.turbo = v
                elif a == 0xD0F0:
                    self.cfg_crt = v
                    if self.no_cart:
                        self.ef_phys = v == 0x20
                        self.ef_mode, self.ef_bank = (5, 0) if v == 0x20 else (4, 0)
                return
            r = a & 0x3F
            if r == 0x19:
                self.vic[0x19] &= ~v & 0x0F
                return
            self.vic[r] = v
            if r == 0x12:
                self.raster_irq_line = (self.raster_irq_line & 0x100) | v
            if r == 0x11:
                self.raster_irq_line = (self.raster_irq_line & 0xFF) | ((v & 0x80) << 1)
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
            if self.cfg_crt != 0x20:
                return
            if a & 0xFF == 0:
                self.ef_bank = v & 0x3F
            elif a & 0xFF == 2:
                self.ef_mode = v & 7
            return
        if not self.ef_ram_ok():
            self.traps['EasyFlash RAM write $%04X at $%04X' % (a, self.cpu.pc)] += 1
        if self.ef_phys:
            self.phys[(self.slot_ext[0x12] + (a & 0xFF)) % PHYS_SIZE] = v
        elif not self.no_cart:
            self.ef_ram[a & 0xFF] = v

    def mmu_regs(self):
        return self.cfg_mmu and (self.cfg_mode or not self.mmu_needs_cfg)

    # ---------------- Chameleon flash driver model (see __init__)
    def ceapi_trap(self, pc):
        """Called before each instruction while cham_eapi is set: handles the driver's entry points."""
        if not (pc & 0xFF == 0x14 or 0xDF80 <= pc < 0xDFA0):
            return False
        if self.read(pc) != 0x02:
            return False
        fn = self.read(pc + 1)
        c = self.cpu
        self.ceapi_calls[fn] += 1
        if fn == 0x10:                                          # EAPIInit
            for k in range(11):
                self.ef_ram[0x80 + 3 * k:0x83 + 3 * k] = bytes([0x02, 0x20 + k, 0xEA])
            c.a, c.x, c.y = 0xA4, 0x01, 64
            c.p &= ~1
            self.ef_mode = 7
        elif fn == 0x20:                                        # EAPIWriteFlash: A, X/Y
            a = c.x | c.y << 8
            hi = a >= 0xA000
            i = self.ceapi_bank * 0x4000 + (0x2000 if hi else 0) + (a & 0x1FFF)
            self.flash[i] &= c.a
            self.flash_log.append(('program', int(hi), self.ceapi_bank, a & 0x1FFF, c.a, self.flash[i]))
            c.p = (c.p & ~1) | (1 if self.flash[i] != c.a else 0)
        elif fn == 0x21:                                        # EAPIEraseSector: A bank, Y $80/$A0/$E0
            hi = c.y != 0x80
            first = c.a & ~7
            for b in range(first, first + 8):
                i = b * 0x4000 + (0x2000 if hi else 0)
                self.flash[i:i + 0x2000] = bytes([0xFF] * 0x2000)
            self.flash_log.append(('erase', int(hi), first))
            c.p &= ~1
        elif fn == 0x22:                                        # EAPISetBank
            self.ceapi_bank = c.a
        elif fn == 0x23:                                        # EAPIGetBank
            c.a = self.ceapi_bank
        else:
            self.traps['Chameleon driver: function $%02X not modelled' % fn] += 1
        self.ef_bank = self.ceapi_bank                          # as the original driver leaves it
        self.ef_mode = 7
        if 'cfg' in self.cham_eapi:
            self.cfg_mode = False
        if 'mmu' in self.cham_eapi:
            self.cfg_mmu = False
        lo = c.pull()
        hi_ = c.pull()
        c.pc = ((hi_ << 8) | lo) + 1 & 0xFFFF
        return True

    # ---------------- run
    def reset(self):
        self.ef_mode, self.ef_bank = (4, 0) if self.no_cart and not self.ef_phys else (5, 0)
        self.cpu.reset()
        if self.prg is not None:
            self.run(3000000)                                   # KERNAL reset, BASIC ready
            load = self.prg[0] | self.prg[1] << 8
            for i, b in enumerate(self.prg[2:]):
                self.ram[load + i] = b
            self.cpu.pc = 0x080D if load == 0x0801 else load    # SYS 2061 (the BASIC line of the loaders)

    def run(self, n, profile=False):
        end = self.cycles + n
        cpu = self.cpu
        last_line = -1
        gs = self.gs
        view_addr = gs.get('VIEW')
        while self.cycles < end:
            pc = cpu.pc
            if pc in self.kernal_traps and self.ef_mode & 3 != 1:
                self.kernal_traps[pc](self)
            if self.cham_eapi is not None and self.ceapi_trap(pc):
                continue
            # IRQ latency: from IRQ start to the UI handler ($0314) entry
            if self.irq_start is not None and pc == (self.ram[0x0314] | self.ram[0x0315] << 8):
                self.irq_lat.append(self.cycles - self.irq_start)
                self.irq_start = None
            if cpu.nmi_pending and self.slot[6] != 0x6000 and self.cfg()[1]:
                # the NMI would go through the KERNAL to the UI's vector ($62B4, inside slot 6)
                self.traps['NMI with the KERNAL visible while slot 6 holds swap code, at $%04X' % pc] += 1
            self.io_touched = False
            before = cpu.cycles
            irq_before = cpu.irq_line and not (cpu.p & 0x04)
            cpu.step()
            cyc = cpu.cycles - before
            if self.turbo & 0x80 and not self.io_touched:
                self.turbo_acc += cyc
                cyc, self.turbo_acc = divmod(self.turbo_acc, TURBO)
            elif self.turbo & 0x80 and self.io_cost is not None:
                cyc = min(cyc, self.io_cost)
            self.cycles += cyc
            if self.slot[8] != 0x8000:
                self.stats['engine_view_cycles'] += cyc
                self.stats['engine_view_instr'] += 1
                if self.ram[0x7F83] in (1, 2):
                    self.stats['bridge_cycles'] += cyc
            irq = self.cia1.tick(cyc)
            if self.cia2.tick(cyc):
                if not getattr(self, '_c2', False):
                    cpu.nmi_pending = True
                self._c2 = True
            else:
                self._c2 = False
            line = self.raster()
            if line != last_line:
                if line == self.raster_irq_line:
                    self.vic[0x19] |= 1
                last_line = line
            vic_irq = bool(self.vic[0x19] & self.vic[0x1A] & 0x0F)
            new_irq = irq or vic_irq
            if new_irq and not cpu.irq_line:
                self.irq_start = self.cycles
            cpu.irq_line = new_irq
            if view_addr is not None:
                self.watch_bridge(pc)

    def watch_bridge(self, pc):
        pass


def make_bridge_watch(system, glue_sym, bridge_list):
    """Instrument: while the glue's VIEW = 1 (bridge), UI code (outside the glue page) may only touch zero-page bytes
    in bridge_list; engine code may never touch $00/$01. While VIEW = 2 (fast bridge: only $40 swapped, cartridge off)
    UI code may only touch $00, $01 and $40."""
    view = glue_sym['VIEW']
    ok = set(bridge_list) | {0, 1}
    ok_fast = {0, 1, 0x40}
    cpu = system.cpu
    r0, w0 = cpu.read, cpu.write

    def ui_irq_running():
        # bridge view and the cartridge on (UI code); engine NMI handlers nested in the bridge run with it off
        return system.ram[view] == 1 and system.ef_mode & 3 != 0 and not 0x7000 <= cpu.pc < 0x8000

    def fast_ui():
        # glue page, and the zero-page swap code while it is mapped into slot 6, are not UI code
        pc = cpu.pc
        return system.ram[view] == 2 and not 0x7000 <= pc < 0x8000 and             not (0x6000 <= pc < 0x7000 and system.slot[6] != 0x6000)

    def rd(a):
        if a < 0x100 and a not in ok_fast and fast_ui():
            system.traps['fast bridge: UI IRQ read $%02X at $%04X' % (a, cpu.pc)] += 1
        if a < 0x100 and a not in ok and ui_irq_running():
            system.traps['bridge: UI IRQ read $%02X at $%04X' % (a, cpu.pc)] += 1
        return r0(a)

    def wr(a, v):
        if 0x100 <= a < 0x200:
            # stack split: engine $012C-$017F, UI + bridge $0180-$01FF (UI code at $0100-$012B; glue may write either side)
            engine_running = system.slot[8] != 0x8000 and not (system.ram[view] == 1 and system.ef_mode & 3)                 and system.ram[view] != 2
            if not 0x7000 <= cpu.pc < 0x8000:
                if engine_running and a < 0x12C:
                    system.traps['engine wrote UI code in page 1 $%04X at $%04X' % (a, cpu.pc)] += 1
                elif engine_running and a >= 0x180:
                    system.traps['engine wrote UI stack $%04X at $%04X' % (a, cpu.pc)] += 1
                elif not engine_running and 0x12C <= a < 0x180:
                    system.traps['UI wrote engine stack $%04X at $%04X' % (a, cpu.pc)] += 1
            elif 0x121 <= a < 0x180 and not engine_running and system.ram[view] == 1 and cpu.s >= 0x80:
                pass
        if a < 0x100 and a not in ok_fast and fast_ui():
            system.traps['fast bridge: UI IRQ write $%02X at $%04X' % (a, cpu.pc)] += 1
        if a < 0x100 and a not in ok and ui_irq_running():
            system.traps['bridge: UI IRQ write $%02X at $%04X' % (a, cpu.pc)] += 1
        w0(a, v)
    cpu.read, cpu.write = rd, wr
