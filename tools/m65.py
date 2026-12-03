"""Small 6502 / 65C02 (GTE G65SC02 subset) disassembler and simulator for analysis."""

# mode: (operand bytes, format)
MODES = {
    'imp': (0, ''), 'acc': (0, 'A'), 'imm': (1, '#$%02X'), 'zp': (1, '$%02X'), 'zpx': (1, '$%02X,X'),
    'zpy': (1, '$%02X,Y'), 'izx': (1, '($%02X,X)'), 'izy': (1, '($%02X),Y'), 'izp': (1, '($%02X)'),
    'abs': (2, '$%04X'), 'abx': (2, '$%04X,X'), 'aby': (2, '$%04X,Y'), 'ind': (2, '($%04X)'),
    'iax': (2, '($%04X,X)'), 'rel': (1, '$%04X'),
}

NMOS = {
    0x00: ('BRK', 'imp', 7), 0x01: ('ORA', 'izx', 6), 0x05: ('ORA', 'zp', 3), 0x06: ('ASL', 'zp', 5), 0x08: ('PHP', 'imp', 3),
    0x09: ('ORA', 'imm', 2), 0x0A: ('ASL', 'acc', 2), 0x0D: ('ORA', 'abs', 4), 0x0E: ('ASL', 'abs', 6), 0x10: ('BPL', 'rel', 2),
    0x11: ('ORA', 'izy', 5), 0x15: ('ORA', 'zpx', 4), 0x16: ('ASL', 'zpx', 6), 0x18: ('CLC', 'imp', 2), 0x19: ('ORA', 'aby', 4),
    0x1D: ('ORA', 'abx', 4), 0x1E: ('ASL', 'abx', 7), 0x20: ('JSR', 'abs', 6), 0x21: ('AND', 'izx', 6), 0x24: ('BIT', 'zp', 3),
    0x25: ('AND', 'zp', 3), 0x26: ('ROL', 'zp', 5), 0x28: ('PLP', 'imp', 4), 0x29: ('AND', 'imm', 2), 0x2A: ('ROL', 'acc', 2),
    0x2C: ('BIT', 'abs', 4), 0x2D: ('AND', 'abs', 4), 0x2E: ('ROL', 'abs', 6), 0x30: ('BMI', 'rel', 2), 0x31: ('AND', 'izy', 5),
    0x35: ('AND', 'zpx', 4), 0x36: ('ROL', 'zpx', 6), 0x38: ('SEC', 'imp', 2), 0x39: ('AND', 'aby', 4), 0x3D: ('AND', 'abx', 4),
    0x3E: ('ROL', 'abx', 7), 0x40: ('RTI', 'imp', 6), 0x41: ('EOR', 'izx', 6), 0x45: ('EOR', 'zp', 3), 0x46: ('LSR', 'zp', 5),
    0x48: ('PHA', 'imp', 3), 0x49: ('EOR', 'imm', 2), 0x4A: ('LSR', 'acc', 2), 0x4C: ('JMP', 'abs', 3), 0x4D: ('EOR', 'abs', 4),
    0x4E: ('LSR', 'abs', 6), 0x50: ('BVC', 'rel', 2), 0x51: ('EOR', 'izy', 5), 0x55: ('EOR', 'zpx', 4), 0x56: ('LSR', 'zpx', 6),
    0x58: ('CLI', 'imp', 2), 0x59: ('EOR', 'aby', 4), 0x5D: ('EOR', 'abx', 4), 0x5E: ('LSR', 'abx', 7), 0x60: ('RTS', 'imp', 6),
    0x61: ('ADC', 'izx', 6), 0x65: ('ADC', 'zp', 3), 0x66: ('ROR', 'zp', 5), 0x68: ('PLA', 'imp', 4), 0x69: ('ADC', 'imm', 2),
    0x6A: ('ROR', 'acc', 2), 0x6C: ('JMP', 'ind', 5), 0x6D: ('ADC', 'abs', 4), 0x6E: ('ROR', 'abs', 6), 0x70: ('BVS', 'rel', 2),
    0x71: ('ADC', 'izy', 5), 0x75: ('ADC', 'zpx', 4), 0x76: ('ROR', 'zpx', 6), 0x78: ('SEI', 'imp', 2), 0x79: ('ADC', 'aby', 4),
    0x7D: ('ADC', 'abx', 4), 0x7E: ('ROR', 'abx', 7), 0x81: ('STA', 'izx', 6), 0x84: ('STY', 'zp', 3), 0x85: ('STA', 'zp', 3),
    0x86: ('STX', 'zp', 3), 0x88: ('DEY', 'imp', 2), 0x8A: ('TXA', 'imp', 2), 0x8C: ('STY', 'abs', 4), 0x8D: ('STA', 'abs', 4),
    0x8E: ('STX', 'abs', 4), 0x90: ('BCC', 'rel', 2), 0x91: ('STA', 'izy', 6), 0x94: ('STY', 'zpx', 4), 0x95: ('STA', 'zpx', 4),
    0x96: ('STX', 'zpy', 4), 0x98: ('TYA', 'imp', 2), 0x99: ('STA', 'aby', 5), 0x9A: ('TXS', 'imp', 2), 0x9D: ('STA', 'abx', 5),
    0xA0: ('LDY', 'imm', 2), 0xA1: ('LDA', 'izx', 6), 0xA2: ('LDX', 'imm', 2), 0xA4: ('LDY', 'zp', 3), 0xA5: ('LDA', 'zp', 3),
    0xA6: ('LDX', 'zp', 3), 0xA8: ('TAY', 'imp', 2), 0xA9: ('LDA', 'imm', 2), 0xAA: ('TAX', 'imp', 2), 0xAC: ('LDY', 'abs', 4),
    0xAD: ('LDA', 'abs', 4), 0xAE: ('LDX', 'abs', 4), 0xB0: ('BCS', 'rel', 2), 0xB1: ('LDA', 'izy', 5), 0xB4: ('LDY', 'zpx', 4),
    0xB5: ('LDA', 'zpx', 4), 0xB6: ('LDX', 'zpy', 4), 0xB8: ('CLV', 'imp', 2), 0xB9: ('LDA', 'aby', 4), 0xBA: ('TSX', 'imp', 2),
    0xBC: ('LDY', 'abx', 4), 0xBD: ('LDA', 'abx', 4), 0xBE: ('LDX', 'aby', 4), 0xC0: ('CPY', 'imm', 2), 0xC1: ('CMP', 'izx', 6),
    0xC4: ('CPY', 'zp', 3), 0xC5: ('CMP', 'zp', 3), 0xC6: ('DEC', 'zp', 5), 0xC8: ('INY', 'imp', 2), 0xC9: ('CMP', 'imm', 2),
    0xCA: ('DEX', 'imp', 2), 0xCC: ('CPY', 'abs', 4), 0xCD: ('CMP', 'abs', 4), 0xCE: ('DEC', 'abs', 6), 0xD0: ('BNE', 'rel', 2),
    0xD1: ('CMP', 'izy', 5), 0xD5: ('CMP', 'zpx', 4), 0xD6: ('DEC', 'zpx', 6), 0xD8: ('CLD', 'imp', 2), 0xD9: ('CMP', 'aby', 4),
    0xDD: ('CMP', 'abx', 4), 0xDE: ('DEC', 'abx', 7), 0xE0: ('CPX', 'imm', 2), 0xE1: ('SBC', 'izx', 6), 0xE4: ('CPX', 'zp', 3),
    0xE5: ('SBC', 'zp', 3), 0xE6: ('INC', 'zp', 5), 0xE8: ('INX', 'imp', 2), 0xE9: ('SBC', 'imm', 2), 0xEA: ('NOP', 'imp', 2),
    0xEC: ('CPX', 'abs', 4), 0xED: ('SBC', 'abs', 4), 0xEE: ('INC', 'abs', 6), 0xF0: ('BEQ', 'rel', 2), 0xF1: ('SBC', 'izy', 5),
    0xF5: ('SBC', 'zpx', 4), 0xF6: ('INC', 'zpx', 6), 0xF8: ('SED', 'imp', 2), 0xF9: ('SBC', 'aby', 4), 0xFD: ('SBC', 'abx', 4),
    0xFE: ('INC', 'abx', 7),
}

