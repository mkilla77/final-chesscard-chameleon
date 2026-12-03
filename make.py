"""Build the Turbo Chameleon 64 edition of The Final ChessCard from the ROM files in roms/.

usage: python make.py            -> build/TFCC_CHAMELEON.crt
Needs Python 3 only. The ROMs are in roms/ (see roms/README.md); env TFCC_ROMS points to another folder.

Steps:
  1. check the ROM files (SHA-1)
  2. relocate each engine's RAM $0200-$1FFF -> $4200-$5FFF (patches/reloc_<ver>.json, tools/reloc_apply.py)
  3. engine images: latch accesses, 65C02 instructions and wait loops -> glue calls (tools/engine_patch.py)
  4. C64 program: card latch and bank register accesses -> glue calls (tools/ui_patch.py)
  5. the EasyFlash .crt: loader, glue, both engines, later UI patches (tools/build_crt.py)
"""
import os, sys, hashlib, subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from paths import ROMS, BUILD, WORK

T = os.path.join(ROOT, 'tools')
S = os.path.join(ROOT, 'src')
P = os.path.join(ROOT, 'patches')

ROMFILES = {        # file in roms/: (SHA-1, what it is)
    'TFCC_BROM_3.6.bin': ('fa8170606313adeaadad3bbf1ca18cae567e4207', 'card ROM 3.6 (32 KB)'),
    'TFCC_BROM_1.5.bin': ('a9912f82364bb424df9eced39fb709b3ba8a7f9e', 'card ROM 1.5 (32 KB)'),
    'TFCC_CROM_1.3e.bin': ('054c2cbb5096d0dca917cc27ba0de6882585dda4', 'C64 ROM 1.3e, English (32 KB, bank 0 + 1)'),
    'eapi_am29f040_v1.4.bin': ('e9e62503c2a5ad0ea66161a1a1049210cd09fe75', 'EasyFlash EAPI Am29F040 V1.4 ($300 bytes)'),
}
RELEASE = {'5575d0ec9e25a0790765c133f7e0b5bb40fa6ba9': 'v1.2'}


def sha1(path):
    return hashlib.sha1(open(path, 'rb').read()).hexdigest()


def run(*args):
    print('>', ' '.join(os.path.basename(a) if os.path.isabs(a) else a for a in args))
    subprocess.run([sys.executable] + list(args), check=True)


def main():
    sys.stdout.reconfigure(line_buffering=True)          # keep our lines in order with the tools' output
    os.makedirs(BUILD, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    crom, crt = ROMS + 'TFCC_CROM_1.3e.bin', ROMS + 'TFCC_CROM_1.3e.crt'
    if not os.path.exists(crom) and os.path.exists(crt):      # the C64 ROM as a .crt (e.g. the Denise bundle)
        from cosim import load_crom
        open(crom, 'wb').write(load_crom(crt))
        print('TFCC_CROM_1.3e.bin taken from TFCC_CROM_1.3e.crt')
    bad = False
    for name, (want, what) in ROMFILES.items():
        path = ROMS + name
        if not os.path.exists(path):
            print('missing  %-24s %s' % (name, what))
            bad = True
        elif sha1(path) != want:
            print('DIFFERS  %-24s %s: SHA-1 %s, expected %s' % (name, what, sha1(path), want))
            bad = True
        else:
            print('ok       %-24s %s' % (name, what))
    if bad:
        sys.exit('Put the ROM files listed above in %s (see roms/README.md).' % ROMS)
    for ver in ('3.6', '1.5'):
        rel = BUILD + 'TFCC_BROM_%s_ram4200.bin' % ver
        run(os.path.join(T, 'reloc_apply.py'), ROMS + 'TFCC_BROM_%s.bin' % ver, os.path.join(P, 'reloc_%s.json' % ver),
            rel)
        run(os.path.join(T, 'engine_patch.py'), rel, ROMS + 'TFCC_BROM_%s.bin' % ver, BUILD + 'TFCC_ENGINE_%s.bin' % ver,
            os.path.join(S, 'engine_helpers_v0.asm'), BUILD + 'glue_engine_v0_7E00.bin')
    run(os.path.join(T, 'ui_patch.py'), ROMS + 'TFCC_CROM_1.3e.bin', os.path.join(S, 'glue_ui_v0.asm'),
        BUILD + 'TFCC_UI_1.3e_port.bin', BUILD + 'glue_ui_v0_7000.bin')
    out = BUILD + 'TFCC_CHAMELEON.crt'
    run(os.path.join(T, 'build_crt.py'), out)
    h = sha1(out)
    print('\n%s\nSHA-1 %s%s' % (out, h, ('  = release ' + RELEASE[h]) if h in RELEASE else ''))


if __name__ == '__main__':
    main()
