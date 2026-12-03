"""Explore the UI's menus in the Chameleon simulation: boot, then run a list of actions and save a PNG after each.
actions: g<x>,<y> = move pointer to sprite coords; f = click fire; k<name> = tap key; w<n> = wait n frames; p<name> = png
usage: menu_explore.py <crt> <out prefix> action action ..."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm6502 import assemble
from chamsim import ChamSystem, cham_system
from robot import Robot, FRAME
from sprview import record, render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = {'return': (1, 0), 'space': (4, 7), 'f1': (4, 0), 'f3': (5, 0), 'f5': (6, 0), 'f7': (3, 0), 'stop': (7, 7),
        'y': (1, 3), 'n': (7, 4), 'del': (0, 0), 's': (5, 1), 'b': (4, 3), 'o': (6, 4), 't': (6, 2), 'e': (6, 1),
        '1': (0, 7), '2': (3, 7), '8': (3, 3), 'a': (2, 1), 'u': (6, 3), 'm': (4, 4)}


def make(crt_path):
    crt = open(crt_path, 'rb').read()
    segs, gsym = assemble(open(os.path.join(ROOT, 'src', 'glue_v1.asm'), encoding='utf-8').read())
    gsym = {k.upper(): v for k, v in gsym.items()}
    # env CHAM=cfg / cfg,mmu: pessimistic model of the Chameleon's own flash driver (see chamsim.ChamSystem),
    # with the MMU registers answering only in config mode
    cham = os.environ.get('CHAM')
    kw = {'cham_eapi': tuple(cham.split(',')), 'mmu_needs_cfg': True} if cham else {}
    return Robot(b'', system_cls=lambda crom, brom, **k: cham_system(crt, gsym, list(range(2, 256)), **kw))


def act(r, a, prefix, n):
    s = r.s
    if a[0] in 'gG':
        x, y = map(int, a[1:].split(','))
        ok = r.goto(x, y, fire=a[0] == 'G')
        print('goto', x, y, '->', r.ptr(), 'ok' if ok else 'FAILED')
    elif a == 'f':
        r.joy(fire=True); r.frames(4); r.joy(); r.frames(10)
    elif a == 'F':                                  # hold fire
        r.joy(fire=True); r.frames(4)
    elif a == 'R':                                  # release fire
        r.joy(); r.frames(10)
    elif a[0] == 'k':                               # KEYS holds (row = $DC01 bit, column = $DC00 bit)
        row, col = KEYS[a[1:]]
        s.keys.add((col, row)); r.frames(4); s.keys.discard((col, row)); r.frames(10)
    elif a[0] == 'j':                               # hold joystick: j<dirs><frames>, dirs from u d l r f
        d = a[1:].rstrip('0123456789')
        r.joy(up='u' in d, down='d' in d, left='l' in d, right='r' in d, fire='f' in d)
        r.frames(int(a[1 + len(d):])); r.joy(); r.frames(5)
        print('ptr', r.ptr())
    elif a[0] == 'w':
        r.frames(int(a[1:]))
    elif a[0] == 'p':
        path = os.path.join(ROOT, 'work', '%s_%s.png' % (prefix, a[1:]))
        rec = record(s, 2 * FRAME)
        render(s, rec, path)
        print('png', path)


if __name__ == '__main__':
    r = make(sys.argv[1])
    r.boot(150)
    for i, a in enumerate(sys.argv[3:]):
        act(r, a, sys.argv[2], i)
    print('traps', dict(r.s.traps) or 'none')
