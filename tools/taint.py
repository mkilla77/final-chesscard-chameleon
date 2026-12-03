"""Provenance tracking for the card CPU: where do the page bytes of RAM pointers come from?

Shadow tags follow every register and card-RAM byte. A tag is the place a value was loaded from:
('imm', addr) for an immediate operand byte, ('rom', addr) for a ROM data byte, or None.
Recorded:
  ptr_hi[pc]     : for (zp),Y / (zp,X) / (zp) accesses into the relocated range, the tags of the pointer's high byte
  ptr_unknown[pc]: such accesses whose high byte has no known origin
  compares       : (pc, tag_reg, tag_operand) for CMP/CPX/CPY/SBC, to find limits like CMP #$09 on a page byte
  idx_cross[pc]  : abs,X/abs,Y accesses whose operand lies outside the range but whose address lies inside (or v.v.)
"""
import collections
from m65 import MODES

LO, HI = 0x0200, 0x2000


def in_range(a):
    return LO <= a < HI


class Taint:
    def __init__(self, cpu, mem_read):
        self.cpu = cpu
        self.peek = mem_read          # side-effect-free read of card memory
        self.tA = self.tX = self.tY = None
        self.mem = {}
        self.ptr_hi = collections.defaultdict(set)
        self.ptr_unknown = collections.Counter()
        self.compares = collections.Counter()
        self.idx_cross = collections.Counter()
        self.direct = collections.defaultdict(set)   # pc -> pages accessed directly (abs modes)

    def ea(self, mode, pc):
        c, rd = self.cpu, self.peek
        b1 = rd((pc + 1) & 0xFFFF)
        w = b1 | (rd((pc + 2) & 0xFFFF) << 8)
        if mode == 'zp': return b1, None
        if mode == 'zpx': return (b1 + c.x) & 0xFF, None
        if mode == 'zpy': return (b1 + c.y) & 0xFF, None
        if mode == 'abs': return w, w
        if mode == 'abx': return (w + c.x) & 0xFFFF, w
        if mode == 'aby': return (w + c.y) & 0xFFFF, w
        if mode == 'izx':
            z = (b1 + c.x) & 0xFF
            return rd(z) | (rd((z + 1) & 0xFF) << 8), ('ptr', z)
        if mode == 'izy':
            return ((rd(b1) | (rd((b1 + 1) & 0xFF) << 8)) + c.y) & 0xFFFF, ('ptr', b1)
        if mode == 'izp':
            return rd(b1) | (rd((b1 + 1) & 0xFF) << 8), ('ptr', b1)
        return None, None

    def src_tag(self, a):
        if a is None:
            return None
        if a < 0x2000:
            return self.mem.get(a)
        if a >= 0x8000:
            return ('rom', a)
        return None

    def before(self, pc, ent):
        """Call before the CPU executes the instruction at pc (ent = (mn, mode, cyc))."""
        mn, mode, _ = ent
        c = self.cpu
        a, base = (None, None)
        if mode not in ('imp', 'acc', 'imm', 'rel', 'ind', 'iax') and not (mn in ('JSR', 'JMP')):
            a, base = self.ea(mode, pc)
        if isinstance(base, tuple) and a is not None and in_range(a):
            z = base[1]
            t = self.mem.get((z + 1) & 0xFF)
            if t is None:
                self.ptr_unknown[pc] += 1
            else:
                self.ptr_hi[pc].add(t)
        if mode in ('abs', 'abx', 'aby') and a is not None and mn not in ('JSR', 'JMP'):
            if in_range(a) != in_range(base):
                self.idx_cross[pc] += 1
            if in_range(a):
                self.direct[pc].add(a >> 8)
        opt = ('imm', pc + 1) if mode == 'imm' else self.src_tag(a)
        s = c.s
        if mn == 'LDA': self.tA = opt
        elif mn == 'LDX': self.tX = opt
        elif mn == 'LDY': self.tY = opt
        elif mn in ('STA', 'STX', 'STY', 'STZ'):
            if a is not None and a < 0x2000:
                self.mem[a] = {'STA': self.tA, 'STX': self.tX, 'STY': self.tY, 'STZ': None}[mn]
        elif mn == 'TAX': self.tX = self.tA
        elif mn == 'TAY': self.tY = self.tA
        elif mn == 'TXA': self.tA = self.tX
        elif mn == 'TYA': self.tA = self.tY
        elif mn == 'TSX': self.tX = None
        elif mn == 'PHA': self.mem[0x100 | s] = self.tA
        elif mn == 'PHX': self.mem[0x100 | s] = self.tX
        elif mn == 'PHY': self.mem[0x100 | s] = self.tY
        elif mn == 'PLA': self.tA = self.mem.get(0x100 | ((s + 1) & 0xFF))
        elif mn == 'PLX': self.tX = self.mem.get(0x100 | ((s + 1) & 0xFF))
        elif mn == 'PLY': self.tY = self.mem.get(0x100 | ((s + 1) & 0xFF))
        elif mn in ('PHP', 'JSR'):
            self.mem[0x100 | s] = None
            if mn == 'JSR':
                self.mem[0x100 | ((s - 1) & 0xFF)] = None
        elif mn in ('ADC', 'AND', 'ORA', 'EOR'):
            if self.tA is None:
                self.tA = opt
        elif mn in ('CMP', 'CPX', 'CPY', 'SBC'):
            reg = {'CMP': self.tA, 'SBC': self.tA, 'CPX': self.tX, 'CPY': self.tY}[mn]
            self.compares[(pc, reg, opt)] += 1
            if mn == 'SBC' and self.tA is None:
                self.tA = opt
        # INC/DEC/shifts/INX... keep tags

    def interrupt(self):
        s = self.cpu.s
        for k in range(3):
            self.mem[0x100 | ((s - k) & 0xFF)] = None
