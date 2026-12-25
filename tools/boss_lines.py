"""The eight boss cut-in lines: typed scripts in BOKAN.EXE, drawn one BIOS-font glyph per 16x16 cell (docs/re/text.md).

script/boss.tsv (id jp) and script/en/boss.tsv (id en) hold one line per row, in the game's table order. "|" breaks the
line, "{n}" switches to ink n (1 white, 2 red, 4 yellow). decode() reads a script back; english() writes ours: the same
opcodes, but each glyph code names a 16 px slice of a text run, and GLYPH (MIPS, below) draws that slice in the
proportional font where the game called Krom2RawAdd.
usage: boss_lines.py    prints the lines in the clean EXE (work/x/BOKAN.EXE)."""
import re
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

BASE = 0x8000F800  # RAM address of EXE file offset 0
TABLE, COUNT = 0x800B11A4, 8  # script pointers
KROM_CALL, KROM = 0x8003D6BC, 0x8008254C  # the only "jal Krom2RawAdd" in the game
# Free bytes: the old scripts, and the never-called debug print and stage select (docs/re/state.md).
SPACE = [(0x800B0754, TABLE), (0x8007F014, 0x8007FA90)]
CELL, CELLS_PER_ROW, ROWS = 16, 16, 15  # px; VRAM cells per row (two rows); glyph pixel rows
MAX_W = CELL * CELLS_PER_ROW
FONT_CLASS, BASELINE = "list", 12  # gfx.CLASSES entry; pixel row of the letters' foot
WHITE = 1


