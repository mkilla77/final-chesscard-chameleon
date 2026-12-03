"""Step 4c test: settings kept in the cartridge flash, in the Chameleon simulation (real EAPI V1.4 code against the
Am29F040 model in chamsim.FlashChip).

1. empty flash: boot -> default level; DISK > LOAD SETTINGS -> "No Settings Saved"
2. OPTIONS > PRESET LEVELS > 30 SECS / MOVE, DISK > SAVE SETTINGS -> "Settings Saved", record in bank 8 slot 0
3. the .crt written back from the flash (crt_from_flash), new power-on -> 30 secs per move without any action
4. there: 60 SECS / MOVE, then DISK > LOAD SETTINGS -> 30 secs again
5. log full (128 used slots): SAVE SETTINGS erases the sector and writes slot 0; a second save goes to slot 1
usage: set_test.py <crt> [png prefix]      env CHAM=cfg / cfg,mmu: pessimistic Chameleon flash driver model
                                            env WRITEBACK=cham: write the .crt back the Chameleon's way"""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M
from chamsim import crt_from_flash, crt_from_flash_cham, load_crt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CRT = sys.argv[1]
PFX = sys.argv[2] if len(sys.argv) > 2 else 's4c'
B8 = 8 * 0x4000
ZP = list(range(0x20, 0x34)) + [0x61, 0x62, 0x65, 0x06] + list(range(0x68, 0x70))
fails = []


def check(cond, what):
    print('  %s %s' % ('ok  ' if cond else 'FAIL', what))
    if not cond:
        fails.append(what)


def make(crt_bytes):
    path = os.path.join(ROOT, 'work', '_set_test_%s.crt' % PFX)
    open(path, 'wb').write(crt_bytes)
    r = M.make(path)
    r.boot(150)
    return r


def run(r, actions, tag):
    for a in actions:
        if a[0] == 'p':
            a = 'p%s_%s' % (tag, a[1:])
        M.act(r, a, PFX, 0)


def zp(r):
    s = r.s
    assert s.ram[0x7F83] == 0 and s.slot[8] == 0x8000, 'not in the UI view'
    return {a: s.ram[a] for a in ZP}


def state(r, what):
    s = r.s
    check(not s.traps, '%s: no traps %s' % (what, dict(s.traps) if s.traps else ''))
    check(s.ef_bank in (1, 2) and s.ef_mode == 7, '%s: cartridge back to the UI bank in 16K mode (bank %d mode %d)' % (
        what, s.ef_bank, s.ef_mode))
    check(s.slot[12] == 0xC000 and s.slot[4] == 0x4000, '%s: slots 4 and 12 back to the UI pages' % what)
    check(s.cfg_mode and s.mmu_regs() and s.turbo == 0x80, '%s: config mode, MMU registers and turbo on' % what)
    bad = [e for e in s.flash_log if e[0] == 'bad command']
    check(not bad, '%s: no invalid flash commands %s' % (what, bad[:3]))


def slot(flash, k):
    return flash[B8 + 64 * k:B8 + 64 * k + 64]


SAVE = ['g200,43', 'F', 'w10', 'G200,102', 'w5', 'R', 'w40']
LOAD = ['g200,43', 'F', 'w10', 'G200,94', 'w5', 'R', 'w60']
CONTINUE = ['g183,164', 'f', 'w30']
LVL30 = ['g60,43', 'F', 'w10', 'G60,86', 'w10', 'G140,86', 'w5', 'G140,94', 'w5', 'R', 'w30']
LVL60 = ['g60,43', 'F', 'w10', 'G60,86', 'w10', 'G140,86', 'w5', 'G140,102', 'w5', 'R', 'w30']

crt0 = open(CRT, 'rb').read()
print('1. empty flash')
r = make(crt0)
z_default = zp(r)
run(r, ['pboot'] + LOAD + ['pnone'], '1')
check(not any(e[0] == 'program' for e in r.s.flash_log), 'LOAD SETTINGS wrote nothing')
check(zp(r) == z_default, 'settings unchanged')
run(r, CONTINUE, '1')
state(r, 'load (none saved)')

