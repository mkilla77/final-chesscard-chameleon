"""Build the Chameleon port as an EasyFlash .crt (hardware type 32).

usage: build_crt.py <out.crt>
Inputs (build/): TFCC_UI_1.3e_port.bin, TFCC_ENGINE_3.6.bin, TFCC_ENGINE_1.5.bin; sources: src/ef_boot.asm,
src/ef_loader.asm, src/glue_v1.asm, src/engine_helpers_v1.asm, src/settings_v1.asm, src/ui_settings.asm;
roms/eapi_am29f040_v1.4.bin, card ROMs from roms/ (checksum).

EasyFlash banks (16 KB each: ROML $8000 + ROMH $A000/$E000):
  0    boot stub (ROMH, runs at $E000 in Ultimax mode) + loader (stored at $E100, runs at $0800)
  1-2  UI (C64 ROM 1.3e, patched)
  3-4  engine from card ROM 3.6 (relocated, patched, engine-view vectors -> glue)
  5-6  engine from card ROM 1.5
  7    glue page image $7000-$7FFF (ROML $8000), zero-page swap blocks (ROML $9000: ZP -> engine,
       ROMH $A000: ZP -> UI; mapped at $6000 while they run)
  8    ROML only: saved settings (step 4c), empty log (marker in slot 127) in the .crt; its 64 KB flash sector
       (banks 8-15 ROML) holds nothing else. No chip is all $FF (see NOT_EMPTY).
Bank 0 ROMH also carries EAPI (the flash driver) at 00:1:1800.
"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm6502 import assemble
from engine_patch import word_sum
from paths import ROMS, BUILD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, 'build') + '/'
S = os.path.join(ROOT, 'src') + '/'


def asm(name):
    return assemble(open(S + name, encoding='utf-8').read())


def engine_v1(path, orig_path):
    img = bytearray(open(path, 'rb').read())
    orig = open(orig_path, 'rb').read()
    want = word_sum(orig)
    assert img[0xFEF3 - 0x8000:0xFEF6 - 0x8000] == bytes([0x20, 0x06, 0xFF])
    img[0xFEF3 - 0x8000:0xFEF6 - 0x8000] = bytes([0x4C, 0x90, 0x7E])   # commands 4-9: JMP g_tbl (report block)
    img[0x7FFA], img[0x7FFB] = 0x27, 0x70        # NMI -> glue nmi_e ($7027)
    img[0x7FFE], img[0x7FFF] = 0x24, 0x70        # IRQ -> glue irq_e ($7024)
    img[0x7FE6] = img[0x7FE7] = 0
    adj = (want - word_sum(img)) & 0xFFFF
    img[0x7FE6], img[0x7FE7] = adj & 0xFF, adj >> 8
    assert word_sum(img) == want
    return bytes(img)


IRQH = 0x5320           # the UI's raster IRQ handler: image offset of the code the UI copies to $1900
NOT_EMPTY = b'TFCC CHAMELEON PORT. Not empty on purpose: the Chameleon leaves out empty banks when it writes the .crt back.'
LOG_MARK = b'TFCC SETTINGS LOG'   # bank 8 ROML slot 127 (not a valid record: no $53 marker)


def ui_v1(ui):
    """Single-CPU port only: the IRQ handler's two calls into UI code go through U_HC1/U_HC2 ($7030/$7033), which
    switch the fast bridge to the full one first. Same flow as the original: index 7 restores the bank only if the
    saved $BFFF byte has bit 7 clear, index 0 always; both continue at $19C8."""
    ui = bytearray(ui)
    def patch(addr, old, new):
        o = IRQH + addr - 0x1900
        assert ui[o:o + len(old)] == bytes(old), 'IRQ handler at $%04X differs' % addr
        ui[o:o + len(old)] = bytes(new) + bytes([0xEA] * (len(old) - len(new)))
    # $19A6: LDA $BFFF / PHA / LDA #1 / JSR $700F / JSR $9546 / PLA / BPL $19C5
    patch(0x19A6, [0xAD, 0xFF, 0xBF, 0x48, 0xA9, 0x01, 0x20, 0x0F, 0x70, 0x20, 0x46, 0x95, 0x68, 0x10, 0x10],
          [0x20, 0x30, 0x70, 0x4C, 0xC8, 0x19])
    # $19B8: LDA $BFFF / PHA / LDA #1 / JSR $700F / JSR $94E8 / PLA / JSR $700F
    patch(0x19B8, [0xAD, 0xFF, 0xBF, 0x48, 0xA9, 0x01, 0x20, 0x0F, 0x70, 0x20, 0xE8, 0x94, 0x68, 0x20, 0x0F, 0x70],
          [0x20, 0x33, 0x70, 0x4C, 0xC8, 0x19])
    # $19DB: raster lines of the 8 multiplexer interrupts, 3 lines later. The run at line R sets up the band at R+5
    # while the band above still draws its last sprite row on line R+2 (fetched at the end of R+1 / start of R+2).
    # At 1 MHz the writes came after that; in turbo they come at once, so the last 1-2 rows of each band used the
    # next band's pointer, X and colour (the 1-line dashes). At R+3 the band above is finished and the new band's
    # Y check (R+5, cycle 55) is still 2+ lines away. The UI's init reads $19E2 for the first line, so it follows.
    patch(0x19DB, [0x4F, 0x67, 0x7F, 0x97, 0xAF, 0xC7, 0xDF, 0x21],
          [0x52, 0x6A, 0x82, 0x9A, 0xB2, 0xCA, 0xE2, 0x24])
    ui_settings(ui)
    ui_diag(ui)
    ui_v11(ui)
    return bytes(ui)


def ui_text(s):
    """The UI's message box text: capitals as shifted PETSCII ($C1-$DA), lower case as $41-$5A."""
    return bytes(0xC0 + ord(c) - 0x40 if 'A' <= c <= 'Z' else ord(c.upper()) for c in s)


