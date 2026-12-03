"""Build the no-slot step 1 probe (src/probe_ef.asm) as a .prg: adds the screen-code strings and variables.
usage: build_probe.py <out.prg>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm6502 import assemble

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STRINGS = [
    ('s_title', 'TFCC PORT - CHAMELEON EASYFLASH PROBE'),
    ('s_nocham', 'NO CHAMELEON FOUND'),
    ('s_core', 'CORE VERSION ($D0FE): '),
    ('s_crt', 'CARTRIDGE TYPE NOW ($D0F0): '),
    ('s_s12', 'SLOT $12 (CART RAM): '),
    ('s_s13', 'SLOT $13 (CART ROM): '),
    ('s_new', 'SET EASYFLASH, $D0F0 READS: '),
    ('s_ult', 'STARTS IN ULTIMAX: '),
    ('s_ram', 'CART RAM $DF00, BYTES OK: '),
    ('s_rampg', 'CART RAM IN SLOT $12 PAGE: '),
    ('s_off', 'ROM OFF, $8000 IS C64 RAM: '),
    ('s_back', 'CARTRIDGE TYPE PUT BACK: '),
    ('s_end', 'DONE. PLEASE PHOTOGRAPH, THEN RESET.'),
    ('s_pass', ' PASS'), ('s_fail', ' FAIL'), ('s_yes', ' YES'), ('s_no', ' NO'),
]
TEXTS = [('t_b0l', 'BANK 0 LOW'), ('t_b0h', 'BANK 0 HIGH'), ('t_b1l', 'BANK 1 LOW'), ('t_b1h', 'BANK 1 HIGH')]
VARS = [('ROW', 1), ('LPOS', 1), ('TX', 1), ('CORE', 1), ('OLDCRT', 1), ('NEWCRT', 1), ('OLD12', 8), ('ULT', 2),
        ('RAMPG', 1), ('R_OFF', 1), ('R_B0L', 16), ('R_B0H', 16), ('R_B1L', 16), ('R_B1H', 16), ('R_RAM', 16),
        ('LBUF', 40)]


def scr(text):
    out = []
    for ch in text:
        c = ord(ch)
        out.append(c - 0x40 if 0x41 <= c <= 0x5A else c)
    return out


def data_src():
    lines = []
    for name, text in STRINGS:
        lines.append('%s:\n        .byte %s' % (name, ', '.join('$%02X' % b for b in scr(text) + [0xFF])))
    for name, text in TEXTS:
        lines.append('%s:\n        .byte %s' % (name, ', '.join('$%02X' % b for b in scr(text.ljust(16)))))
    for name, n in VARS:
        lines.append('%s:\n        .byte %s' % (name, ', '.join(['0'] * n)))
    return '\n'.join(lines) + '\nPROBE_END:\n'


def build():
    src = open(os.path.join(ROOT, 'src', 'probe_ef.asm'), encoding='utf-8').read()
    assert ';@STRINGS' in src
    src = src.replace(';@STRINGS', data_src())
    segs, sym = assemble(src)
    lo = min(a for a, b in segs)
    hi = max(a + len(b) for a, b in segs)
    assert lo == 0x0801 and hi <= 0x1000, 'probe must fit $0801-$0FFF (Ultimax shows only $0000-$0FFF): $%04X' % hi
    img = bytearray(hi - lo)
    for a, b in segs:
        img[a - lo:a - lo + len(b)] = b
    return bytes([lo & 0xFF, lo >> 8]) + bytes(img), {k.upper(): v for k, v in sym.items()}, hi


if __name__ == '__main__':
    prg, sym, hi = build()
    open(sys.argv[1], 'wb').write(prg)
    print('%s: %d bytes, $0801-$%04X' % (sys.argv[1], len(prg), hi - 1))
