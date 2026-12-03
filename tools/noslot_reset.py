"""No-slot check: after the port has started from the .prg, a CPU reset while the Chameleon keeps our EasyFlash
(it then starts in Ultimax mode, bank 0) must end in BASIC with the cartridge emulation off.
usage: noslot_reset.py <prg>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chamsim import cham_system

s = cham_system(open(sys.argv[1], 'rb').read())
s.reset()                                   # BASIC, load, SYS: the loader starts the port
s.run(8000000)
up = s.cfg_crt == 0x20 and s.ef_phys
print('port running: cartridge type $%02X, EasyFlash mode %d bank %d' % (s.cfg_crt, s.ef_mode & 3, s.ef_bank))
s.port_dir = 0                              # hardware reset: the 6510 port is all inputs (ROMs and I/O visible),
s.ef_mode, s.ef_bank = 5, 0                 # the cartridge type stays and the EasyFlash restarts in Ultimax mode,
s.cpu.reset()                               # then the CPU fetches the reset vector
s.run(3000000)
screen = ''.join(chr(c + 0x40) if 1 <= c <= 26 else chr(c) if 0x20 <= c < 0x40 else ' '
                 for c in (s.ram[0x0400 + i] for i in range(1000)))
ready = 'READY.' in screen
print('after reset: cartridge type $%02X, pc $%04X, "READY." on screen: %s' % (s.cfg_crt, s.cpu.pc, ready))
print('PASS' if up and ready and s.cfg_crt == 0 else 'FAIL')