def ui_v11(ui):
    """TEST6, UI bank 0 (image offset = address - $8000):
    - DISK > LOAD A GAME: "Load" now goes to the saved move and "Replay" opens the game at its start. The handler
      ($8397) replays up to the saved move only when the dialog returned 3; Load returns 1, Replay 3.
    - DISK > LOAD EXPANSION: expansions (.EXP: printer drivers, NO KINGS) load to C64 RAM $7000 and are called at
      $7000/$7003/$7006, which is the port's glue page. Loading one overwrote the glue (freeze, crash screen at
      $494B on hardware). The item now shows a message instead.
    - TEST7: after any DISK item the computer carries on if it is its turn (see below)."""
    def patch0(addr, old, new):
        o = addr - 0x8000
        assert ui[o:o + len(old)] == bytes(old), 'UI bank 0 at $%04X differs' % addr
        ui[o:o + len(old)] = bytes(new) + bytes([0xEA] * (len(old) - len(new)))
    # $8418: LDA $0202 / CMP #$03 / BNE $8439  ->  CMP #$01
    patch0(0x8418, [0xAD, 0x02, 0x02, 0xC9, 0x03, 0xD0], [0xAD, 0x02, 0x02, 0xC9, 0x01, 0xD0])
    # message "Expansions / Not available in the / Chameleon edition / Continue" in a free area of bank 0
    msg = (b'\x21' + ui_text('Expansions') + b'\x00' + ui_text('Continue') + b'\x00\x00'
           + b'\x02\x1a\x1a' + ui_text('Not available in the') + b'\x00'
           + b'\x02\x1a\x24' + ui_text('Chameleon edition') + b'\x00\x00')
    M_NOEXP = 0xBB3C                       # $BB3C-$BBFF: $FF, not referenced
    o = M_NOEXP - 0x8000
    assert ui[o:o + len(msg)] == bytes([0xFF] * len(msg)), 'UI bank 0 $BB3C: not free'
    ui[o:o + len(msg)] = msg
    # $820B (after JSR $8350): JSR $9C36 (dialog) / CPX #1 / BNE / LDA #0 / JSR $9C57 (old expansion's hook)
    #   -> LDX #<msg / LDY #>msg / JSR $9C00 (message box) / JMP $8446 (the handlers' common exit)
    patch0(0x820B, [0x20, 0x36, 0x9C, 0xE0, 0x01, 0xD0, 0x13, 0xA9, 0x00, 0x20, 0x57, 0x9C],
           [0xA2, M_NOEXP & 0xFF, 0xA0, M_NOEXP >> 8, 0x20, 0x00, 0x9C, 0x4C, 0x46, 0x84])
    # TEST7: the computer carries on after a DISK item. Every DISK handler starts with JSR $8350 (stops the
    # computer's search, clears $65 bit 6) and ends at $8446: LDA #$0F / JSR $0100 / JMP $8E57, which only restarts
    # the clock on the player's turn, so after a save/load on the computer's turn the game sat still until
    # OPTIONS > MOVE (original behaviour). The exit now first runs $863A, the routine the UI calls after every move
    # ($8891): from the play mode ($65 bits 0-3) and the side to move ($64) it starts the computer ($8663: set bit 7,
    # $8616 search, clock) or marks the player's turn. Only at the end of the game (current move $36/$37 = number
    # of moves $38/$39): Replay opens a game at its start and the computer must not play over the loaded moves.
    RESUME = M_NOEXP + len(msg)
    code = bytes([0xA5, 0x36, 0xC5, 0x38, 0xD0, 0x09,      # LDA $36 / CMP $38 / BNE +9
                  0xA5, 0x37, 0xC5, 0x39, 0xD0, 0x03,      # LDA $37 / CMP $39 / BNE +3
                  0x20, 0x3A, 0x86,                        # JSR $863A (computer's turn? then it starts)
                  0x4C, 0x57, 0x8E])                       # JMP $8E57 (the old exit: clock on the player's turn)
    o = RESUME - 0x8000
    assert RESUME + len(code) <= 0xBC00 and ui[o:o + len(code)] == bytes([0xFF] * len(code)), 'resume: not free'
    ui[o:o + len(code)] = code
    patch0(0x8446, [0xA9, 0x0F, 0x20, 0x00, 0x01, 0x4C, 0x57, 0x8E],
           [0xA9, 0x0F, 0x20, 0x00, 0x01, 0x4C, RESUME & 0xFF, RESUME >> 8])


