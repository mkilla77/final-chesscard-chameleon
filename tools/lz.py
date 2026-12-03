"""Bit-oriented LZ for the no-slot loader's 6502 unpacker (src/noslot_loader.asm, routine unlz). ZX7-like.

The stream mixes whole bytes (literals, offset bytes) with groups of 8 flag/length bits, in the order the unpacker
reads them; bits come MSB first from a byte fetched when the previous group is used up. Read until the output
length (known from the part table) is reached:
  bit 0          literal: the next byte
  bit 1          match: length L >= 2 as Elias gamma of L-1 (z zero bits, a one bit, then z bits; value = 1zzz..),
                 then one byte b: b < $80 -> offset b+1 (1..128);
                 b >= $80 -> 4 more bits h, offset ((b & $7F) << 4 | h) + 129 (129..2176)
The match source is output position - offset; it may overlap the bytes it produces (byte by byte copy).
compress() is an optimal parse (fewest bits) over candidate matches from a hash chain."""
import collections

MAXOFF = 2176
MAXLEN = 0xFFFF


def gamma_bits(n):
    return 2 * (n.bit_length() - 1) + 1


def off_bits(off):
    return 8 if off <= 128 else 12


def compress(data, chain=1024):
    n = len(data)
    heads = collections.defaultdict(list)
    cands = [[] for _ in range(n)]
    for i in range(n - 1):
        key = data[i:i + 2]
        best = 1
        for j in reversed(heads[key][-chain:]):
            off = i - j
            if off > MAXOFF:
                break
            k, lim = 0, min(MAXLEN, n - i)
            while k < lim and data[j + k] == data[i + k]:
                k += 1
            if k > best:
                best = k
                cands[i].append((k, off))
        heads[key].append(i)
    INF = 1 << 60
    cost = [INF] * (n + 1)
    choice = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best, ch = 9 + cost[i + 1], None
        for k, off in cands[i]:
            ob = off_bits(off)
            for L in range(2, k + 1):
                c = 1 + gamma_bits(L - 1) + ob + cost[i + L]
                if c < best:
                    best, ch = c, (L, off)
        cost[i], choice[i] = best, ch
    w = _Writer()
    i = 0
    while i < n:
        ch = choice[i]
        if ch is None:
            w.bit(0)
            w.byte(data[i])
            i += 1
        else:
            L, off = ch
            w.bit(1)
            v = L - 1
            z = v.bit_length() - 1
            for _ in range(z):
                w.bit(0)
            w.bit(1)
            for b in range(z - 1, -1, -1):
                w.bit((v >> b) & 1)
            if off <= 128:
                w.byte(off - 1)
            else:
                x = off - 129
                w.byte(0x80 | (x >> 4))
                for b in range(3, -1, -1):
                    w.bit((x >> b) & 1)
            i += L
    return bytes(w.out)


class _Writer:
    def __init__(self):
        self.out = bytearray()
        self.pos = None
        self.left = 0

    def bit(self, b):
        if self.left == 0:
            self.pos = len(self.out)
            self.out.append(0)
            self.left = 8
        self.left -= 1
        if b:
            self.out[self.pos] |= 1 << self.left

    def byte(self, b):
        self.out.append(b)


def decompress(stream, n):
    """Reference decoder: reads the stream exactly as the 6502 routine does."""
    out = bytearray()
    st = {'p': 0, 'bits': 0x80}

    def getbyte():
        b = stream[st['p']]
        st['p'] += 1
        return b

    def getbit():
        a = st['bits'] << 1
        c = a >> 8
        a &= 0xFF
        if a == 0:
            a = getbyte()
            c = a >> 7
            a = ((a << 1) | 1) & 0xFF
        st['bits'] = a
        return c
    while len(out) < n:
        if not getbit():
            out.append(getbyte())
            continue
        z = 0
        while not getbit():
            z += 1
        v = 1
        for _ in range(z):
            v = (v << 1) | getbit()
        L = v + 1
        b = getbyte()
        if b < 0x80:
            off = b + 1
        else:
            x = b & 0x7F
            for _ in range(4):
                x = (x << 1) | getbit()
            off = x + 129
        for _ in range(L):
            out.append(out[-off])
    assert len(out) == n, 'decoded %d of %d' % (len(out), n)
    return bytes(out), st['p']


if __name__ == '__main__':
    import sys, zlib
    for path in sys.argv[1:]:
        d = open(path, 'rb').read()
        c = compress(d)
        r, used = decompress(c, len(d))
        assert r == d and used == len(c)
        print('%s: %d -> %d (%.1f%%), zlib %d' % (path, len(d), len(c), 100 * len(c) / len(d), len(zlib.compress(d, 9))))