def table(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    head = lines[0].split("\t")
    return [dict(zip(head, ln.split("\t"))) for ln in lines[1:]]


def u16(exe, a):
    return struct.unpack_from("<H", exe, a - BASE)[0]


def scripts(exe):
    return struct.unpack_from(f"<{COUNT}I", exe, TABLE - BASE)


def glyphs(exe, a):
    """[(ink, char code, delay, screen x, screen y)] of the script at RAM address a."""
    ink, out = None, []
    while (op := u16(exe, a)) != 0x10:
        if op == 3:
            delay, code, x, y = struct.unpack_from("<4H", exe, a - BASE + 2)
            out.append((ink, code, delay, x, y))
            a += 10
        else:
            assert op in (0, 1, 2, 4, 5), f"{a:08X}: opcode {op:X}"
            if op == 0:
                ink = u16(exe, a + 2)
            a += 4
    return out


def decode(exe):
    out = []
    for a in scripts(exe):
        text, ink, last = "", WHITE, None
        for i, code, _, _, y in glyphs(exe, a):
            text += "|" if last not in (None, y) else ""
            text += "" if i == ink else f"{{{i}}}"
            text += code.to_bytes(2, "big").decode("cp932")
            ink, last = i, y
        out.append(text)
    return out


def runs(text):
    """Per line, [(ink, string)]."""
    out, ink = [], WHITE
    for line in text.split("|"):
        parts = re.split(r"\{(\d)\}", line)
        row = []
        for n, s in enumerate(parts):
            if n % 2:
                ink = int(s)
            elif s:
                row.append((ink, s))
        out.append(row)
    return out


def plain(text):
    return re.sub(r"\{\d\}", "", text)


def letter(c):
    """Columns of one letter, advance included: u16s, bit 0 = top pixel row."""
    from PIL import Image, ImageDraw, ImageFont
    import gfx
    name, size, _ = gfx.CLASSES[FONT_CLASS]
    font = ImageFont.truetype(str(ROOT / "fonts" / name), size)
    img = Image.new("1", (round(font.getlength(c)), 24))
    d = ImageDraw.Draw(img)
    d.fontmode = "1"
    d.text((0, BASELINE), c, font=font, fill=1, anchor="ls")
    px = np.array(img)
    assert not px[ROWS:].any(), f"{c!r} is taller than a cell"
    return [int(sum(1 << y for y in np.flatnonzero(col))) for col in px[:ROWS].T]


def width(s, _cache={}):
    for c in s:
        if c not in _cache:
            _cache[c] = letter(c)
    return sum(len(_cache[c]) for c in s)


def fit_errors(text):
    """What stops this line from fitting: pixels per text line, cells in the glyph page."""
    lines, errs = runs(text), []
    if len(lines) != 2:
        errs.append(f"{len(lines)} lines, need 2")
    for row in lines:
        w = sum(width(s) for _, s in row)
        if w > MAX_W:
            errs.append(f"{w} px, box holds {MAX_W}: {''.join(s for _, s in row)!r}")
    n = sum(-(-width(s) // CELL) for row in lines for _, s in row)
    if n > 2 * CELLS_PER_ROW:
        errs.append(f"{n} cells, glyph page holds {2 * CELLS_PER_ROW}")
    return errs


# --- GLYPH: u16 *glyph(a0): 15 rows of 1 bpp, left pixel in bit 7 of the first byte, as Krom2RawAdd's glyphs.
# a0 = string position << 4 | columns to skip in its first letter. Draws up to 16 columns, stops at the string's 0.
T0, T1, T2, T3, T4, T5, T6, T7, T8, T9 = 8, 9, 10, 11, 12, 13, 14, 15, 24, 25
V0, A0, A1, RA = 2, 4, 5, 31


def assemble(buf, strings, offsets, columns):
    code, labels, fixes = [], {}, []

    def i(op, rs, rt, imm):
        code.append(op << 26 | rs << 21 | rt << 16 | imm & 0xFFFF)

    def r(fn, rd, rs, rt, sh=0):
        code.append(rs << 21 | rt << 16 | rd << 11 | sh << 6 | fn)

    def br(op, rs, rt, to):
        fixes.append((len(code), to))
        i(op, rs, rt, 0)

    def label(name):
        labels[name] = len(code)

    def la(reg, a):
        i(0x0F, 0, reg, a + 0x8000 >> 16)
        i(0x09, reg, reg, a)
    addiu, andi, ori, lbu, lhu, sh, sw, beq, bne = 0x09, 0x0C, 0x0D, 0x24, 0x25, 0x29, 0x2B, 4, 5
    addu, orr, sll, srl = 0x21, 0x25, 0, 2

    def nop():
        code.append(0)

    la(V0, buf)
    i(addiu, V0, T0, 0)
    i(addiu, V0, T1, 32)
    label("clear")
    i(sw, T0, 0, 0)
    i(addiu, T0, T0, 4)
    br(bne, T0, T1, "clear")
    nop()
    i(andi, A0, T2, 15)
    r(sll, T2, 0, T2, 1)          # t2 = bytes of columns to skip
    r(srl, T3, 0, A0, 4)
    la(T4, strings)
    r(addu, T3, T3, T4)           # t3 = next letter
    la(T5, offsets)
    la(T6, columns)
    i(ori, 0, T7, 0x80)           # t7 = pixel mask
    label("letter")
    i(lbu, T3, T0, 0)
    i(addiu, T3, T3, 1)
    br(beq, T0, 0, "out")
    r(addu, T0, T0, T0)
    r(addu, T0, T0, T5)
    i(lhu, T0, T8, 0)             # t8 = column, t9 = end of the letter
    i(lhu, T0, T9, 2)
    r(addu, T8, T8, T6)
    r(addu, T9, T9, T6)
    r(addu, T8, T8, T2)
    i(addiu, 0, T2, 0)
    label("column")
    br(beq, T8, T9, "letter")
    nop()
    i(lhu, T8, T0, 0)             # t0 = pixels, top row in bit 0
    i(addiu, V0, T1, 0)
    i(addiu, T8, T8, 2)
    label("pixel")
    br(beq, T0, 0, "next")
    i(andi, T0, A1, 1)
    br(beq, A1, 0, "blank")
    r(srl, T0, 0, T0, 1)
    i(lhu, T1, A1, 0)
    nop()
    r(orr, A1, A1, T7)
    i(sh, T1, A1, 0)
    label("blank")
    br(beq, 0, 0, "pixel")
    i(addiu, T1, T1, 2)
    label("next")
    r(srl, T7, 0, T7, 1)
    br(bne, T7, 0, "same byte")
    i(ori, 0, A1, 0x80)
    br(beq, 0, 0, "column")
    i(ori, 0, T7, 0x8000)
    label("same byte")
    br(bne, T7, A1, "column")     # back at bit 7: 16 columns done
    nop()
    label("out")
    code.append(RA << 21 | 8)
    nop()
    for at, to in fixes:
        code[at] |= labels[to] - at - 1 & 0xFFFF
    return struct.pack(f"<{len(code)}I", *code)


def script(text, strings, home, column0):
    """One line's script. strings: bytearray of 0-ended runs, appended to. home: screen x, y of the first cell."""
    ops = [(5, 0x1E)]
    cell, ink, vy = 0, None, None
    lines = runs(text)
    for n, row in enumerate(lines):
        x, hits = home[0], []
        for run_ink, s in row:
            pos = len(strings)
            strings += bytes(column0[c] for c in s) + b"\0"
            edges = [0]
            for c in s:
                edges.append(edges[-1] + width(c))
            for left in range(0, edges[-1], CELL):
                k = max(j for j in range(len(s)) if edges[j] <= left)
                shown = s[k:max(j for j in range(len(s)) if edges[j] < left + CELL) + 1]
                if shown.strip():
                    hits.append((run_ink, (pos + k) << 4 | left - edges[k], x + left))
            x += edges[-1]
        for m, (run_ink, code, sx) in enumerate(hits):
            if run_ink != ink:
                ops.append((0, run_ink))
                ink = run_ink
            ops.append((1, 0x140 + cell % CELLS_PER_ROW * 4))
            if vy != 0xB0 + cell // CELLS_PER_ROW * 16:
                vy = 0xB0 + cell // CELLS_PER_ROW * 16
                ops.append((2, vy))
            # the Japanese holds 60 frames after its first shout, which ends line 1
            ops.append((3, 60 if m == len(hits) - 1 and n < len(lines) - 1 else 2, code, sx, home[1] + n * 16))
            cell += 1
    assert cell <= 2 * CELLS_PER_ROW, text
    ops += [(5, 0x78), (0x10,)]
    return b"".join(struct.pack(f"<{len(op)}H", *op) for op in ops)


def english(exe, lines):
    """[(file offset, new bytes)] that make the EXE type `lines`."""
    homes = [glyphs(exe, a)[0][3:] for a in scripts(exe)]
    chars = sorted(set("".join(plain(t).replace("|", "") for t in lines)))
    columns, offsets = [], [0, 0]  # letter 0 ends a string
    for c in chars:
        columns += letter(c)
        offsets.append(2 * len(columns))
    column0 = {c: n + 1 for n, c in enumerate(chars)}
    strings = bytearray()
    parts = [script(t, strings, h, column0) for t, h in zip(lines, homes)]
    assert len(strings) < 0x1000
    parts += [bytes(strings), struct.pack(f"<{len(offsets)}H", *offsets), struct.pack(f"<{len(columns)}H", *columns),
              bytes(32), assemble(0, 0, 0, 0)]
    free, at = [list(s) for s in SPACE], [0] * len(parts)
    for n in sorted(range(len(parts)), key=lambda n: -len(parts[n])):
        size = -(-len(parts[n]) // 4) * 4
        home = next((f for f in free if f[1] - f[0] >= size), None)
        assert home, f"boss lines: no room for {size} bytes, free {[b - a for a, b in free]}"
        at[n], home[0] = home[0], home[0] + size
    strings_at, offsets_at, columns_at, buf_at, code_at = at[COUNT:]
    parts[-1] = assemble(buf_at, strings_at, offsets_at, columns_at)
    writes = [(a - BASE, p) for a, p in zip(at, parts)]
    assert struct.unpack_from("<I", exe, KROM_CALL - BASE)[0] == 0x0C000000 | KROM >> 2 & 0x3FFFFFF
    writes.append((KROM_CALL - BASE, struct.pack("<I", 0x0C000000 | code_at >> 2 & 0x3FFFFFF)))
    writes.append((TABLE - BASE, struct.pack(f"<{COUNT}I", *at[:COUNT])))
    # no Japanese stays behind in what the scripts leave free
    writes += [(a - BASE, bytes(b - a)) for a, b in free[:1] if b > a]
    return writes


def ranges():
    """File ranges english() may write."""
    return [(a - BASE, b - BASE) for a, b in SPACE] + [(TABLE - BASE, TABLE - BASE + 4 * COUNT),
                                                       (KROM_CALL - BASE, KROM_CALL - BASE + 4)]


def build_lines():
    en = {r["id"]: r["en"] for r in table(ROOT / "script" / "en" / "boss.tsv")}
    return [en[r["id"]] for r in table(ROOT / "script" / "boss.tsv")]


if __name__ == "__main__":
    for t in decode((ROOT / "work" / "x" / "BOKAN.EXE").read_bytes()):
        print(t)
