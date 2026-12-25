"""List Shift-JIS runs (full-width only) at any byte alignment, so a run that starts on an odd offset is not missed.

usage: sjis_scan.py [--swap | --strided] FILE.. [min_chars=4]   prints file, offset and text; noise is runs that do not
read as words. --strided: characters spaced apart, one per script record."""
import sys

import numpy as np


def runs(b, n=4):
    i, out = 0, []
    while i < len(b) - 1:
        j, s = i, []
        while j < len(b) - 1:
            c = b[j:j + 2]
            if 0x81 <= c[0] <= 0x84 or 0x88 <= c[0] <= 0x9F or 0xE0 <= c[0] <= 0xEA:
                try:
                    s.append(c.decode("cp932"))
                    j += 2
                    continue
                except UnicodeDecodeError:
                    pass
            break
        if len(s) >= n:
            out.append((i, "".join(s)))
            i = j
        else:
            i += 1
    return out


def swapped(b, n=4):
    """Runs stored as little-endian 16-bit words (BOKAN.EXE's memory card title is byte-swapped this way)."""
    out = []
    for start in (0, 1):
        s = bytearray(b[start:start + (len(b) - start) // 2 * 2])
        s[0::2], s[1::2] = s[1::2], s[0::2]
        out += [(off + start, t) for off, t in runs(bytes(s), n)]
    return sorted(out)


def strided(b, n=5):
    """Characters stored one per script record: n or more little-endian words of kana or kanji at one even gap of 4 to 32
    bytes, 2 or more of them kana. Finds the boss lines (tools/boss_lines.py), which runs() and swapped() can't."""
    w = np.frombuffer(b[:len(b) // 2 * 2], "<u2")
    lead, trail = w >> 8, w & 0xFF
    kana = (w >= 0x829F) & (w <= 0x8396) & (trail != 0x7F) & ((w <= 0x82F1) | (w >= 0x8340))
    ok = kana | (lead >= 0x88) & (lead <= 0x97) & (trail >= 0x40) & (trail <= 0xFC) & (trail != 0x7F) \
        | np.isin(w, [0x8141, 0x8142, 0x815B, 0x8148, 0x8149, 0x8158, 0x8175, 0x8176])
    out = {}
    for gap in range(2, 17):
        for s in range(gap):
            col, kan, words = ok[s::gap], kana[s::gap], w[s::gap]
            edge = np.flatnonzero(np.diff(np.concatenate(([0], col.astype(np.int8), [0]))))
            for i, j in zip(edge[::2], edge[1::2]):
                if j - i >= n and kan[i:j].sum() >= 2 and len(set(words[i:j].tolist())) >= 4:
                    text = b"".join(int(c).to_bytes(2, "big") for c in words[i:j]).decode("cp932", "replace")
                    out[int(s + i * gap) * 2] = text
    return sorted(out.items())


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a not in ("--swap", "--strided")]
    scan = swapped if "--swap" in sys.argv else strided if "--strided" in sys.argv else runs
    n = int(args[-1]) if len(args) > 1 and args[-1].isdigit() else 4
    for f in [a for a in args if not a.isdigit()]:
        for off, t in scan(open(f, "rb").read(), n):
            print(f"{f} {off:#08x} {t}")
