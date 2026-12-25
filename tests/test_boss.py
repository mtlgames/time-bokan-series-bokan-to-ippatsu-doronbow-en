"""The boss cut-in lines (tools/boss_lines.py): found by the scan, read back from the disc, and drawn by our glyph code."""
import faulthandler
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import boss_lines as bl
import build
import disc
import sjis_scan

BIN = build.ROM / build.TRACK1
pytestmark = pytest.mark.skipif(not BIN.exists(), reason="needs the dump in rom/")
PROGRAMS = ["BOKAN.EXE", "SLPS_006.09", "MOVIE1.BIN"] + [f"BOKAN{n}.BIN" for n in range(1, 8)]


@pytest.fixture(scope="module")
def programs():
    d = disc.Disc(str(BIN))
    return {p: d.read("/" + p) for p in PROGRAMS}


@pytest.fixture(scope="module")
def patched():
    return build.english_files(disc.Disc(str(BIN)))[build.EXE]


def test_scan_finds_the_lines_and_nothing_else(programs):
    hits = {(p, off) for p, b in programs.items() for off, _ in sjis_scan.strided(b)}
    exe = {off for p, off in hits if p == "BOKAN.EXE"}
    assert len(exe) == len(hits), "only the EXE holds spaced-out Japanese"
    first, last = bl.SPACE[0][0] - bl.BASE, bl.SPACE[0][1] - bl.BASE
    starts = [a - bl.BASE for a in bl.scripts(programs["BOKAN.EXE"])]
    lines = {max(s for s in starts if s <= off) for off in exe if first <= off < last}
    assert lines == set(starts)
    assert all(first <= off < last or 0x8FA60 <= off < 0x8FA82 for off in exe)  # the rest is the card title


def test_one_caller_draws_the_bios_font(programs):
    """Krom2RawAdd is the only way to the BIOS font; a second caller would be more text."""
    jal = 0x0C000000 | bl.KROM >> 2 & 0x3FFFFFF
    calls = [(p, int(i) * 4) for p, b in programs.items()
             for i in np.flatnonzero(np.frombuffer(b[:len(b) // 4 * 4], "<u4") == jal)]
    assert calls == [("BOKAN.EXE", bl.KROM_CALL - bl.BASE)]


def test_script_reads_back_from_the_disc(programs):
    assert bl.decode(programs["BOKAN.EXE"]) == [r["jp"] for r in bl.table(ROOT / "script" / "boss.tsv")]


def test_no_japanese_left(patched):
    assert sjis_scan.strided(patched) == []


def test_glyph_code_draws_the_english(patched):
    """Runs the patched EXE's glyph routine on every cell and rebuilds each line from the cells' screen places."""
    uc = pytest.importorskip("unicorn")
    from unicorn import mips_const as m
    faulthandler.disable()  # unicorn's own handled faults on Windows print a traceback each
    cpu = uc.Uc(uc.UC_ARCH_MIPS, uc.UC_MODE_MIPS32 | uc.UC_MODE_LITTLE_ENDIAN)
    cpu.mem_map(0, 0x200000)
    cpu.mem_write(0x10000, patched[0x800:])
    entry = (struct.unpack_from("<I", patched, bl.KROM_CALL - bl.BASE)[0] & 0x3FFFFFF) << 2
    assert entry | 0x80000000 != bl.KROM
    for text, a in zip(bl.build_lines(), bl.scripts(patched)):
        cells = bl.glyphs(patched, a)
        x0, y0 = cells[0][3:]
        got = np.zeros((2, bl.ROWS, bl.MAX_W + bl.CELL), int)
        for ink, code, _, x, y in cells:
            cpu.reg_write(m.UC_MIPS_REG_4, code)
            cpu.reg_write(m.UC_MIPS_REG_31, 0x80000100)
            cpu.emu_start(entry | 0x80000000, 0x80000100, count=5000)
            at = cpu.reg_read(m.UC_MIPS_REG_2) & 0x1FFFFF
            bits = np.unpackbits(np.frombuffer(bytes(cpu.mem_read(at, 2 * bl.ROWS)), np.uint8)).reshape(bl.ROWS, 16)
            got[(y - y0) // 16][:, x - x0:x - x0 + 16] += bits * ink
        want = np.zeros_like(got)
        for n, row in enumerate(bl.runs(text)):
            x = 0
            for ink, s in row:
                for c in s:
                    for col in bl.letter(c):
                        want[n, :, x] = [ink * (col >> y & 1) for y in range(bl.ROWS)]
                        x += 1
        assert (got == want).all(), text
