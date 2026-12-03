"""Copy the EasyFlash flash driver (EAPI) out of an EasyFlash .crt into roms/.

usage: eapi_extract.py <easyflash.crt> [out.bin]

EasyFlash cartridges made with the EasyFlash tools carry EAPI in bank 0, ROMH, at offset $1800 ("00:1:1800"): $300
bytes starting with "eapi" and the driver's name. The port needs the "Am/M29F040 V1.4" driver; the Chameleon
replaces it with its own when it loads the .crt, but the image must contain one.
"""
import sys, os, struct, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROMS

WANT = 'e9e62503c2a5ad0ea66161a1a1049210cd09fe75'


def eapi_from_crt(data):
    assert data[:16] == b'C64 CARTRIDGE   ', 'not a .crt file'
    off = struct.unpack('>I', data[0x10:0x14])[0]
    while off + 16 <= len(data):
        size = struct.unpack('>I', data[off + 4:off + 8])[0]
        bank, addr, length = struct.unpack('>HHH', data[off + 10:off + 16])
        chip = data[off + 16:off + 16 + length]
        if bank == 0 and addr in (0xA000, 0xE000) and chip[0x1800:0x1804] == b'eapi':
            return chip[0x1800:0x1B00]
        off += size
    return None


if __name__ == '__main__':
    eapi = eapi_from_crt(open(sys.argv[1], 'rb').read())
    if eapi is None:
        sys.exit('no EAPI found at 00:1:1800 in %s' % sys.argv[1])
    name = ''.join(chr(c - 0x80) if 0xC1 <= c <= 0xDA else chr(c + 0x20) if 0x41 <= c <= 0x5A
                   else chr(c) if 0x20 <= c < 0x7F else '?'
                   for c in eapi[4:24].split(b'\0')[0])          # PETSCII (shifted): $C1-$DA upper, $41-$5A lower
    h = hashlib.sha1(eapi).hexdigest()
    out = sys.argv[2] if len(sys.argv) > 2 else ROMS + 'eapi_am29f040_v1.4.bin'
    if h != WANT:
        sys.exit('found EAPI "%s", SHA-1 %s, but the port was built with %s (Am/M29F040 V1.4); not written'
                 % (name, h, WANT))
    open(out, 'wb').write(eapi)
    print('%s: EAPI "%s" ($300 bytes), SHA-1 matches' % (out, name))
