"""Force a BRK in UI code after start-up and print the crash screen (text at $0400) that diag_v1.asm draws.
usage: crash_test.py <crt>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menu_explore as M

r = M.make(sys.argv[1])
s = r.s
r.boot(150)
while s.ram[0x7F83] != 0 or s.slot[8] != 0x8000:     # wait for the UI view
    s.run(200)
s.ram[0xCFF0] = 0x00                                  # a BRK in UI RAM, then jump there
s.cpu.pc = 0xCFF0
s.run(2000000)


def txt(c):
    return chr(c + 0x40) if 1 <= c <= 26 else chr(c) if 0x20 <= c < 0x40 else '.'


for row in range(25):
    line = ''.join(txt(s.ram[0x0400 + row * 40 + k]) for k in range(40)).rstrip()
    if line:
        print(line)
print('-- pc $%04X, $D011 %02X $D018 %02X, border %d' % (s.cpu.pc, s.vic[0x11], s.vic[0x18], s.vic[0x20] & 15))
