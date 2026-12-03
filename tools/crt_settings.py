"""Show what an EasyFlash .crt of the port holds: its CHIP packets and the saved-settings log in bank 8 ROML
(src/settings_v1.asm). For checking a .crt that the Chameleon wrote back to the SD card.
usage: crt_settings.py <crt> [original crt to compare with]"""
import sys, struct, os

MARK, RLEN = 0x53, 39


def chips(data):
    out = []
    off = struct.unpack('>I', data[0x10:0x14])[0]
    while off + 16 <= len(data):
        size = struct.unpack('>I', data[off + 4:off + 8])[0]
        ctype, bank, addr, ln = struct.unpack('>HHHH', data[off + 8:off + 16])
        out.append((bank, addr, ln, data[off + 16:off + 16 + ln]))
        if size == 0:
            break
        off += size
    return out


def main():
    data = open(sys.argv[1], 'rb').read()
    print('%s: %d bytes, header "%s", hardware type %d, EXROM %d GAME %d, name %r' % (
        os.path.basename(sys.argv[1]), len(data), data[:16].decode('latin1').strip(),
        struct.unpack('>H', data[0x16:0x18])[0], data[0x18], data[0x19], data[0x20:0x40].rstrip(b'\0')))
    cs = chips(data)
    print('CHIP packets: %d: %s' % (len(cs), ' '.join('%d%s' % (b, 'L' if a == 0x8000 else 'H') for b, a, l, d in cs)))
    b0h = [d for b, a, l, d in cs if b == 0 and a != 0x8000]
    if b0h:
        e = b0h[0][0x1800:0x1814]
        print('00:1:1800: %s %r' % (e[:4].hex(), e[4:20].split(b'\0')[0]))
    b8 = [d for b, a, l, d in cs if b == 8 and a == 0x8000]
    if not b8:
        print('no bank 8 ROML: no saved settings in this file')
    else:
        d = b8[0]
        used = valid = 0
        last = None
        for k in range(len(d) // 64):
            s = d[64 * k:64 * k + 64]
            if s == bytes([0xFF] * 64):
                continue
            used += 1
            ok = (s[0] == MARK and s[1:6] == b'TCCM2' and s[38] == sum(s[1:38]) & 0xFF)
            if ok:
                valid += 1
                last = (k, s)
        print('bank 8 ROML: %d slots used, %d valid' % (used, valid))
        if last:
            k, s = last
            zp = {0x33 - i: s[6 + i] for i in range(20)}
            zp.update({0x62: s[26], 0x61: s[27], 0x65: s[28], 0x06: s[29]})
            zp.update({0x6F - i: s[30 + i] for i in range(8)})
            print('last valid slot %d: %s' % (k, s[:RLEN].hex()))
            print('  preset level byte $69 = %d (seconds per move for the "SECS / MOVE" presets)' % zp[0x69])
    if len(sys.argv) > 2:
        orig = open(sys.argv[2], 'rb').read()
        oc = {(b, a): d for b, a, l, d in chips(orig)}
        nc = {(b, a): d for b, a, l, d in cs}
        for key in sorted(set(oc) | set(nc)):
            if oc.get(key) != nc.get(key):
                o, n = oc.get(key), nc.get(key)
                if o is None or n is None:
                    print('bank %d%s: only in %s' % (key[0], 'L' if key[1] == 0x8000 else 'H', 'original' if n is None else 'this file'))
                else:
                    diff = [i for i in range(min(len(o), len(n))) if o[i] != n[i]]
                    print('bank %d%s differs: %d bytes, first at offset $%04X' % (
                        key[0], 'L' if key[1] == 0x8000 else 'H', len(diff), diff[0] if diff else 0))


main()
