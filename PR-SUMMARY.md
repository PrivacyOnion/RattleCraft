# [agent] 09-redstone-combat v2 — lava damage per dimension + Fire Resistance (RC-21)

## What changed
- `src/main.rt`, survival tick in `world_tick`: the block lookup for lava
  damage (and drowning, same bug) now uses the player's own dimension.
  Before, it cloned only Overworld edits and fell back to Overworld
  generation — or air outside the Overworld — so natural Nether lava
  lakes did **no damage**, and lava placed in the Overworld could burn a
  player standing at the same coordinates in the Nether/End.
  Now: edits are snapshotted per dimension (`edits` / `edits_nether` /
  `edits_end`) and generation falls back to `generated_block_dim`.
- Lava feet coordinates are floored instead of truncated (`as i32` read
  the wrong block at negative coordinates).
- Fire Resistance (effect 12, `duration > 0`) now blocks lava damage.
- `tests/test_lava_dimension.py` (new): static regression test.

## Issue
RC-21 (fix lava damage in the Nether and add burning) — partial:
- ✅ Lava hurts in all three dimensions, only where there is lava
  (by construction of the lookup; not yet live-proven).
- ✅ Fire Resistance works for lava damage.
- ❌ Burning after leaving lava / water extinguishing: **not**
  implemented here (needs a per-player fire-timer field; kept out of
  this minimal PR). RC-21 stays open for that part.

## Evidence (honest)
- `python3 tests/test_lava_dimension.py` → 7/7 PASS, including that
  Nether generation really emits lava (`11 << 4` lakes) for the lookup
  to find. Source-pattern check, **not live proof**: no build manifest /
  Rattle compiler in a fresh clone yet (RC-01), server not run here.
- Cost note: the tick now clones two extra edit maps per tick (Nether /
  End edits, usually small) on top of the existing Overworld clone. If
  profiling (RC-41) objects, snapshot only dimensions with players.
- No FEATURES.md line changed — zero new green claims.

## Provenance
The scheduled Mistral agent run failed immediately (weekly Vibe quota
exhausted, resets 2027-01-01), so this minimal fix was written manually
following RC-21 and the agent reports, per the relaunch instructions.
Not merged — for review (Gemini Helium) as usual.
