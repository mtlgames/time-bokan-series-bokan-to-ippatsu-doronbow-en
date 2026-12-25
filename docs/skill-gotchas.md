# Skill gotchas

One line each: the skill reference file it belongs in, then the fact.

- `platform-ps1.md`: "no text encoding" needs a second proof: list the callers of `Krom2RawAdd` (B0:51h). Doronbow's boss
  lines store one character per script record, so run-based Shift-JIS scans (`jp_left.py`, `jpscan.py`) miss them.
