# Text engine

**There is almost no text encoding to extract:** the memory card title and the eight boss cut-in lines (own section
below). Every other Japanese string the player sees in game is pixels: a region of a TIM image. The movies carry spoken Japanese only. Same finding as desu-yo (`../time-bokan-series-bokan-desu-yo-en/docs/re/text.md`).

**Verified:**
- `tools/sjis_scan.py` (any byte alignment) and `--swap` (16-bit words byte-swapped) over `BOKAN.EXE`, `SLPS_006.09`,
  `BOKAN1-7.BIN`, `MOVIE1.BIN` and `RECDATA*.DAT` find one Japanese string, the rest noise (`拐跼棋瑩口`, mirrored
  pairs from lookup tables): `tests/test_recon.py`.
- That string is the memory card save title at `BOKAN.EXE` 0x8FA60, 34 bytes, Shift-JIS stored as little-endian
  16-bit words (each character's two bytes swapped): `「　ボカンと一発！　ドロンボー　」`. It shows only in the
  console's memory card manager. Just before it (0x8FA40) sits a 16-colour CLUT, so this is the save icon block.
  Row `card.title` in phase 4; English must be full-width Shift-JIS (the BIOS draws only those), same 34 bytes.
- `jpscan.py`'s hits are noise: misaligned pairs of that title and UTF-16 reads of pointer tables.
- ASCII strings are SDK messages, file names, a font order `ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:?!.()=+-"%`
  (EXE 0x225C, for the English HUD/ranking fonts in `KIHON`/`RNK`) and debug labels (`disc.md`).

**Guess, to confirm in phase 5:** menus and labels are sprites drawn from fixed UV rectangles held in overlay data or
code, so each label's size is data. Fit English inside the existing rectangles first, as desu-yo did.

So for this game:
- **Pointers:** the boss lines' table; the card title has a fixed slot. **Text ranges:** those two, plus the
  rectangles in `graphics.md`.
- **Control codes, table files:** only the boss scripts' opcodes. `tbl/` stays empty; `jp_left.py --sjis` can only confirm the absence, and
  must show the card title gone after the build.
- **Script source for translators:** the Japanese read from the images (phase 4), and transcripts of the movies.
- **Roundtrip test (phase 4):** decoding a TIM and re-encoding it gives identical bytes.

## Boss cut-in lines (issue 1: missed until after v1.0)

**Verified** (disassembly, all 8 lines seen in game with `tools/debug/` scenes `boss<n>`): when a stage's boss arrives, its overlay writes a line number 0-7 to 0x800CBDCC and spawns object 0x800B03DC (stage 6 twice, for its two
bosses). The heroes' cut-in opens a box and types the line from a script in `BOKAN.EXE`.

- Scripts: 8 pointers at 0x800B11A4, u16 opcodes at 0x800B0754-0x800B11A3, run by 8006B610 (pointer 0x800CBFCC,
  0x800CBFC4 = 0x10 when done). `0 ink`, `1 vram x`, `2 vram y`, `3 delay char x y`, `4 state`, `5 wait`, `0x10` end.
- Drawing: 8003D658(char, vram x, y, ink) is the only caller of `Krom2RawAdd` (B0:51h, stub 8008254C) in the EXE and
  overlays, so this is the only BIOS-font text. Each character gets a 16x16 cell at VRAM 0x140,0xB0 (2 rows of 16) and
  its own sprite, whose centre is the script's x, y.
- Why it was missed: every character is its own 14-byte record (x, char, place), so no two are adjacent and a scan for
  Shift-JIS runs sees nothing; the QA tours shot every 300 frames, but a line is up for about 280.
  `sjis_scan.py --strided` finds it, and finds nothing else in the 10 program files (`tests/test_boss.py`).
- English (`tools/boss_lines.py`): same opcodes and table; the char code names a 16 px slice of a text run, and a new
  glyph routine called in place of `Krom2RawAdd` draws the slice in Jersey 10. Scripts, letters and code sit in the old
  scripts' bytes and in the dead debug print 8007F014-8007FA8F (`state.md`).

## Voice (no on-screen text)

- The 6 FMVs carry spoken dialogue in XA audio with no subtitles (`disc.md`). English needs burned-in subtitles, as
  in desu-yo (its `tools/mdec.py`, `fmv_burn.py`, `fmv_transcribe.py`).
- In-game voice samples (`SOUND/SE1/VOICEA/B`) are the same lines the voice test lists in `CHRPLY2/OPTI_06`
  (Eh-ho!, Arahora-sassa!, Pochitto na!...). **Guess:** the gameplay voice needs no subtitles once that list is English.
