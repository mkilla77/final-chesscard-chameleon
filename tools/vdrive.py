"""A virtual 1541 for the Chameleon simulation, at the KERNAL serial-bus level: traps the jump-table entries the
ChessCard UI calls (LISTEN, SECOND, CIOUT, UNLSN, TALK, TKSA, ACPTR, UNTLK) and serves them from a .d64.
Reads: files by name (wildcards * and ?), the directory "$" as the 1541 sends it (a BASIC listing), the error
channel 15. Writes (secondary 1, or ",W"): kept in memory and listed in the directory; "S:name" scratches.
attach(system, d64_path, device=8) installs it; the drive answers at once (no timing)."""
import fnmatch

SPT = [0] + [21] * 17 + [19] * 7 + [18] * 6 + [17] * 5          # sectors per track, tracks 1-35


def ts_offset(t, s):
    return (sum(SPT[1:t]) + s) * 256


class D64:
    def __init__(self, data):
        self.d = bytearray(data)
        self.files = {}                                            # name bytes -> (type, data)
        self.order = []
        t, s = 18, 1
        seen = set()
        while t and (t, s) not in seen:
            seen.add((t, s))
            blk = self.d[ts_offset(t, s):ts_offset(t, s) + 256]
            for e in range(8):
                ent = blk[e * 32:e * 32 + 32]
                ftype = ent[2]
                if ftype & 0x07 == 0 or not ftype & 0x80:
                    continue
                name = bytes(ent[5:21]).rstrip(b'\xa0')
                self.files[name] = (ftype, self.read_chain(ent[3], ent[4]))
                self.order.append(name)
            t, s = blk[0], blk[1]
        self.disk_name = bytes(self.d[ts_offset(18, 0) + 0x90:ts_offset(18, 0) + 0xA0]).rstrip(b'\xa0')
        self.disk_id = bytes(self.d[ts_offset(18, 0) + 0xA2:ts_offset(18, 0) + 0xA4])

    def read_chain(self, t, s):
        out = bytearray()
        seen = set()
        while t and (t, s) not in seen:
            seen.add((t, s))
            blk = self.d[ts_offset(t, s):ts_offset(t, s) + 256]
            if blk[0]:
                out += blk[2:256]
            else:
                out += blk[2:blk[1] + 1]
            t, s = blk[0], blk[1]
        return bytes(out)

    def find(self, pattern):
        pat = pattern.decode('latin1')
        for name in self.order:
            if fnmatch.fnmatchcase(name.decode('latin1'), pat):
                return name
        return None

    def listing(self, pattern=b'*'):
        """The directory as the 1541 sends it for LOAD"$": a BASIC program at $0401."""
        lines = []
        hdr = b'\x12"' + self.disk_name.ljust(16) + b'" ' + self.disk_id + b' 2A'
        lines.append((0, hdr))
        types = {1: b'SEQ', 2: b'PRG', 3: b'USR', 4: b'REL', 0: b'DEL'}
        pat = pattern.decode('latin1')
        for name in self.order:
            if not fnmatch.fnmatchcase(name.decode('latin1'), pat):
                continue
            ftype, data = self.files[name]
            blocks = (len(data) + 253) // 254
            q = b'"' + name + b'"'
            pad = b' ' * (3 - len(str(blocks)) + 1)
            lines.append((blocks, pad + q.ljust(18) + b' ' + types.get(ftype & 7, b'???')))
        lines.append((max(0, 664 - sum((len(self.files[n][1]) + 253) // 254 for n in self.order)), b'BLOCKS FREE.'))
        out = bytearray([0x01, 0x04])
        addr = 0x0401
        for num, text in lines:
            addr += 4 + len(text) + 1
            out += bytes([addr & 0xFF, addr >> 8, num & 0xFF, num >> 8]) + text + b'\x00'
        out += b'\x00\x00'
        return bytes(out)


class VDrive:
    def __init__(self, s, d64, device=8):
        self.s, self.disk, self.dev = s, d64, device
        self.listening = self.talking = False
        self.sa = None                                             # secondary address of the current listen/talk
        self.opening = None                                        # channel being opened (name bytes follow)
        self.name = bytearray()
        self.chan = {}                                             # channel -> {'mode': 'r'/'w', 'data', 'pos', 'name'}
        self.status = b'73,CBM DOS V2.6 1541,00,00\r'
        self.cmd = bytearray()
        self.log = []

    # ---- KERNAL entry points (registers in, A/ST out, then RTS)
    def ret(self, a=None):
        c = self.s.cpu
        if a is not None:
            c.a = a
        c.p &= ~1
        lo = c.pull()
        hi = c.pull()
        c.pc = ((hi << 8) | lo) + 1 & 0xFFFF

    def st(self, v, set_bits=True):
        self.s.ram[0x90] = (self.s.ram[0x90] | v) if set_bits else v

    def LISTEN(self, s):
        dev = s.cpu.a & 0x1F
        self.st(0, False)
        if dev != self.dev:
            self.st(0x80)                                          # device not present
            self.listening = False
        else:
            self.listening, self.talking = True, False
        self.log.append(('LISTEN', dev))
        self.ret()

    def SECOND(self, s):
        sa = s.cpu.a
        self.log.append(('SECOND', sa))
        if self.listening:
            ch = sa & 0x0F
            if sa & 0xF0 == 0xF0:
                self.opening, self.name = ch, bytearray()
            elif sa & 0xF0 == 0xE0:
                self.close(ch)
            else:
                self.sa = ch
        self.ret()

    def CIOUT(self, s):
        b = s.cpu.a
        if self.listening:
            if self.opening is not None:
                self.name.append(b)
            elif self.sa == 15:
                self.cmd.append(b)
            elif self.sa in self.chan and self.chan[self.sa]['mode'] == 'w':
                self.chan[self.sa]['data'].append(b)
        self.ret()

    def UNLSN(self, s):
        self.log.append(('UNLSN',))
        if self.opening is not None:
            self.open(self.opening, bytes(self.name))
            self.opening = None
        elif self.sa == 15 and self.cmd:
            self.command(bytes(self.cmd).rstrip(b'\r'))
            self.cmd = bytearray()
        self.listening = False
        self.sa = None
        self.ret()

    def TALK(self, s):
        dev = s.cpu.a & 0x1F
        self.st(0, False)
        if dev != self.dev:
            self.st(0x80)
            self.talking = False
        else:
            self.talking, self.listening = True, False
        self.log.append(('TALK', dev))
        self.ret()

    def TKSA(self, s):
        self.sa = s.cpu.a & 0x0F
        self.log.append(('TKSA', s.cpu.a))
        self.ret()

    def ACPTR(self, s):
        if not self.talking:
            self.st(0x02)
            self.ret(0)
            return
        if self.sa == 15:
            data, pos = self.status, self.chan.setdefault(15, {'mode': 'r', 'pos': 0})['pos']
            ch = self.chan[15]
        else:
            ch = self.chan.get(self.sa)
            if ch is None or ch['mode'] != 'r':
                self.st(0x42)                                      # EOI + read timeout
                self.ret(0x0D)
                return
            data, pos = ch['data'], ch['pos']
        if pos >= len(data):
            self.st(0x42)
            self.ret(0x0D)
            return
        b = data[pos]
        ch['pos'] = pos + 1
        if pos + 1 == len(data):
            self.st(0x40)                                          # EOI on the last byte
            if self.sa == 15:
                self.status = b'00, OK,00,00\r'
                ch['pos'] = 0
        self.ret(b)

    def UNTLK(self, s):
        self.talking = False
        self.sa = None
        self.ret()

    # ---- DOS
    def open(self, ch, name):
        self.log.append(('OPEN', ch, name))
        if ch == 15:
            if name:
                self.command(name.rstrip(b'\r'))
            return
        parts = name.split(b',')
        fname = parts[0]
        write = ch == 1 or (len(parts) > 2 and parts[2][:1] in (b'W', b'A')) or (len(parts) > 1 and parts[1][:1] == b'W')
        replace = fname.startswith(b'@')
        if b':' in fname:
            fname = fname.split(b':', 1)[1]
        if not write and fname.startswith(b'$'):
            pat = fname[1:].split(b':', 1)[1] if b':' in fname[1:] else b'*'
            self.chan[ch] = {'mode': 'r', 'data': self.disk.listing(pat or b'*'), 'pos': 0, 'name': b'$'}
            self.status = b'00, OK,00,00\r'
            return
        if write:
            if self.disk.find(fname) is not None and not replace:
                self.status = b'63,FILE EXISTS,00,00\r'
                self.chan[ch] = {'mode': 'x'}
                return
            self.chan[ch] = {'mode': 'w', 'data': bytearray(), 'name': fname}
            self.status = b'00, OK,00,00\r'
            return
        found = self.disk.find(fname)
        if found is None:
            self.status = b'62,FILE NOT FOUND,00,00\r'
            self.chan[ch] = {'mode': 'x'}
            return
        self.chan[ch] = {'mode': 'r', 'data': self.disk.files[found][1], 'pos': 0, 'name': found}
        self.status = b'00, OK,00,00\r'

    def close(self, ch):
        c = self.chan.pop(ch, None)
        self.log.append(('CLOSE', ch, c and c.get('name')))
        if c and c['mode'] == 'w':
            if c['name'] not in self.disk.files:
                self.disk.order.append(c['name'])
            self.disk.files[c['name']] = (0x82, bytes(c['data']))

    def command(self, cmd):
        self.log.append(('CMD', cmd))
        if cmd[:1] == b'S' and b':' in cmd:
            pat = cmd.split(b':', 1)[1]
            n = 0
            while True:
                f = self.disk.find(pat)
                if f is None:
                    break
                del self.disk.files[f]
                self.disk.order.remove(f)
                n += 1
            self.status = b'01, FILES SCRATCHED,%02d,00\r' % n
        else:
            self.status = b'00, OK,00,00\r'


ENTRIES = {0xFFB1: 'LISTEN', 0xFF93: 'SECOND', 0xFFA8: 'CIOUT', 0xFFAE: 'UNLSN', 0xFFB4: 'TALK', 0xFF96: 'TKSA',
           0xFFA5: 'ACPTR', 0xFFAB: 'UNTLK'}


def attach(s, d64_path, device=8):
    vd = VDrive(s, D64(open(d64_path, 'rb').read()), device)

    def guard(fn):
        # only when the KERNAL ROM is what the CPU sees there (in the engine's turn $E000-$FFFF is its own code)
        def call(sysm):
            if sysm.cfg()[1] and sysm.ef_mode & 3 != 1:
                fn(sysm)
        return call
    for addr, name in ENTRIES.items():
        s.kernal_traps[addr] = guard(getattr(vd, name))
    return vd


if __name__ == '__main__':
    import sys
    d = D64(open(sys.argv[1], 'rb').read())
    print(d.disk_name, d.disk_id, len(d.files), 'files')
    lst = d.listing()
    print(len(lst), 'byte listing;', [n.decode('latin1') for n in d.order[:6]])