def ui_diag(ui):
    """TEST5 (src/diag_v1.asm): disk transfers at 1 MHz and a crash screen. UI bank 1 (image offset $4000 + address -
    $8000)."""
    D_ON, D_OFF, CRASH = 0x79B0, 0x79B3, 0x79B6

    def patch1(addr, old, new):
        o = 0x4000 + addr - 0x8000
        assert ui[o:o + len(old)] == bytes(old), 'UI bank 1 at $%04X differs' % addr
        ui[o:o + len(old)] = bytes(new) + bytes([0xEA] * (len(old) - len(new)))
    # BRK vector: LDX #<$19D1 / LDY #>$19D1 (the border-flashing loop) -> the crash screen
    patch1(0x92C2, [0xA2, 0xD1, 0xA0, 0x19], [0xA2, CRASH & 0xFF, 0xA0, CRASH >> 8])
    # disk transfer starts ($A279): SEI / LDA #0 -> JSR D_ON (SEI, turbo off, A = 0)
    patch1(0xA279, [0x78, 0xA9, 0x00], [0x20, D_ON & 0xFF, D_ON >> 8])
    # disk transfer ends ($A28A): LDA #1 / STA $D019 -> JSR D_OFF (turbo on, same store) / NOP / NOP
    patch1(0xA28A, [0xA9, 0x01, 0x8D, 0x19, 0xD0], [0x20, D_OFF & 0xFF, D_OFF >> 8])


