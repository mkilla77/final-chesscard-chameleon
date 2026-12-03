"""Relocate the ChessCard engine's RAM ($0200-$1FFF) by a whole number of pages.

usage: reloc.py <brom.bin> <delta pages, e.g. 0x40> <out.bin> <taint.pkl> [more taint.pkl ...]

Patches:
  A  operands of instructions (abs, abs,X, abs,Y, JSR/JMP abs, JMP (ind)) that point into $0200-$1FFF,
     for every instruction in the code map (executed code + static descent from it, the vectors and the
     command table at $FFB0);
  B  bytes that become the high byte of RAM pointers (found by taint_run.py);
  C  immediates/ROM bytes compared against such pointer high bytes.
Zero page and the stack page are not moved. Overlapping instructions are reported and not patched.
"""
import sys, json, pickle
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
from m65 import table, disasm_one

LO, HI = 0x0200, 0x2000


def code_map(rom, starts):
    tab = table(True)
    mem = lambda a: rom[a & 0x7FFF] if a & 0x8000 else 0
    code = {}
    stack = sorted(starts)
    while stack:
        pc = stack.pop()
        while 0x8000 <= pc <= 0xFFFF and pc not in code:
            mn, mode, ln, opnd, text = disasm_one(mem, pc, tab)
            if mn == '???':
                break
            code[pc] = (mn, mode, ln, opnd)
            if mode == 'rel':
                stack.append(opnd)
            if mn == 'JSR' and opnd >= 0x8000:
                stack.append(opnd)
            if mn == 'JMP' and mode == 'abs':
                if opnd >= 0x8000:
                    pc = opnd
                    continue
                break
            if mn in ('RTS', 'RTI', 'BRA', 'BRK', 'JMP'):
                break
            pc += ln
    return code


def overlaps(code):
    owner = {}
    bad = set()
    for pc, (mn, mode, ln, opnd) in code.items():
        for b in range(pc, pc + ln):
            if b in owner and owner[b] != pc:
                bad.add(pc)
                bad.add(owner[b])
            owner[b] = pc
    return bad


