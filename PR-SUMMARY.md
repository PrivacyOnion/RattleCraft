# [agent] 10-tests-docs v2 — test client confirms teleports (RC-10) + live-test binary paths (RC-02)

## What changed
- `tests/test_v26_live_world.py` (RC-10): the test client now answers
  every clientbound Player Position And Look (`0x08`) with a serverbound
  Player Position And Look (`0x06`) confirm, like a real 1.8.9 client.
  The server only streams chunks after a movement packet, so without
  this reply `scan_at` teleported and then counted blocks in an empty
  chunk set — the likely reason stronghold/dungeon/mineshaft/fortress
  scans reported zero. Relative-flag fields (bits 0–4) are resolved
  against the current position/look. The confirm is sent from the reader
  loop, outside the dispatch lock. `on_ground=False` (the client has not
  landed); note the server should also reset fall distance on teleport —
  server-side, out of scope here.
- `tests/test_v26_live_world.py` (RC-10): `scan_at` now raises
  `RuntimeError` when a scan receives **no chunks**, instead of
  returning a zero Counter that reads as "structure missing".
- RC-02 paths: the three v26 matrices resolved the server binary under
  `tests/target/release/aura_rattle`. They now resolve
  `<repo>/target/release/aura_rattle`, with `RATTLECRAFT_BIN` override
  (`test_v26_live_world.py`, `test_v26_live_gameplay.py`,
  `test_v26_live_entities.py`). The gameplay suite's `sys.path` still
  points at `tests/` for its `test_v4` sibling import.
- `tests/test_teleport_confirm.py` (new): unit test, no server needed.

## Issues
RC-10 (test client confirms teleports) + RC-02 (paths the live tests
use). RC-10's remaining steps are explicitly **not** done here: re-run
the world matrix and post the new result for each orange line. That
needs a built server (RC-01) first.

## Evidence (honest)
- `python3 tests/test_teleport_confirm.py` → 8/8 PASS (absolute and
  relative `0x08` confirms, payload bytes, binary paths for all three
  matrices); also passes when run from a different cwd.
- `python3 -m py_compile` on the three modified suites → OK.
- The live matrix was **not** re-run (no binary / build manifest yet),
  so no FEATURES.md line changes and no claim that any orange line
  flips. Expect scan results to change once re-run — that is the point.

## Provenance
The scheduled Mistral agent run failed immediately (weekly Vibe quota
exhausted, resets 2027-01-01), so this fix was written manually
following RC-10/RC-02 and the agent reports, per the relaunch
instructions. Not merged — for review (Gemini Helium) as usual.
