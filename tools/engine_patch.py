"""Build the port engine image from a relocated card ROM and src/engine_patch.asm.

usage: engine_patch.py <relocated.bin> <original.bin> <out_engine.bin> <helpers.asm> <out_helpers.bin>
Writes also <out_engine.bin>.json with the cycle-cost table used for timing-exact verification (patch sites plus
the given helpers: labels ending in _N cost their natural cycles, other helper instructions nothing).

Every patch site is checked: the bytes it replaces must be the expected instructions.
The ROM checksum (16-bit word sum over $8000-$FFFF, checked by command 22) is kept equal to the original's by
adjusting the word at $FFE6.
"""
import sys, json
sys.path.insert(0, __file__.replace('\\', '/').rsplit('/', 1)[0])
from asm6502 import assemble
from m65 import table, disasm_one

SRC = __file__.replace('\\', '/').rsplit('/', 2)[0] + '/src/engine_patch.asm'

# site: (expected original instructions, cycles to charge at the site instruction, cycles for the rest of the span)
SITES = {
    0xFE1C: (['STA $5FF8' if False else 'STA $7FF8'], None), 0xFE79: (['STA $7FF8'], None), 0xFE9B: (['STA $7FF8'], None),
    0xFEB1: (['STA $7FF8'], None), 0xFEE5: (['STX $7FF8'], None), 0xFF14: (['STA $7FF8'], None),
    0xFF2F: (['STA $7FF8'], None), 0xFF39: (['STA $7FF8'], None), 0xFF47: (['STA $7FF8'], None),
    0xFDD7: (['PHX', 'PHY', 'CMP #$FE'], 8),
    0xFE27: (['PLY', 'PLX', 'PLA', 'RTI'], 18),
    0xFED7: (['PLX', 'TAY', 'RTS'], 12),
    0xFEA4: (['CPX #$00', 'BNE $FEA4'], 0), 0xFEBF: (['CPX #$00', 'BNE $FEBF'], 0),
    0xFEE8: (['CPX #$00', 'BNE $FEE8'], 0), 0xFF17: (['CPX #$00', 'BNE $FF17'], 0),
    0xFF7C: (['LDA $5F8B', 'BEQ $FF7C'], 0),
    0x8008: (['LDA $05', 'BEQ $8008'], 0),
    0xFF32: (['JMP $FF32'], 3),
    0xFE37: (['STX $5F8A', 'STY $5F8B'], 8),
    0xFE41: (['STX $00', 'STY $01'], 6), 0xFE86: (['STX $00', 'STY $01'], 6),
    0xFD33: (['LDA #$00', 'STA $00'], None),
    0xFD6A: (['STY $00'], None), 0xFD6C: (['STY $01'], None), 0xFD6F: (['LDA $00'], None), 0xFD73: (['STA $00'], None),
    0xFD76: (['LDA $01'], None), 0xFD7A: (['STA $01'], None), 0xFD83: (['LDA $00'], None), 0xFD85: (['ORA $01'], None),
    0xFE5F: (['STA ($00),Y'], None), 0xFE64: (['INC $01'], None), 0xFE95: (['LDA ($00),Y'], None),
    0xFEAA: (['LDA ($00),Y'], None), 0xFEBD: (['INC $01'], None),
    0xFF4A: (['LDX #$FF'], None),
}


def word_sum(img):
    lo = hi = 0
    for a in range(0, 0x8000, 2):
        t = lo + img[a]
        lo, c = t & 0xFF, t >> 8
        hi = (hi + img[a + 1] + c) & 0xFF
    return hi << 8 | lo


def build(reloc, orig, helpers_src):
    tab = table(True)
    img = bytearray(reloc)
    mem = lambda a: img[a & 0x7FFF] if a & 0x8000 else 0
    segs, sym = assemble(open(SRC, encoding='utf-8').read())
    cost = {}
    seg_at = {a: b for a, b in segs}
    for site, (expect, charge) in SITES.items():
        if site not in seg_at:
            raise SystemExit('site $%04X missing in source' % site)
        pc, span = site, 0
        for want in expect:
            mn, mode, ln, op, text = disasm_one(mem, pc, tab)
            if text != want:
                raise SystemExit('site $%04X: expected %s at $%04X, found %s' % (site, want, pc, text))
            pc += ln
            span += ln
        new = seg_at[site]
        if len(new) > span:
            raise SystemExit('site $%04X: patch %d bytes > replaced %d bytes' % (site, len(new), span))
        if charge is not None:
            cost[site] = charge
            first_len = disasm_one(lambda x: new[x - site] if site <= x < site + len(new) else 0, site, tab)[2]
            for k in range(site + first_len, site + len(new)):
                cost[k] = 0
    for a, b in segs:
        if a < 0x8000:
            raise SystemExit('unexpected segment at $%04X' % a)
        img[a - 0x8000:a - 0x8000 + len(b)] = b
    extra = set(seg_at) - set(SITES)
    if extra:
        raise SystemExit('patches without a site check: ' + ' '.join('$%04X' % a for a in sorted(extra)))
    # helpers: one 256-byte block at $7E00
    hsegs, hsym = assemble(open(helpers_src, encoding='utf-8').read())
    helpers = bytearray([0xEA] * 0x100)
    for a, b in hsegs:
        if not 0x7E00 <= a and a + len(b) <= 0x7F00:
            raise SystemExit('helper segment outside $7E00-$7EFF: $%04X' % a)
        helpers[a - 0x7E00:a - 0x7E00 + len(b)] = b
    natural = {v for k, v in hsym.items() if k.upper().endswith('_N')}
    t0 = table(False)
    for a, b in hsegs:
        pc = a
        hm = lambda x: helpers[x - 0x7E00] if 0x7E00 <= x < 0x7F00 else 0
        while pc < a + len(b):
            mn, mode, ln, op, text = disasm_one(hm, pc, t0)
            if pc not in natural:
                cost[pc] = 0
            pc += ln
    # checksum: keep the original's word sum
    want = word_sum(orig)
    img[0x7FE6] = img[0x7FE7] = 0
    s = word_sum(img)
    adj = (want - s) & 0xFFFF
    img[0x7FE6], img[0x7FE7] = adj & 0xFF, adj >> 8
    assert word_sum(img) == want
    return bytes(img), bytes(helpers), cost, sym


if __name__ == '__main__':
    reloc = open(sys.argv[1], 'rb').read()
    orig = open(sys.argv[2], 'rb').read()
    img, helpers, cost, sym = build(reloc, orig, sys.argv[4])
    open(sys.argv[3], 'wb').write(img)
    open(sys.argv[5], 'wb').write(helpers)
    json.dump({'cost': {'%04X' % k: v for k, v in sorted(cost.items())},
               'symbols': {k: '%04X' % v for k, v in sorted(sym.items())}}, open(sys.argv[3] + '.json', 'w'), indent=1)
    print('engine image written; helper block $7E00-$7EFF; checksum word $FFE6 = $%02X%02X' % (img[0x7FE7], img[0x7FE6]))
    print('bytes changed vs relocated ROM:', sum(1 for a, b in zip(img, reloc) if a != b))