CMOS_EXTRA = {
    0x80: ('BRA', 'rel', 3), 0x12: ('ORA', 'izp', 5), 0x32: ('AND', 'izp', 5), 0x52: ('EOR', 'izp', 5), 0x72: ('ADC', 'izp', 5),
    0x92: ('STA', 'izp', 5), 0xB2: ('LDA', 'izp', 5), 0xD2: ('CMP', 'izp', 5), 0xF2: ('SBC', 'izp', 5),
    0x04: ('TSB', 'zp', 5), 0x0C: ('TSB', 'abs', 6), 0x14: ('TRB', 'zp', 5), 0x1C: ('TRB', 'abs', 6),
    0x1A: ('INC', 'acc', 2), 0x3A: ('DEC', 'acc', 2), 0x34: ('BIT', 'zpx', 4), 0x3C: ('BIT', 'abx', 4), 0x89: ('BIT', 'imm', 2),
    0x5A: ('PHY', 'imp', 3), 0x7A: ('PLY', 'imp', 4), 0xDA: ('PHX', 'imp', 3), 0xFA: ('PLX', 'imp', 4),
    0x64: ('STZ', 'zp', 3), 0x74: ('STZ', 'zpx', 4), 0x9C: ('STZ', 'abs', 4), 0x9E: ('STZ', 'abx', 5), 0x7C: ('JMP', 'iax', 6),
}


