# [agent] 08-portals-spawners v2 — portal detection at negative coordinates (RC-18)

## What changed
- `src/main.rt`, movement handler: portal detection now floors the player
  position to block coordinates (`bx/by/bz`) instead of truncating with
  `as i32`. Truncation read the wrong block for negative coordinates
  (x = -0.5 read block 0 instead of -1), so a Nether/End portal at
  negative x/z could be missed or read from the neighbouring block.
- `src/main.rt`: the End portal (119) now also triggers from the head
  block (`feet2`), like the Nether portal (90) already did. Touching the
  exit portal with the head block only previously did nothing.
- `src/main.rt`: chunk centres after portal travel, in `send_dimension`,
  in the `/nether|/overworld|/end` command and in chunk streaming now
  floor before `div_euclid(16)`; truncation picked the wrong chunk
  square at negative x/z.
- `tests/test_portal_floor_coords.py` (new): static regression test
  pinning these source patterns.

## Issue
RC-18 (prove Nether fortress and portal travel) — this removes a concrete
portal-detection bug from the agent report (`agents/reports/10-portals.md`
§1.3). It does not by itself prove portal travel live.

## Evidence (honest)
- `python3 tests/test_portal_floor_coords.py` → 5/5 PASS. This is a
  source-pattern check, **not live proof**: a fresh clone has no build
  manifest / Rattle compiler yet (RC-01), so the server could not be
  built or run here.
- Diff re-read by hand; the `.floor() as i32` pattern mirrors existing
  code (fall damage, drowning). No FEATURES.md line changed — zero new
  green claims.
- Known remaining same-class spot, left untouched to keep this PR
  focused: slime-chunk check still truncates (`weather_is_slime_chunk`
  call in the movement handler).

## Provenance
The scheduled Mistral agent run failed immediately (weekly Vibe quota
exhausted, resets 2027-01-01), so this minimal fix was written manually
following the agent report, per the relaunch instructions. Not merged —
for review (Gemini Helium) as usual.
