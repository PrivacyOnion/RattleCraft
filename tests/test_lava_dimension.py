#!/usr/bin/env python3
"""Static regression test for RC-21 (lava damage per dimension).

No build manifest / Rattle compiler in a fresh clone yet (RC-01), so this
cannot run the server. It pins the source patterns that were wrong:

- the survival tick cloned only Overworld edits and fell back to Overworld
  generation (or air outside the Overworld), so natural Nether lava did no
  damage and Overworld lava could burn a player in the Nether/End;
- the lava feet lookup truncated coordinates with `as i32`;
- Fire Resistance (effect 12) was not checked before lava damage.

Source-pattern check, NOT live proof. FEATURES.md is unchanged. Burning
after leaving lava is still NOT implemented (see PR summary).
Run: python3 tests/test_lava_dimension.py
"""
import os
import sys

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "..", "src", "main.rt")


def main():
    src = ""
    for path in (SRC, os.path.join(os.path.dirname(SRC), "survival.rt")):
        with open(path, encoding="utf-8") as f:
            src += f.read()
    vit = src[src.index("pub fn vitals_tick("):]
    vit = vit[:vit.index("\npub fn ", 10)]
    checks = [
        ("the survival tick reads single blocks, no edit map copy (RC-41)",
         "edits" not in vit and vit.count("block_at_dim(world, *dim,") >= 3),
        ("lookup follows the player's dimension",
         "p.dim" in vit and "block_at_dim(world, 0" not in vit),
        ("old Overworld-only lookup is gone",
         "edits_c" not in src
         and "if pl.dim == 0 { generated_block(pl.x" not in src),
        ("lava feet coords are floored via block_coord, not truncated",
         "(block_coord(*x), block_coord(*y), block_coord(*z))" in vit
         and "v.floor().clamp(-30000000.0, 30000000.0) as i32" in src),
        ("Fire Resistance (effect 12) blocks lava and fire damage",
         "kind == HURT_FIRE && v19_effect_get(&pl.effects, 12) >= 0 { return false; }" in src),
        ("Nether generation really produces lava (11) to detect",
         "return 11 << 4; // lacs de lave" in src),
    ]
    failed = 0
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}: {name}")
        failed += 0 if ok else 1
    print(f"{len(checks) - failed}/{len(checks)} static checks pass "
          "(not live proof; see module docstring)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
