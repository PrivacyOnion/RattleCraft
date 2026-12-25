#!/usr/bin/env python3
"""RC-19: water and lava spread like vanilla 1.8.9 (BlockDynamicLiquid).

Every scene is built on a flat world and read from Block Change packets:
the shape and timing of a spread, the way to the nearest drop, infinite water,
drying up, hardening with lava, and a source left in mid-air.

    RATTLECRAFT_BIN=$PWD/target/release/rattlecraft python3 tests/test_rc19_fluids.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _server_bin import require_server_bin
import test_v26_live_world as w

RESULTS = []
FLOOR = 64  # first free layer above the grass of a flat world


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f" -- {detail}"), flush=True)


class Player(w.MCClient):
    """Client that also remembers when each block change arrived."""

    def __init__(self, *args):
        super().__init__(*args)
        self.when = {}

    def _dispatch(self, pid, data):
        super()._dispatch(pid, data)
        if pid == 0x23:
            x, y, z, _ = w.dec_pos(data, 0)
            self.when.setdefault((x, y, z), time.monotonic())

    def put(self, x, y, z, block, meta=0):
        self.chat(f"/setblock {x} {y} {z} {block} {meta}")
        self.wait_until(lambda c: c.blocks.get((x, y, z)) == (block << 4 | meta), 3.0)

    def goto(self, x, y, z):
        n = len(self.pos_corrections)
        self.chat(f"/tp Anna {x + 0.5} {y} {z + 0.5}")
        self.wait_until(lambda c: len(c.pos_corrections) > n, 5.0)
        time.sleep(0.3)

    def fluid(self, ids):
        """{(x, y, z): level} of the changed cells that hold one of `ids`."""
        return {p: s & 15 for p, s in dict(self.blocks).items() if s >> 4 in ids}


def scenes(a):
    water, lava = (8, 9), (10, 11)
    a.chat("/gamemode 1")
    a.chat("/gamerule randomTickSpeed 0")

    # 1. Flat ground: a diamond of radius 7, one level lower per block, 5 ticks per block.
    x, z = 100, 100
    a.goto(x, FLOOR + 6, z)
    a.put(x, FLOOR, z, 9)
    time.sleep(3.0)
    got = a.fluid(water)
    want = {(x + dx, FLOOR, z + dz): abs(dx) + abs(dz)
            for dx in range(-7, 8) for dz in range(-7, 8) if abs(dx) + abs(dz) <= 7}
    wrong = {p: (want.get(p), got.get(p)) for p in set(want) | set(got) if want.get(p) != got.get(p)}
    check("water covers 7 blocks of flat ground, one level lower each", not wrong,
          f"{len(wrong)} cells differ, e.g. {list(wrong.items())[:5]}")
    span = a.when.get((x + 7, FLOOR, z), 0) - a.when.get((x + 1, FLOOR, z), 0)
    check("each step takes 5 ticks", 1.35 <= span <= 1.75, f"6 steps took {span:.2f} s, expected 1.5 s")

    # 2. Taking the source away dries everything up.
    a.put(x, FLOOR, z, 0)
    a.wait_until(lambda c: not c.fluid(water), 12.0)
    check("water dries up without its source", not a.fluid(water), f"{len(a.fluid(water))} cells left")

    # 3. A hole 3 blocks to the east: water goes there and nowhere else.
    x, z = 140, 100
    a.goto(x, FLOOR + 6, z)
    a.put(x + 3, FLOOR - 1, z, 0)
    a.put(x, FLOOR, z, 9)
    time.sleep(2.5)
    got = set(a.fluid(water))
    path = {(x + i, FLOOR, z) for i in range(4)} | {(x + 3, FLOOR - 1, z)}
    check("water takes the shortest way to a drop", path <= got and (x - 1, FLOOR, z) not in got
          and (x, FLOOR, z + 1) not in got, sorted(got)[:12])

    # 4. Two sources with one cell between them make a third.
    x, z = 180, 100
    a.goto(x, FLOOR + 6, z)
    for dx, dz in ((-2, 0), (2, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
        a.put(x + dx, FLOOR, z + dz, 1)
    a.put(x - 1, FLOOR, z, 9)
    a.put(x + 1, FLOOR, z, 9)
    time.sleep(1.5)
    check("two sources create a third", a.fluid(water).get((x, FLOOR, z)) == 0,
          a.blocks.get((x, FLOOR, z)))

    # 5. Lava on flat ground: levels 2, 4 and 6, so 3 blocks, 30 ticks per block.
    x, z = 220, 100
    a.goto(x, FLOOR + 6, z)
    a.put(x, FLOOR, z, 11)
    time.sleep(6.5)
    got = a.fluid(lava)
    want = {(x + dx, FLOOR, z + dz): 2 * (abs(dx) + abs(dz))
            for dx in range(-3, 4) for dz in range(-3, 4) if abs(dx) + abs(dz) <= 3}
    check("lava covers 3 blocks of flat ground", got == want,
          f"{len(got)} cells, expected {len(want)}: {sorted(got.items())[:6]}")
    span = a.when.get((x + 3, FLOOR, z), 0) - a.when.get((x + 1, FLOOR, z), 0)
    check("each lava step takes 30 ticks", 2.8 <= span <= 3.3, f"2 steps took {span:.2f} s, expected 3 s")

    # 6. Water next to a lava source makes obsidian; next to flowing lava, cobblestone.
    a.put(x, FLOOR + 1, z, 9)
    a.wait_until(lambda c: c.blocks.get((x, FLOOR, z)) == 49 << 4, 3.0)
    check("water turns a lava source into obsidian", a.blocks.get((x, FLOOR, z)) == 49 << 4,
          a.blocks.get((x, FLOOR, z)))
    a.wait_until(lambda c: c.blocks.get((x + 1, FLOOR, z)) == 4 << 4, 3.0)
    check("water turns flowing lava into cobblestone", a.blocks.get((x + 1, FLOOR, z)) == 4 << 4,
          a.blocks.get((x + 1, FLOOR, z)))

    # 7. Water washes a torch away and drops it.
    x, z = 260, 100
    a.goto(x, FLOOR + 6, z)
    a.put(x + 1, FLOOR, z, 50, 5)
    n = len(a.spawned_objects)
    a.put(x, FLOOR, z, 9)
    a.wait_until(lambda c: any(o["kind"] == 2 for o in c.spawned_objects[n:]), 3.0)
    check("water washes a torch away and drops it",
          any(o["kind"] == 2 for o in a.spawned_objects[n:]) and (x + 1, FLOOR, z) in a.fluid(water))

    # 8. A source 40 blocks up: 5 columns and a puddle. It used to flood without end.
    x, z = 300, 100
    a.goto(x, FLOOR + 6, z)
    a.put(x, FLOOR + 40, z, 9)
    time.sleep(16.0)
    first = {p for p in a.fluid(water) if abs(p[0] - x) <= 20}
    time.sleep(2.0)
    after = {p for p in a.fluid(water) if abs(p[0] - x) <= 20}
    columns = {(p[0], p[2]) for p in after if p[1] > FLOOR}
    check("a source in mid-air falls in 5 columns", len(columns) == 5, f"{len(columns)} columns")
    # 5 columns of 40 cells above a diamond of radius 8 (145 cells).
    check("and settles in a puddle", first == after and len(after) == 5 * 40 + 145,
          f"{len(first)} then {len(after)} cells")
    n = len(a.chats)
    a.chat("/tps")
    a.wait_until(lambda c: len(c.chats) > n, 3.0)
    found = re.search(r"(\d+(?:[.,]\d+)?)", " ".join(a.chats[n:]))
    check("the server keeps 20 ticks per second",
          found and float(found[1].replace(",", ".")) >= 19.0, a.chats[n:])


def main():
    port = w.free_port()
    d = tempfile.mkdtemp(prefix="rc19_")
    with open(os.path.join(d, "server.properties"), "w") as f:
        f.write("level-type=FLAT\nspawn-monsters=false\n")
    srv = subprocess.Popen([require_server_bin(), str(port), "--op", "Anna"], cwd=d,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                a = Player("127.0.0.1", port, "Anna")
                a.login()
                break
            except OSError:
                time.sleep(0.1)
        time.sleep(0.5)
        scenes(a)
        a.close()
    finally:
        srv.terminate()
        srv.wait(timeout=10)
        shutil.rmtree(d, ignore_errors=True)
    print(f"{sum(RESULTS)}/{len(RESULTS)} PASS")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