print('2. level 30 s, SAVE SETTINGS')
run(r, LVL30 + ['plevel30'], '2')
z30 = zp(r)
diff = {('$%02X' % a): (z_default[a], z30[a]) for a in ZP if z_default[a] != z30[a]}
print('  settings changed by the level:', diff)
check(bool(diff), 'the level change shows in the settings bytes')
t0 = r.s.cycles
run(r, SAVE + ['psaved'], '2')
s0 = slot(r.s.flash, 0)
print('  slot 0:', s0[:40].hex())
check(s0[0] == 0x53 and s0[1:6] == b'TCCM2', 'slot 0: marker and header')
check(s0[38] == sum(s0[1:38]) & 0xFF and s0[39:] == bytes([0xFF] * 25), 'slot 0: sum, rest erased')
check(s0[6:26] == bytes(z30[0x33 - i] for i in range(20)), 'slot 0: $33..$20 as the UI file has them')
check(slot(r.s.flash, 1) == bytes([0xFF] * 64), 'slot 1 still empty')
cnt = collections.Counter(e[0] for e in r.s.flash_log)
check(cnt['program'] == 39 and cnt['erase'] == 0, 'one record programmed, no erase (%s)' % dict(cnt))
run(r, CONTINUE + ['pafter'], '2')
check(zp(r) == z30, 'settings unchanged by saving')
state(r, 'save')

print('3. written back, power on again')
# env WRITEBACK=cham: write the image back the way the Chameleon's menu does (in place, empty chips left out)
crt1 = (crt_from_flash_cham if os.environ.get('WRITEBACK') == 'cham' else crt_from_flash)(crt0, r.s.flash)
check(slot(load_crt(crt1), 0) == s0, 'the written-back .crt holds the record (bank 8 is in the file)')
r2 = make(crt1)
run(r2, ['pboot'], '3')
check(zp(r2) == z30, 'power-on: saved settings loaded')
state(r2, 'boot')

print('4. level 60 s, LOAD SETTINGS')
run(r2, LVL60 + ['plevel60'], '4')
z60 = zp(r2)
check(z60 != z30, 'level 60 differs from the saved settings')
run(r2, LOAD + ['ploaded'], '4')
check(zp(r2) == z30, 'LOAD SETTINGS: saved settings back')
check(not any(e[0] == 'program' for e in r2.s.flash_log), 'LOAD SETTINGS wrote nothing')
state(r2, 'load')

print('5. log full')
fl = r2.s.flash
for k in range(128):
    fl[B8 + 64 * k:B8 + 64 * k + 64] = bytes([0x00] * 64)       # used, not valid
r2.s.flash_log.clear()
run(r2, SAVE, '5')
cnt = collections.Counter(e[0] for e in r2.s.flash_log)
check(cnt['erase'] == 1 and ('erase', 0, 8) in r2.s.flash_log, 'erased the bank 8 sector once (%s)' % dict(cnt))
s0 = slot(fl, 0)
check(s0[0] == 0x53 and s0[1:6] == b'TCCM2' and s0[6:26] == bytes(z30[0x33 - i] for i in range(20)),
      'slot 0 rewritten with the current settings')
check(all(slot(fl, k) == bytes([0xFF] * 64) for k in range(1, 128)), 'slots 1-127 erased')
run(r2, CONTINUE, '5')
run(r2, LVL60, '5')
run(r2, SAVE + CONTINUE, '5')
check(slot(fl, 1)[0] == 0x53, 'second save went to slot 1')
run(r2, LVL30 + LOAD, '5')
check(zp(r2) == z60, 'load takes the last slot (60 s)')
state(r2, 'log full')

print('FAILED: %d' % len(fails) if fails else 'all checks passed')
for f in fails:
    print('  -', f)