def table(cmos):
    t = dict(NMOS)
    if cmos:
        t.update(CMOS_EXTRA)
    return t


def cmos_nop_len(op):
    """65C02 undefined opcodes are NOPs; sizes per WDC/GTE (approx)."""
    lo = op & 0x0F
    if op in (0x02, 0x22, 0x42, 0x62, 0x82, 0xC2, 0xE2):
        return 2
    if lo in (0x3, 0xB):
        return 1
    if op == 0x44:
        return 2
    if op in (0x54, 0xD4, 0xF4):
        return 2
    if op in (0x5C, 0xDC, 0xFC):
        return 3
    if lo == 0x7:
        return 2   # RMB/SMB on Rockwell: zp
    if lo == 0xF:
        return 3   # BBR/BBS on Rockwell: zp, rel
    return 1


def disasm_one(mem, pc, tab):
    op = mem(pc)
    if op not in tab:
        return ('???', 'imp', 1, None, '.byte $%02X' % op)
    mn, mode, _ = tab[op]
    n = MODES[mode][0]
    if n == 0:
        operand = None
    elif n == 1:
        operand = mem((pc + 1) & 0xFFFF)
    else:
        operand = mem((pc + 1) & 0xFFFF) | (mem((pc + 2) & 0xFFFF) << 8)
    if mode == 'rel':
        operand = (pc + 2 + (operand - 256 if operand >= 128 else operand)) & 0xFFFF
    fmt = MODES[mode][1]
    text = mn + (' ' + (fmt % operand if operand is not None else fmt) if fmt else '')
    return (mn, mode, n + 1, operand, text)


