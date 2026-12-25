#!/usr/bin/env python3
"""Static regression test for RC-18 portal coordinate handling.

There is no build manifest / Rattle compiler in a fresh clone yet (RC-01),
so this cannot run the server. It pins the exact source patterns that were
wrong, so the truncation bug cannot silently come back:

- portal detection truncated px/py/pz with `as i32` (wrong block for
  negative coordinates: x=-0.5 read block 0 instead of -1);
- the End portal (119) only checked the feet block, never the head block;
- chunk centres after portal travel / in send_dimension / in streaming
  truncated before div_euclid(16), picking the wrong chunk at x/z < 0.

This is a source-pattern check, NOT live proof. FEATURES.md is unchanged.
Run: python3 tests/test_portal_floor_coords.py
"""
import os
import sys

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "..", "src", "main.rt")


def main():
    with open(SRC, encoding="utf-8") as f:
        src = f.read()
    checks = [
        ("portal feet/head use floored block coords via block_coord",
         "let bx = block_coord(px);" in src
         and "let by = block_coord(py);" in src
         and "let bz = block_coord(pz);" in src
         and "let feet = block_at_dim(&world, pdim, bx, by, bz);" in src
         and "let feet2 = block_at_dim(&world, pdim, bx, by + 1, bz);" in src
         and "v.floor().clamp(-30000000.0, 30000000.0) as i32" in src),
        ("old truncating portal lookup is gone",
         "block_at_dim(&world, pdim, px as i32, py as i32, pz as i32)" not in src),
        ("End portal triggers from head block too",
         src.count("(feet >> 4 == 119 || feet2 >> 4 == 119)") == 2),
        ("chunk centres floor before div_euclid via chunk_coord",
         "fn chunk_coord(v: f64) -> i32" in src
         and "b.div_euclid(16)" in src
         and "let ncx = chunk_coord(px);" in src
         and "pcx = chunk_coord(px);" in src
         and "pcx = (px as i32).div_euclid(16)" not in src
         and "let ncx = (px as i32).div_euclid(16)" not in src),
        # The math the fix relies on, for the record:
        ("floor(-0.5) is block -1, truncation would give 0",
         int(-0.5 // 1) == -1 and int(-0.5) == 0),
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