def build(rom, delta, taints):
    pcs = set()
    for t in taints:
        pcs |= {a for a in t['pcs'] if a >= 0x8000}
    starts = set(pcs) | {rom[0x7FFC] | rom[0x7FFD] << 8, rom[0x7FFA] | rom[0x7FFB] << 8}
    # command table: the reset code copies $FFB0-$FFE5 to $1F90 ($FFA6: LDA $FFAF,Y / STA $1F8F,Y, Y=$36..$01)
    assert rom[0x7FA6:0x7FAC] == bytes([0xB9, 0xAF, 0xFF, 0x99, 0x8F, 0x1F]) and rom[0x7FA2:0x7FA4] == bytes([0xC0, 0x36]), \
        'command table copy loop not where expected'
    for a in range(0xFFB0, 0xFFE6, 2):
        w = rom[a & 0x7FFF] | rom[(a + 1) & 0x7FFF] << 8
        if w >= 0x8000:
            starts.add(w)
    # handlers reached only through RAM vectors ($1F80 NMI, $1F84 default command): find LDX #lo / LDY #hi /
    # STX / STY pairs that store a ROM address into card RAM and use the stored addresses as starts
    for a in range(0x8000, 0xFFF8):
        o = a & 0x7FFF
        if rom[o] == 0xA2 and rom[o + 2] == 0xA0 and rom[o + 4] == 0x8E and rom[o + 7] == 0x8C:
            w = rom[o + 1] | rom[o + 3] << 8
            dst = rom[o + 5] | rom[o + 6] << 8
            if w >= 0x8000 and LO <= dst < HI:
                starts.add(w)
    code = code_map(rom, starts)
    bad = overlaps(code)
    out = bytearray(rom)
    patches = {}                                        # rom offset -> (old, new, reason)

    def patch(addr, reason):
        off = addr & 0x7FFF
        old = rom[off]
        new = (old + delta) & 0xFF
        if off in patches:
            return
        patches[off] = (old, new, reason)
        out[off] = new

    skipped = []
    for pc, (mn, mode, ln, opnd) in sorted(code.items()):
        if mode in ('abs', 'abx', 'aby', 'ind') and opnd is not None and LO <= opnd < HI:
            if pc in bad:
                skipped.append(pc)
                continue
            patch(pc + 2, 'A %s $%04X at $%04X' % (mn, opnd, pc))
    origins = set()
    for t in taints:
        for pc, tags in t['ptr_hi'].items():
            origins |= set(tags)
    for kind, addr in sorted(origins):
        v = rom[addr & 0x7FFF] if addr >= 0x8000 else None
        if v is None or not (LO >> 8) <= v < (HI >> 8):
            raise SystemExit('pointer origin %s $%04X holds $%02X, not a RAM page' % (kind, addr, v or 0))
        patch(addr, 'B pointer page (%s)' % kind)
    # complete page tables: runs of ROM origins are table slices; extend every run to the longest run's length
    # while the following bytes are RAM pages too (entries the games never used)
    rom_orig = sorted(a for k, a in origins if k == 'rom')
    runs = []
    for a in rom_orig:
        if runs and a == runs[-1][1] + 1:
            runs[-1][1] = a
        else:
            runs.append([a, a])
    longest = max((e - s + 1 for s, e in runs), default=0)
    extended = []
    for s, e in runs:
        a = e + 1
        while a - s < longest and (LO >> 8) <= rom[a & 0x7FFF] < (HI >> 8) and (a & 0x7FFF) not in patches:
            patch(a, 'B table entry not seen in play (completes $%04X-)' % s)
            extended.append(a)
            a += 1
    build.extended = extended
    review = []
    for t in taints:
        for (pc, treg, topd) in t['compares']:
            for mine, other in ((treg, topd), (topd, treg)):
                if mine in origins and other and other[0] in ('imm', 'rom') and other not in origins:
                    v = rom[other[1] & 0x7FFF]
                    review.append('$%04X compares a pointer page with %s $%04X = $%02X' % (pc, other[0], other[1], v))
                    if (LO >> 8) <= v <= (HI >> 8):
                        patch(other[1], 'C compare limit at $%04X' % pc)
    return bytes(out), code, bad, skipped, patches, review, pcs


if __name__ == '__main__':
    rom = open(sys.argv[1], 'rb').read()
    delta = int(sys.argv[2], 0)
    taints = [pickle.load(open(p, 'rb')) for p in sys.argv[4:]]
    out, code, bad, skipped, patches, review, pcs = build(rom, delta, taints)
    open(sys.argv[3], 'wb').write(out)
    n = {'A': 0, 'B': 0, 'C': 0}
    for off, (o, nw, why) in patches.items():
        n[why[0]] += 1
    nbytes = sum(code[pc][2] for pc in code)
    print('code map: %d instructions (%d bytes), executed %d; overlapping instructions: %d' %
          (len(code), nbytes, len(pcs), len(bad)))
    print('patches: %d operands (A), %d pointer pages (B), %d compare limits (C)' % (n['A'], n['B'], n['C']))
    print('operands not patched because instructions overlap:', ' '.join('$%04X' % p for p in skipped) or 'none')
    print('table entries completed (never used in play):', ' '.join('$%04X' % a for a in build.extended) or 'none')
    for r in sorted(set(review)):
        print('review:', r)
    rep = {'delta': delta, 'patches': {'$%04X' % (0x8000 + off): [o, nw, why] for off, (o, nw, why) in sorted(patches.items())},
           'overlapping': ['$%04X' % p for p in sorted(bad)], 'skipped': ['$%04X' % p for p in skipped]}
    json.dump(rep, open(sys.argv[3] + '.json', 'w'), indent=1)