class CPU:
    """Functional 6502/65C02 core. read(addr)->byte, write(addr, byte). Counts cycles approximately."""

    def __init__(self, read, write, cmos=False):
        self.read = read
        self.write = write
        self.cmos = cmos
        self.tab = table(cmos)
        self.a = self.x = self.y = 0
        self.s = 0xFD
        self.p = 0x24
        self.pc = 0
        self.cycles = 0
        self.nmi_pending = False
        self.irq_line = False
        self.trace_hook = None

    # flags
    def _nz(self, v):
        self.p = (self.p & 0x7D) | (v & 0x80) | (0x02 if v == 0 else 0)
        return v

    def push(self, v):
        self.write(0x100 | self.s, v & 0xFF)
        self.s = (self.s - 1) & 0xFF

    def pull(self):
        self.s = (self.s + 1) & 0xFF
        return self.read(0x100 | self.s)

    def rd16(self, a):
        return self.read(a) | (self.read((a + 1) & 0xFFFF) << 8)

    def rd16zp(self, a):
        return self.read(a & 0xFF) | (self.read((a + 1) & 0xFF) << 8)

    def reset(self):
        self.pc = self.rd16(0xFFFC)
        self.p |= 0x04
        if self.cmos:
            self.p &= ~0x08

    def interrupt(self, vec, brk=False):
        self.push(self.pc >> 8)
        self.push(self.pc)
        self.push((self.p | 0x20 | (0x10 if brk else 0)) & (0xFF if brk else 0xEF))
        self.p |= 0x04
        if self.cmos:
            self.p &= ~0x08
        self.pc = self.rd16(vec)
        self.cycles += 7

    def addr(self, mode):
        pc = self.pc
        if mode == 'imm':
            self.pc = (pc + 1) & 0xFFFF
            return pc
        if mode == 'zp':
            self.pc = (pc + 1) & 0xFFFF
            return self.read(pc)
        if mode == 'zpx':
            self.pc = (pc + 1) & 0xFFFF
            return (self.read(pc) + self.x) & 0xFF
        if mode == 'zpy':
            self.pc = (pc + 1) & 0xFFFF
            return (self.read(pc) + self.y) & 0xFF
        if mode == 'abs':
            self.pc = (pc + 2) & 0xFFFF
            return self.rd16(pc)
        if mode == 'abx':
            self.pc = (pc + 2) & 0xFFFF
            return (self.rd16(pc) + self.x) & 0xFFFF
        if mode == 'aby':
            self.pc = (pc + 2) & 0xFFFF
            return (self.rd16(pc) + self.y) & 0xFFFF
        if mode == 'izx':
            self.pc = (pc + 1) & 0xFFFF
            return self.rd16zp((self.read(pc) + self.x) & 0xFF)
        if mode == 'izy':
            self.pc = (pc + 1) & 0xFFFF
            return (self.rd16zp(self.read(pc)) + self.y) & 0xFFFF
        if mode == 'izp':
            self.pc = (pc + 1) & 0xFFFF
            return self.rd16zp(self.read(pc))
        raise ValueError(mode)

    def adc(self, v):
        a, c = self.a, self.p & 1
        if self.p & 0x08:
            lo = (a & 0x0F) + (v & 0x0F) + c
            hi = (a >> 4) + (v >> 4)
            if lo > 9:
                lo += 6
                hi += 1
            bin_r = (a + v + c) & 0xFF
            ov = (~(a ^ v) & (a ^ (hi << 4)) & 0x80)
            if hi > 9:
                hi += 6
            r = ((hi << 4) | (lo & 0x0F)) & 0xFF
            self.p = (self.p & ~0x41) | (1 if hi > 15 else 0) | (0x40 if ov else 0)
            self.a = self._nz(r if self.cmos else r)
            if not self.cmos:
                self.p = (self.p & 0x7D) | (0x02 if bin_r == 0 else 0) | (self.p & 0x80)
        else:
            r = a + v + c
            self.p = (self.p & ~0x41) | (1 if r > 0xFF else 0) | (0x40 if (~(a ^ v) & (a ^ r) & 0x80) else 0)
            self.a = self._nz(r & 0xFF)

    def sbc(self, v):
        a, c = self.a, self.p & 1
        if self.p & 0x08:
            r = a - v - (1 - c)
            lo = (a & 0x0F) - (v & 0x0F) - (1 - c)
            hi = (a >> 4) - (v >> 4)
            if lo < 0:
                lo -= 6
                hi -= 1
            if hi < 0:
                hi -= 6
            res = ((hi << 4) | (lo & 0x0F)) & 0xFF
            self.p = (self.p & ~0x41) | (1 if r >= 0 else 0) | (0x40 if ((a ^ v) & (a ^ r) & 0x80) else 0)
            self.a = self._nz(res)
        else:
            r = a - v - (1 - c)
            self.p = (self.p & ~0x41) | (1 if r >= 0 else 0) | (0x40 if ((a ^ v) & (a ^ r) & 0x80) else 0)
            self.a = self._nz(r & 0xFF)

    def cmp(self, reg, v):
        r = reg - v
        self.p = (self.p & ~0x01) | (1 if r >= 0 else 0)
        self._nz(r & 0xFF)

    def step(self):
        if self.nmi_pending:
            self.nmi_pending = False
            self.interrupt(0xFFFA)
        elif self.irq_line and not (self.p & 0x04):
            self.interrupt(0xFFFE)
        pc = self.pc
        op = self.read(pc)
        if self.trace_hook:
            self.trace_hook(self, pc, op)
        self.pc = (pc + 1) & 0xFFFF
        ent = self.tab.get(op)
        if ent is None:
            if self.cmos:
                self.pc = (pc + cmos_nop_len(op)) & 0xFFFF
                self.cycles += 2
                return op
            raise RuntimeError('illegal opcode $%02X at $%04X' % (op, pc))
        mn, mode, cyc = ent
        self.cycles += cyc
        r, w = self.read, self.write
        if mn == 'LDA':
            self.a = self._nz(r(self.addr(mode)))
        elif mn == 'LDX':
            self.x = self._nz(r(self.addr(mode)))
        elif mn == 'LDY':
            self.y = self._nz(r(self.addr(mode)))
        elif mn == 'STA':
            w(self.addr(mode), self.a)
        elif mn == 'STX':
            w(self.addr(mode), self.x)
        elif mn == 'STY':
            w(self.addr(mode), self.y)
        elif mn == 'STZ':
            w(self.addr(mode), 0)
        elif mn in ('BPL', 'BMI', 'BVC', 'BVS', 'BCC', 'BCS', 'BNE', 'BEQ', 'BRA'):
            off = r(self.pc)
            self.pc = (self.pc + 1) & 0xFFFF
            p = self.p
            take = {'BPL': not p & 0x80, 'BMI': p & 0x80, 'BVC': not p & 0x40, 'BVS': p & 0x40, 'BCC': not p & 1,
                    'BCS': p & 1, 'BNE': not p & 2, 'BEQ': p & 2, 'BRA': True}[mn]
            if take:
                self.pc = (self.pc + (off - 256 if off >= 128 else off)) & 0xFFFF
                self.cycles += 1
        elif mn == 'JSR':
            t = self.rd16(self.pc)
            ret = (self.pc + 1) & 0xFFFF
            self.push(ret >> 8)
            self.push(ret)
            self.pc = t
        elif mn == 'RTS':
            lo = self.pull()
            hi = self.pull()
            self.pc = (((hi << 8) | lo) + 1) & 0xFFFF
        elif mn == 'RTI':
            self.p = (self.pull() | 0x20) & 0xEF
            lo = self.pull()
            hi = self.pull()
            self.pc = (hi << 8) | lo
        elif mn == 'JMP':
            if mode == 'abs':
                self.pc = self.rd16(self.pc)
            elif mode == 'ind':
                a = self.rd16(self.pc)
                if self.cmos:
                    self.pc = self.rd16(a)
                else:
                    self.pc = r(a) | (r((a & 0xFF00) | ((a + 1) & 0xFF)) << 8)
            else:  # iax
                a = (self.rd16(self.pc) + self.x) & 0xFFFF
                self.pc = self.rd16(a)
        elif mn in ('ORA', 'AND', 'EOR', 'ADC', 'SBC', 'CMP'):
            v = r(self.addr(mode))
            if mn == 'ORA':
                self.a = self._nz(self.a | v)
            elif mn == 'AND':
                self.a = self._nz(self.a & v)
            elif mn == 'EOR':
                self.a = self._nz(self.a ^ v)
            elif mn == 'ADC':
                self.adc(v)
            elif mn == 'SBC':
                self.sbc(v)
            else:
                self.cmp(self.a, v)
        elif mn == 'CPX':
            self.cmp(self.x, r(self.addr(mode)))
        elif mn == 'CPY':
            self.cmp(self.y, r(self.addr(mode)))
        elif mn == 'BIT':
            v = r(self.addr(mode))
            if mode == 'imm':
                self.p = (self.p & ~0x02) | (0x02 if (self.a & v) == 0 else 0)
            else:
                self.p = (self.p & 0x3D) | (v & 0xC0) | (0x02 if (self.a & v) == 0 else 0)
        elif mn in ('ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC'):
            if mode == 'acc':
                v = self.a
            else:
                ad = self.addr(mode)
                v = r(ad)
            c = self.p & 1
            if mn == 'ASL':
                nc, v = v >> 7, (v << 1) & 0xFF
            elif mn == 'LSR':
                nc, v = v & 1, v >> 1
            elif mn == 'ROL':
                nc, v = v >> 7, ((v << 1) | c) & 0xFF
            elif mn == 'ROR':
                nc, v = v & 1, (v >> 1) | (c << 7)
            elif mn == 'INC':
                nc, v = c, (v + 1) & 0xFF
            else:
                nc, v = c, (v - 1) & 0xFF
            self.p = (self.p & ~1) | nc
            self._nz(v)
            if mode == 'acc':
                self.a = v
            else:
                w(ad, v)
        elif mn in ('TSB', 'TRB'):
            ad = self.addr(mode)
            v = r(ad)
            self.p = (self.p & ~0x02) | (0x02 if (self.a & v) == 0 else 0)
            w(ad, (v | self.a) if mn == 'TSB' else (v & ~self.a & 0xFF))
        elif mn == 'INX':
            self.x = self._nz((self.x + 1) & 0xFF)
        elif mn == 'INY':
            self.y = self._nz((self.y + 1) & 0xFF)
        elif mn == 'DEX':
            self.x = self._nz((self.x - 1) & 0xFF)
        elif mn == 'DEY':
            self.y = self._nz((self.y - 1) & 0xFF)
        elif mn == 'TAX':
            self.x = self._nz(self.a)
        elif mn == 'TAY':
            self.y = self._nz(self.a)
        elif mn == 'TXA':
            self.a = self._nz(self.x)
        elif mn == 'TYA':
            self.a = self._nz(self.y)
        elif mn == 'TSX':
            self.x = self._nz(self.s)
        elif mn == 'TXS':
            self.s = self.x
        elif mn == 'PHA':
            self.push(self.a)
        elif mn == 'PHX':
            self.push(self.x)
        elif mn == 'PHY':
            self.push(self.y)
        elif mn == 'PHP':
            self.push(self.p | 0x30)
        elif mn == 'PLA':
            self.a = self._nz(self.pull())
        elif mn == 'PLX':
            self.x = self._nz(self.pull())
        elif mn == 'PLY':
            self.y = self._nz(self.pull())
        elif mn == 'PLP':
            self.p = (self.pull() | 0x20) & 0xEF
        elif mn == 'CLC':
            self.p &= ~0x01
        elif mn == 'SEC':
            self.p |= 0x01
        elif mn == 'CLI':
            self.p &= ~0x04
        elif mn == 'SEI':
            self.p |= 0x04
        elif mn == 'CLV':
            self.p &= ~0x40
        elif mn == 'CLD':
            self.p &= ~0x08
        elif mn == 'SED':
            self.p |= 0x08
        elif mn == 'NOP':
            pass
        elif mn == 'BRK':
            self.pc = (self.pc + 1) & 0xFFFF
            self.interrupt(0xFFFE, brk=True)
        else:
            raise RuntimeError(mn)
        return op
