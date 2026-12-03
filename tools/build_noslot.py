"""Build the no-slot version (NOSLOT_PLAN.md, design A): a loader .prg (src/noslot_loader.asm) with the packed
UI banks, one engine and the glue page, taken from the .crt build (tools/build_crt.py) so both versions carry the
same code. Format of the packed parts: tools/lz.py.
usage: build_noslot.py <3.6|1.5> <out.prg>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm6502 import assemble
from chamsim import load_crt
from lz import compress, decompress
import build_crt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CART, CRAM, BASE = 0x0C0000, 0x0E8000, 0x0F0000
ZPU, ZPE = 0x7C, 0x7D               # pages of the glue's zero-page copies


def chips_of(crt):
    fl = load_crt(crt)
    return lambda b, hi: bytes(fl[b * 0x4000 + (0x2000 if hi else 0):b * 0x4000 + (0x2000 if hi else 0) + 0x2000]), fl


def build(engine):
    crt, gsym, _, _ = build_crt.build()
    assert gsym['ZPU'] == ZPU << 8 and gsym['ZPE'] == ZPE << 8
    chip, fl = chips_of(crt)
    eb = {'3.6': 3, '1.5': 5}[engine]
    glue = bytes(fl[7 * 0x4000:7 * 0x4000 + 0x1000])
    # (kind, target or C64 address, length, data / value / (save, load))
    parts = [
        (3, CART + 0x00000, 0x2000, 0xFF),          # bank 0 ROML (empty)
        (3, CART + 0x02000, 0x2000, 0xFF),          # bank 0 ROMH (empty; Ultimax vectors are set afterwards)
        (3, CART + 0x20000, 0x2000, 0xFF),          # bank 8 ROML: settings log, empty
        (3, CRAM, 0x0100, 0x00),                    # EasyFlash RAM
        (3, BASE + 0x0000, 0x2000, 0x00),           # engine RAM pages $40, $50
        (4, BASE + 0xA000, 0, (ZPU, ZPE)),          # zero page -> engine
        (4, BASE + 0xB000, 0, (ZPE, ZPU)),          # zero page -> UI
        (1, CART + 0x4000, 0x2000, chip(1, 0)),     # UI bank 0 (EasyFlash bank 1)
        (1, CART + 0x6000, 0x2000, chip(1, 1)),
        (1, CART + 0x8000, 0x2000, chip(2, 0)),     # UI bank 1 (EasyFlash bank 2)
        (1, CART + 0xA000, 0x2000, chip(2, 1)),
        (1, BASE + 0x2000, 0x2000, chip(eb, 0)),    # engine image $8000-$FFFF
        (1, BASE + 0x4000, 0x2000, chip(eb, 1)),
        (1, BASE + 0x6000, 0x2000, chip(eb + 1, 0)),
        (1, BASE + 0x8000, 0x2000, chip(eb + 1, 1)),
        (2, 0x7000, 0x1000, glue),                  # glue page, last
    ]
    for kind, tgt, ln, data in parts:           # the window at $E000 is 8 KB; fills count whole pages
        assert kind in (2, 4) or (0 < ln <= 0x2000 and (kind != 3 or ln & 0xFF == 0)), (kind, hex(tgt), ln)
    packed = {}
    for i, p in enumerate(parts):
        if p[0] in (1, 2):
            c = compress(p[3])
            assert decompress(c, len(p[3]))[0] == p[3]
            packed[i] = c

    def table(payload_at):
        lines, at, srcs = [], payload_at, {}
        for i, (kind, tgt, ln, data) in enumerate(parts):
            if kind in (1, 2):
                srcs[i] = at
                p6, p7 = at & 0xFF, at >> 8
                at += len(packed[i])
            elif kind == 3:
                p6, p7 = data, 0
            else:
                p6, p7 = data
            if kind == 2:
                t = [tgt & 0xFF, tgt >> 8, 0]
            else:
                assert tgt & 0xFF == 0
                t = [(tgt >> 8) & 0xFF, (tgt >> 16) & 0xFF, tgt >> 24]
            lines.append('        .byte %d, $%02X, $%02X, $%02X, $%02X, $%02X, $%02X, $%02X' % (
                kind, t[0], t[1], t[2], ln & 0xFF, ln >> 8, p6, p7))
        lines.append('        .byte 0')
        return '\n'.join(lines), at, srcs

    src0 = open(os.path.join(ROOT, 'src', 'noslot_loader.asm'), encoding='utf-8').read()
    assert ';@PARTS' in src0

    def asm_with(payload_at):
        tab, end, srcs = table(payload_at)
        segs, sym = assemble(src0.replace(';@PARTS', tab))
        sym = {k.upper(): v for k, v in sym.items()}
        return segs, sym, end, srcs
    segs, sym, _, _ = asm_with(0x0C00)
    payload_at = sym['LOADER_END']
    segs, sym, end, srcs = asm_with(payload_at)
    assert sym['LOADER_END'] == payload_at
    assert payload_at <= 0x1000, 'loader must stay below $1000 (Ultimax): ends $%04X' % payload_at
    assert end <= 0xD000, 'packed data runs into the I/O area: ends $%04X' % end
    glue_i = len(parts) - 1
    assert srcs[glue_i] >= 0x8000, 'the glue page ($7000) would overwrite packed data not yet used'
    img = bytearray(payload_at - 0x0801)
    for a, b in segs:
        img[a - 0x0801:a - 0x0801 + len(b)] = b
    payload = b''.join(packed[i] for i in sorted(packed))
    assert payload_at + len(payload) == end
    prg = bytes([0x01, 0x08]) + bytes(img) + payload
    info = {'loader_end': payload_at, 'end': end, 'parts': [(i, parts[i][0], len(packed.get(i, b''))) for i in range(len(parts))]}
    return prg, info


if __name__ == '__main__':
    prg, info = build(sys.argv[1])
    open(sys.argv[2], 'wb').write(prg)
    print('%s: %d bytes, loader $0801-$%04X, packed data to $%04X (room to $CFFF: %d bytes)' % (
        sys.argv[2], len(prg), info['loader_end'] - 1, info['end'] - 1, 0xD000 - info['end']))