def ui_settings(ui):
    """Step 4c: settings in the cartridge flash instead of disk files (src/ui_settings.asm, src/settings_v1.asm).
    UI bank 0 (image offset = address - $8000)."""
    segs, sym = asm('ui_settings.asm')
    sym = {k.upper(): v for k, v in sym.items()}
    (a, b), = segs
    assert a == 0x9B51 and a + len(b) <= 0x9C00, 'UI settings stubs outside $9B51-$9BFF: $%04X+%d' % (a, len(b))
    assert ui[a - 0x8000:a - 0x8000 + len(b)] == bytes([0xFF] * len(b)), 'UI bank 0 $9B51: not free'
    ui[a - 0x8000:a - 0x8000 + len(b)] = b

    def patch0(addr, old, new):
        o = addr - 0x8000
        assert ui[o:o + len(old)] == bytes(old), 'UI bank 0 at $%04X differs' % addr
        ui[o:o + len(old)] = bytes(new) + bytes([0xEA] * (len(old) - len(new)))
    lo, hi = lambda v: v & 0xFF, lambda v: v >> 8
    st_boot, st_save, m_none = sym['ST_BOOT'], sym['ST_SAVE'], sym['M_NONE']
    g_load = sym['G_LOAD']
    # boot, before the BOOT.SET key check: LDA #0 / STA $DC00 -> JSR st_boot (loads, then does the same)
    patch0(0x871D, [0xA9, 0x00, 0x8D, 0x00, 0xDC], [0x20, lo(st_boot), hi(st_boot)])
    # SAVE SETTINGS: JSR $9C21 (file dialog) / CPX #1 / BNE $827B / LDA #$7B / JSR $0111 (save to drive 8)
    patch0(0x8266, [0x20, 0x21, 0x9C, 0xE0, 0x01, 0xD0, 0x0E, 0xA9, 0x7B, 0x20, 0x11, 0x01],
           [0x20, lo(st_save), hi(st_save)])
    # LOAD SETTINGS: JSR $9C24 (file dialog) / CPX #1 / BNE $82C2 / LDA #$78 / JSR $0111 (load from drive 8)
    patch0(0x82A7, [0x20, 0x24, 0x9C, 0xE0, 0x01, 0xD0, 0x14, 0xA9, 0x78, 0x20, 0x11, 0x01],
           [0x20, lo(g_load), hi(g_load)])
    # LOAD SETTINGS failed: "Could not Load File" ($9512) -> "No Settings Saved"
    patch0(0x82B5, [0xA2, 0x12, 0xA0, 0x95], [0xA2, lo(m_none), 0xA0, hi(m_none)])


