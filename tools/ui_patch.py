"""Patch the ChessCard UI ROM (C64 ROM 1.3e) for the port and assemble the UI glue.

usage: ui_patch.py <crom.bin|crt> <glue.asm> <out_crom.bin> <out_glue.bin>
Writes <out_crom.bin>.json (C64-side cycle costs for timing-exact checks: patch sites and glue).

Checks: every $DExx/$DFxx access found by a byte scan of both banks is covered by exactly one patch (except the
open-bus read at bank 1 $9892), and every patch replaces the instruction kind it is meant for.
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm6502 import assemble
from m65 import table, disasm_one, NMOS
from cosim import load_crom

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src')
KEEP = {(1, 0x9892)}                    # EOR $DE00,X: open-bus random seed, harmless


def scan(crom):
    absops = {op: (mn, mode) for op, (mn, mode, cy) in NMOS.items() if mode in ('abs', 'abx', 'aby', 'ind')}
    hits = {}
    for bank in (0, 1):
        blob = crom[bank * 0x4000:(bank + 1) * 0x4000]
        for i in range(len(blob) - 2):
            if blob[i] in absops and blob[i + 2] in (0xDE, 0xDF):
                hits[(bank, 0x8000 + i)] = absops[blob[i]][0]
    return hits


def build(crom, glue_src):
    tab = table(False)
    out = bytearray(crom)
    hits = scan(crom)
    covered = set()
    cost = {}
    for bank, fn in ((0, 'ui_patch.asm'), (1, 'ui_patch_b1.asm')):
        segs, sym = assemble(open(os.path.join(SRC, fn), encoding='utf-8').read())
        base = bank * 0x4000
        mem = lambda a: crom[base + (a - 0x8000)] if 0x8000 <= a < 0xC000 else 0
        for a, b in segs:
            mn, mode, ln, op, text = disasm_one(mem, a, tab)
            if (bank, a) not in hits:
                raise SystemExit('bank %d $%04X: patch at a non-I/O instruction: %s' % (bank, a, text))
            new_mn = disasm_one(lambda x: b[x - a] if a <= x < a + len(b) else 0, a, tab)[0]
            span = ln
            if mn in ('CMP', 'CPX'):                         # loop: the next instruction must be a backward BEQ
                mn2, mode2, ln2, op2, t2 = disasm_one(mem, a + ln, tab)
                if mn2 != 'BEQ' or op2 > a:
                    raise SystemExit('bank %d $%04X: %s not followed by a backward BEQ (%s)' % (bank, a, text, t2))
                target_jsr = b[1] | b[2] << 8
                if op2 == a:
                    if target_jsr not in (0x7009, 0x700C):
                        raise SystemExit('bank %d $%04X: plain wait loop must use U_WCMP/U_WCPX' % (bank, a))
                else:                                        # loop body before the compare: only the border flash
                    body = [disasm_one(mem, x, tab)[4] for x in (op2, op2 + 3)]
                    if body != ['INC $D020', 'DEC $D020'] or op2 + 6 != a or target_jsr != 0x7015:
                        raise SystemExit('bank %d $%04X: loop body %s needs its own glue' % (bank, a, body))
                span += ln2
                want = 'JSR'
            elif mn in ('LDA', 'LDX', 'LDY'):
                want = mn
            elif mn in ('STA', 'STX', 'STY'):
                want = 'JSR'
            else:
                raise SystemExit('bank %d $%04X: unexpected %s' % (bank, a, text))
            if new_mn != want or len(b) != span:
                raise SystemExit('bank %d $%04X: %s replaced by %s (%d bytes, span %d)' % (bank, a, text, new_mn, len(b), span))
            out[base + a - 0x8000:base + a - 0x8000 + len(b)] = b
            covered.add((bank, a))
            if want == 'JSR':
                cost[(bank, a)] = 0
                for k in range(a + 3, a + len(b)):
                    cost[(bank, k)] = 0
    # main-loop hooks (bank 0): JSR $8BDD -> JSR U_POLL
    segs, sym = assemble(open(os.path.join(SRC, 'ui_hooks.asm'), encoding='utf-8').read())
    mem0 = lambda a: crom[a - 0x8000] if 0x8000 <= a < 0xC000 else 0
    hooks = 0
    for a, b in segs:
        if disasm_one(mem0, a, tab)[4] != 'JSR $8BDD' or len(b) != 3:
            raise SystemExit('hook $%04X: expected JSR $8BDD' % a)
        out[a - 0x8000:a - 0x8000 + 3] = b
        cost[(0, a)] = 0
        hooks += 1
    missing = sorted(set(hits) - covered - KEEP)
    if missing:
        raise SystemExit('accesses not patched: ' + ', '.join('bank %d $%04X %s' % (b, a, hits[(b, a)]) for b, a in missing))
    segs, gsym = assemble(open(glue_src, encoding='utf-8').read())
    (gbase, glue), = segs
    natural = {v for k, v in gsym.items() if k.upper().endswith('_N')}
    gcost = {}
    pc = gbase
    gm = lambda x: glue[x - gbase] if gbase <= x < gbase + len(glue) else 0
    while pc < gbase + len(glue):
        mn, mode, ln, op, text = disasm_one(gm, pc, tab)
        if pc not in natural:
            gcost[pc] = 0
        pc += ln
    return bytes(out), glue, gbase, cost, gcost, len(covered), gsym


if __name__ == '__main__':
    crom = load_crom(sys.argv[1])
    out, glue, gbase, cost, gcost, n, gsym = build(crom, sys.argv[2])
    open(sys.argv[3], 'wb').write(out)
    open(sys.argv[4], 'wb').write(glue)
    json.dump({'sites': {'%d:%04X' % k: v for k, v in sorted(cost.items())},
               'glue': {'%04X' % k: v for k, v in sorted(gcost.items())}, 'glue_base': '%04X' % gbase},
              open(sys.argv[3] + '.json', 'w'), indent=1)
    print('UI patched: %d sites (all $DExx/$DFxx accesses except the open-bus read); glue %d bytes at $%04X' %
          (n, len(glue), gbase))
    print('bytes changed:', sum(1 for a, b in zip(out, crom) if a != b))
