import sys
sys.argv = ['x', 'out', '3.6', '1', '0']
src = open('run_play.py').read().split("x0, y0 = ptr_pos()")[0]
exec(src)
goto(*square('e', 2))
print('ptr', ptr_pos(), 'ram $13=%02X $42=%02X $15=%02X $16=%02X $14=%02X' % (s.ram[0x13], s.ram[0x42], s.ram[0x15], s.ram[0x16], s.ram[0x14]))
n0 = len(s.log)
for f in range(12):
    set_joy(fire=(f < 6))
    frames(1)
    print(f, 'fire' if f < 6 else '    ', '$13=%02X $42=%02X sprites=%s' % (s.ram[0x13], s.ram[0x42], sprites()))
print('log:', ' '.join('%s%02X' % (d, v) for _, d, v in s.log[n0:]))
