"""Apply a relocation patch list (patches/reloc_<ver>.json) to an original card ROM.

usage: reloc_apply.py <brom.bin> <patches.json> <out.bin>

The lists were made by reloc.py from the taint analysis (taint_run.py, which plays games in the two-CPU simulation):
every operand and table byte that points into the engine's RAM $0200-$1FFF, moved by "delta" pages. Each entry is
"$addr": [old byte, new byte, why]. The old byte must match, so a different ROM dump is refused.
"""
import sys, json


def apply(rom, patches):
    out = bytearray(rom)
    for key, (old, new, why) in patches['patches'].items():
        off = int(key[1:], 16) - 0x8000
        if rom[off] != old:
            raise SystemExit('ROM differs from the one the patch list was made for at %s (%s)' % (key, why))
        out[off] = new
    return bytes(out)


if __name__ == '__main__':
    rom = open(sys.argv[1], 'rb').read()
    assert len(rom) == 0x8000, 'card ROM must be 32 KB'
    patches = json.load(open(sys.argv[2], encoding='utf-8'))
    open(sys.argv[3], 'wb').write(apply(rom, patches))
    print('%s: %d bytes relocated by $%02X pages' % (sys.argv[3], len(patches['patches']), patches['delta']))
