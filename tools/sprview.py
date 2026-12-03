"""Line/cycle-timed sprite renderer for the Chameleon simulation.

record(s): log one frame of VIC sprite register writes and sprite pointer writes ($07F8-$07FF) with cycle times.
render(s, rec, path): draw the bitmap screen plus sprites the way a VIC-II would show them with those write times:
  - sprite DMA starts when MxE is set and Y matches the raster line (checked at cycle 55 of that line)
  - the data for raster line L is fetched with the pointer valid at cycle 58+2k of line L-1 (sprites 0-2)
    or cycle 1+2(k-3) of line L (sprites 3-7); 3 bytes per line, 21 lines, then DMA stops
  - colour and X are taken at the time the sprite is drawn on the line (about cycle 12 + X/8)
Returns per-band counts of sprite lines drawn with pointer/colour/X values from the next band ('early' writes)."""
import struct, zlib, bisect
from cosim import PAL_CYCLES_LINE as CL

PAL = [(0, 0, 0), (255, 255, 255), (136, 57, 50), (103, 182, 189), (139, 63, 150), (85, 160, 73), (64, 49, 141),
       (191, 206, 114), (139, 84, 41), (87, 66, 0), (184, 105, 98), (80, 80, 80), (120, 120, 120), (148, 224, 137),
       (120, 105, 196), (159, 159, 159)]
SPR_REGS = set(range(0xD000, 0xD02F))


def record(s, cycles, io_extra=3):
    """Run `cycles` and log (time, addr, value) of sprite register and pointer writes. The time is the start of the
    writing instruction plus io_extra (the write is the instruction's last cycle)."""
    log = []
    w0 = s.cpu.write

    def wlog(a, v):
        if (0xD000 <= a <= 0xD02E and s.cfg()[2] and s.ef_mode & 3 != 1 and (s.cfg()[0] or s.cfg()[1])) \
                or 0x07F8 <= a <= 0x07FF:
            log.append((s.cycles + io_extra, a, v))
        w0(a, v)
    start = s.cycles
    regs0 = {a: s.vic[a & 0x3F] for a in SPR_REGS}
    ptr0 = {a: s.ram[a] for a in range(0x07F8, 0x0800)}
    s.cpu.write = wlog
    s.run(cycles)
    s.cpu.write = w0
    return {'start': start, 'end': s.cycles, 'regs0': regs0, 'ptr0': ptr0, 'log': log}


class Timeline:
    def __init__(self, init, log):
        self.t = {a: [-1] for a in init}
        self.v = {a: [init[a]] for a in init}
        for c, a, v in log:
            if a in self.t:
                self.t[a].append(c)
                self.v[a].append(v)

    def at(self, a, c):
        i = bisect.bisect_right(self.t[a], c) - 1
        return self.v[a][i]


def render(s, rec, path=None, frame_start=None):
    vic, ram = s.vic, s.ram
    bank = (3 - (s.cia2.pra | ~s.cia2.ddra) & 3) * 0x4000
    d018 = vic[0x18]
    scr = bank + ((d018 >> 4) & 15) * 0x400

    def vread(a):
        a &= 0xFFFF
        if (a & 0x7000) == 0x1000 and (a & 0xC000) in (0x0000, 0x8000):
            return s.char[a & 0x0FFF]
        return ram[a]
    init = dict(rec['regs0'])
    init.update(rec['ptr0'])
    tl = Timeline(init, rec['log'])
    W, H = 320, 200
    col = [[0] * W for _ in range(H)]
    fg = [[False] * W for _ in range(H)]
    bmp = vic[0x11] & 0x20
    for cy in range(25):
        for cx in range(40):
            sc = vread(scr + cy * 40 + cx)
            for r in range(8):
                if bmp:
                    b = vread(bank + (0x2000 if d018 & 8 else 0) + (cy * 40 + cx) * 8 + r)
                else:
                    b = vread(bank + ((d018 >> 1) & 7) * 0x800 + sc * 8 + r)
                for x in range(8):
                    on = (b >> (7 - x)) & 1
                    y, xx = cy * 8 + r, cx * 8 + x
                    if bmp:
                        col[y][xx] = (sc >> 4) if on else (sc & 15)
                    else:
                        col[y][xx] = s.color[cy * 40 + cx] if on else vic[0x21] & 15
                    fg[y][xx] = bool(on)
    # frame timing: raster line 0 of the frame that starts after rec['start']
    f0 = frame_start if frame_start is not None else (rec['start'] // (CL * 312) + 1) * CL * 312
    dma = [False] * 8
    mc = [0] * 8
    ptr_at_start = [0] * 8
    sprite_px = [[None] * W for _ in range(H)]
    early = {}
    for L in range(1, 312):
        base = f0 + L * CL
        prev = base - CL
        for k in range(8):
            bit = 1 << k
            # DMA start check at cycle 55 of the previous line
            if not dma[k]:
                c = prev + 55
                if tl.at(0xD015, c) & bit and tl.at(0xD001 + 2 * k, c) == (L - 1) & 0xFF:
                    dma[k] = True
                    mc[k] = 0
            if not dma[k]:
                continue
            tf = prev + 58 + 2 * k if k < 3 else base + 1 + 2 * (k - 3)
            p = tl.at(0x07F8 + k, tf)
            if mc[k] == 0:
                ptr_at_start[k] = p
            data = [vread(bank + p * 64 + mc[k] + j) for j in range(3)]
            mc[k] += 3
            if mc[k] >= 63:
                dma[k] = False
            y = L - 51
            if not 0 <= y < H:
                continue
            x0 = tl.at(0xD000 + 2 * k, base + 12) | ((tl.at(0xD010, base + 12) >> k & 1) << 8)
            td = base + 12 + x0 // 8
            X = tl.at(0xD000 + 2 * k, td) | ((tl.at(0xD010, td) >> k & 1) << 8)
            c = tl.at(0xD027 + k, td) & 15
            if p != ptr_at_start[k] or X != x0:
                early[(L, k)] = (p, ptr_at_start[k], X, x0)
            mcm = tl.at(0xD01C, td) >> k & 1
            xexp = tl.at(0xD01D, td) >> k & 1
            behind = tl.at(0xD01B, td) >> k & 1
            m0, m1 = tl.at(0xD025, td) & 15, tl.at(0xD026, td) & 15
            bits = (data[0] << 16) | (data[1] << 8) | data[2]
            for i in range(24):
                if mcm:
                    pair = (bits >> (22 - (i & ~1))) & 3
                    if not pair:
                        continue
                    cc = [None, m0, c, m1][pair]
                else:
                    if not (bits >> (23 - i)) & 1:
                        continue
                    cc = c
                for d in range(2 if xexp else 1):
                    sx = X - 24 + (i * 2 + d if xexp else i)
                    if 0 <= sx < W and sprite_px[y][sx] is None:
                        sprite_px[y][sx] = (cc, behind)
    for y in range(H):
        for x in range(W):
            sp = sprite_px[y][x]
            if sp and not (sp[1] and fg[y][x]):
                col[y][x] = sp[0]
    if path:
        S = 3
        raw = bytearray()
        for y in range(H):
            row = b''.join(bytes(PAL[col[y][x]]) * S for x in range(W))
            for _ in range(S):
                raw += b'\x00' + row

        def chunk(t, d):
            return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xFFFFFFFF)
        open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W * S, H * S, 8, 2, 0, 0, 0))
                               + chunk(b'IDAT', zlib.compress(bytes(raw), 6)) + chunk(b'IEND', b''))
    return early