def build():
    banks = {}
    # bank 0: boot stub + loader in ROMH
    romh = bytearray([0xFF] * 0x2000)
    segs, _ = asm('ef_boot.asm')
    for a, b in segs:
        romh[a - 0xE000:a - 0xE000 + len(b)] = b
    segs, lsym = asm('ef_loader.asm')
    (la, lb), = segs
    assert la == 0x0800 and len(lb) <= 0x400, 'loader must fit $0800-$0BFF'
    romh[0x100:0x100 + len(lb)] = lb
    # EAPI (EasyFlash flash driver, Am/M29F040 V1.4) at 00:1:1800, $300 bytes reserved up to 00:1:1AFF. The
    # Chameleon finds the "eapi" signature there and puts in its own driver when it loads the .crt.
    eapi = open(ROMS + 'eapi_am29f040_v1.4.bin', 'rb').read()
    assert eapi[:4] == b'eapi' and len(eapi) == 0x300
    assert romh[0x1800:0x1C00] == bytes([0xFF] * 0x400), 'boot bank: EAPI area 00:1:1800-1BFF not free'
    if not os.environ.get('NO_EAPI'):          # NO_EAPI=1: diagnostic image without a flash driver (saving fails)
        romh[0x1800:0x1B00] = eapi
    # bank 0 ROML is unused, but must not be empty: when the Chameleon writes a changed EasyFlash image back to
    # its .crt file, it rewrites the file in place and leaves out chips that are all $FF. An empty chip shifts
    # every later CHIP packet one place forward, and the old last packet (bank 8, empty) stays at the end of the
    # file, where it overrides the saved settings when the .crt is loaded again (TEST4b on the hardware).
    roml0 = bytearray(NOT_EMPTY.ljust(0x2000, b'\xff'))
    for a, b in asm('diag_v1.asm')[0]:             # TEST5 crash report code in bank 0 ROML ($8100-)
        if 0x8000 <= a < 0xA000:
            assert a >= 0x8000 + len(NOT_EMPTY) and a + len(b) <= 0xA000, 'diag code in bank 0 ROML'
            roml0[a - 0x8000:a - 0x8000 + len(b)] = b
    banks[0] = (bytes(roml0), bytes(romh))
    ui = ui_v1(open(B + 'TFCC_UI_1.3e_port.bin', 'rb').read())
    banks[1] = (ui[0x0000:0x2000], ui[0x2000:0x4000])
    banks[2] = (ui[0x4000:0x6000], ui[0x6000:0x8000])
    crt_dir = ROMS
    for first, ver in ((3, '3.6'), (5, '1.5')):
        e = engine_v1(B + 'TFCC_ENGINE_%s.bin' % ver, crt_dir + 'TFCC_BROM_%s.bin' % ver)
        banks[first] = (e[0x0000:0x2000], e[0x2000:0x4000])
        banks[first + 1] = (e[0x4000:0x6000], e[0x6000:0x8000])
    page = bytearray(0x1000)
    segs, gsym = asm('glue_v1.asm')
    for a, b in segs:
        page[a - 0x7000:a - 0x7000 + len(b)] = b
    segs, _ = asm('engine_helpers_v1.asm')
    for a, b in segs:
        assert 0x7E00 <= a and a + len(b) <= 0x7F00, 'engine helpers outside $7E00-$7EFF'
        page[a - 0x7000:a - 0x7000 + len(b)] = b
    glue_end = max(a + len(b) for a, b in asm('glue_v1.asm')[0])
    assert glue_end <= gsym['TBUF'], 'glue code runs into the report buffer'
    segs, ssym = asm('settings_v1.asm')
    for a, b in segs:
        assert 0x7600 <= a and a + len(b) <= gsym['TBUF'], 'settings code outside $7600-$7AFF'
        page[a - 0x7000:a - 0x7000 + len(b)] = b
    assert glue_end <= 0x7600, 'glue code runs into the settings code at $7600'
    set_end = max(a + len(b) for a, b in segs)
    segs, dsym = asm('diag_v1.asm')                 # TEST5: disk at 1 MHz, crash screen stub ($79B0)
    for a, b in segs:
        if 0x7000 <= a < 0x8000:
            assert set_end <= a and a + len(b) <= gsym['TBUF'], 'diag code overlaps: $%04X+%d' % (a, len(b))
            page[a - 0x7000:a - 0x7000 + len(b)] = b
    ZPU, ZPE = gsym['ZPU'], gsym['ZPE']
    def swap_block(save, load):            # for b in $02..$FF: LDA b / STA save+b / LDA load+b / STA b ; RTS
        out = bytearray()
        for b in range(2, 256):
            out += bytes([0xA5, b, 0x8D, (save + b) & 0xFF, (save + b) >> 8, 0xAD, (load + b) & 0xFF, (load + b) >> 8, 0x85, b])
        out.append(0x60)
        return bytes(out) + bytes([0xFF] * (0x1000 - len(out)))
    z_e = swap_block(ZPU, ZPE)             # zero page -> engine's
    z_u = swap_block(ZPE, ZPU)             # zero page -> UI's
    banks[7] = (bytes(page) + z_e, z_u + bytes([0xFF] * 0x1000))
    # bank 8 ROML: saved settings (src/settings_v1.asm). It is in the .crt so the sector exists in the image that
    # the Chameleon (or EasyProg) writes. Its last slot (127) holds a marker, so the chip is never all $FF (see bank
    # 0); the settings code sees it as a used, invalid slot, and the first sector erase removes it.
    b8 = bytearray([0xFF] * 0x2000)
    b8[0x1FC0:0x1FC0 + len(LOG_MARK)] = LOG_MARK
    banks[8] = (bytes(b8), None)
    for bank in banks:                         # see NOT_EMPTY: no chip may be left out by the Chameleon's writer
        for data in banks[bank]:
            assert data is None or set(data) != {0xFF}, 'bank %d: a chip is all $FF' % bank
    hdr = bytearray(0x40)
    hdr[0:16] = b'C64 CARTRIDGE   '
    struct.pack_into('>IHH', hdr, 0x10, 0x40, 0x0100, 32)
    hdr[0x18], hdr[0x19] = 1, 0                     # EXROM inactive, GAME active: Ultimax at power-on
    name = b'TFCC CHAMELEON PORT'
    hdr[0x20:0x20 + len(name)] = name
    out = bytes(hdr)
    for bank in sorted(banks):
        lo, hi = banks[bank]
        for addr, data in ((0x8000, lo), (0xA000, hi)):
            if data is None:
                continue
            out += b'CHIP' + struct.pack('>IHHHH', 0x10 + len(data), 2, bank, addr, len(data)) + data
    return out, gsym, len(lb), glue_end


if __name__ == '__main__':
    out, gsym, loader_len, glue_end = build()
    open(sys.argv[1], 'wb').write(out)
    print('%s: %d bytes, banks 0-8; loader %d bytes; glue $7000-$%04X' % (sys.argv[1], len(out), loader_len, glue_end - 1))