def check(s, rec, first_line=0x30, last_line=0x100):
    """Compare what the VIC shows with what the multiplexer meant, over the whole record. Each handler run (from its
    $D015 write to the next) defines a band: enable mask, Y, and per sprite X, pointer, colour. Every sprite line in
    rows 0-20 of that band should use exactly those values. Returns a Counter: lines ok / early (a later band's
    values in the last rows) / late (an earlier band's values in the first rows) / missing (band not drawn) / free
    (sprites the runs don't manage, such as the pointer)."""
    import collections
    init = dict(rec['regs0'])
    init.update(rec['ptr0'])
    tl = Timeline(init, rec['log'])
    # handler runs -> bands
    runs = []
    cur = None
    for c, a, v in rec['log']:
        if a == 0xD015:
            cur = {'t': c, 'en': v, 'y': {}, 'x': {}, 'p': {}, 'c': {}}
            runs.append(cur)
        elif cur is None:
            continue
        elif 0xD001 <= a <= 0xD00F and a & 1:
            cur['y'][(a - 0xD001) // 2] = v
        elif 0xD000 <= a <= 0xD00E and not a & 1:
            cur['x'][(a - 0xD000) // 2] = v
        elif 0x07F8 <= a <= 0x07FF:
            cur['p'][a - 0x07F8] = v
        elif 0xD027 <= a <= 0xD02E:
            cur['c'][a - 0xD027] = v & 15
    # expected display per (frame line, sprite): (pointer, X, colour, row)
    expect = {}
    for i, rn in enumerate(runs):
        if not rn['y'] or not rn['p']:
            continue
        y = next(iter(rn['y'].values()))
        fl = rn['t'] // CL                       # absolute line of the handler run
        line_in_frame = fl % 312
        start = fl - line_in_frame + y           # absolute line of the band's Y
        if start < fl - 2:
            start += 312
        rn['start'] = start
        for k in range(8):                       # sprites the run doesn't set (the free pointer) have no band
            if rn['en'] >> k & 1 and all(k in rn[f] for f in 'ypxc'):
                for row in range(21):
                    expect[(start + 1 + row, k)] = (rn['p'][k], rn['x'][k], rn['c'][k], row, i)
    out = collections.Counter()
    seen_runs = set()
    L0 = rec['start'] // CL + 1
    L1 = rec['end'] // CL - 1
    dma = [False] * 8
    mc = [0] * 8
    for L in range(L0, L1):
        base, prev = L * CL, (L - 1) * CL
        for k in range(8):
            bit = 1 << k
            if not dma[k]:
                c = prev + 55
                if tl.at(0xD015, c) & bit and tl.at(0xD001 + 2 * k, c) == (L - 1) % 312 & 0xFF:
                    dma[k] = True
                    mc[k] = 0
            ex = expect.get((L, k))
            if not dma[k]:
                if ex and first_line <= L % 312 < last_line:
                    out['missing'] += 1
                continue
            tf = prev + 58 + 2 * k if k < 3 else base + 1 + 2 * (k - 3)
            p = tl.at(0x07F8 + k, tf)
            row = mc[k] // 3
            mc[k] += 3
            if mc[k] >= 63:
                dma[k] = False
            if not first_line <= L % 312 < last_line:
                continue
            x0 = tl.at(0xD000 + 2 * k, base + 12)
            td = base + 12 + x0 // 8
            X = tl.at(0xD000 + 2 * k, td)
            col = tl.at(0xD027 + k, td) & 15
            if ex is None:
                out['free'] += 1                 # a sprite outside the bands (pointer)
                continue
            if (p, X, col, row) == ex[:4]:
                out['ok'] += 1
            elif row >= 18:
                out['early'] += 1
            else:
                out['late'] += 1
    return out
