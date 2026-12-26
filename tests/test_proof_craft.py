#!/usr/bin/env python3
"""Proofs for sections 8 to 12 of FEATURES.md: windows, crafting, furnace,
enchantments and brewing. Every recipe of 1.8 is really crafted.

Run: python3 tests/test_proof_craft.py [-k text] [-j 4]
"""
import os
import re
import struct
import time

from prooflib import (EMPTY, FLOOR, Arena, check, main, near, nbt_enchants, proof)

HERE = os.path.dirname(os.path.abspath(__file__))
Y = FLOOR + 1


def cell(t):
    if t == ".": return None
    i, _, m = t.partition(":")
    return int(i), int(m or 0)


def load():
    """[(grid of 9 cells, shaped, width, height, (id, meta, count))]"""
    out = []
    for line in open(os.path.join(HERE, "data", "recipes_1_8.txt")):
        if line.startswith("#"): continue
        kind, body, res = line.split()
        rows = [[cell(t) for t in r.split(",")] for r in body.split("/")]
        if kind == "L":
            flat = rows[0]; n = 1 if len(flat) == 1 else 2 if len(flat) <= 4 else 3
            rows = [flat[i:i + n] for i in range(0, len(flat), n)]
        g = [None] * 9
        for y, r in enumerate(rows):
            for x, c in enumerate(r): g[y * 3 + x] = c
        i, m, n = map(int, re.match(r"(\d+):(\d+)x(\d+)", res).groups())
        out.append((g, kind == "S", max(map(len, rows)), len(rows), (i, m, n)))
    return out


RECIPES = load()
DOORS = {324, 330, 427, 428, 429, 430, 431}
TOOLS = set(range(256, 260)) | set(range(267, 280)) | {283, 284, 285, 286, 290, 291, 292, 293, 294, 259, 261, 262, 346, 359, 398}
TOOLS |= set(range(298, 318))
REDSTONE = {23, 25, 27, 28, 29, 33, 46, 66, 69, 70, 72, 76, 75, 77, 84, 96, 107, 123, 131, 143, 146, 147, 148, 151, 152, 154, 157, 158,
            167, 183, 184, 185, 186, 187, 328, 331, 342, 343, 345, 347, 356, 404, 407, 408} | DOORS
BASIC = {5, 280, 58, 50}
DYES = {351, 95, 159, 160, 171, 35, 425}


def craft_here(p, grid, small=False, shift=True):
    """Lay the grid with real clicks. Returns (shown result, slots after taking it)."""
    kinds = {}
    for c in grid:
        if c: kinds[c] = kinds.get(c, 0) + 1
    base_slot = 36 if small else 37          # first hotbar slot in this window
    for i, (c, n) in enumerate(kinds.items()):
        nbt = c[2] if len(c) > 2 else b""
        left = n; row = 0
        size = 1 if c[0] in ONE else 16 if c[0] in SIXTEEN else 64
        # stacks of 1 (buckets, tools) take one slot each
        spots = []
        while left > 0:
            slot = 36 + i if row == 0 else 9 + i * 3 + row - 1
            p.put(slot, (c[0], min(size, left), c[1], nbt)); spots.append(slot); left -= min(size, left); row += 1
        kinds[c] = spots
    cells = {0: 1, 1: 2, 3: 3, 4: 4} if small else {k: k + 1 for k in range(9)}
    w = lambda slot: slot if small else slot + 1
    for c, spots in kinds.items():
        size = 1 if c[0] in ONE else 16 if c[0] in SIXTEEN else 64
        where = [k for k in range(9) if grid[k] == c]
        while where:
            now, where = where[:size], where[size:]
            p.click(w(spots.pop(0)), wait=0)
            for k in now: p.click(cells[k], 1, wait=0)
    p.settle(6)
    slots = list(p.inv if small else p.win[2])
    shown = slots[0]
    p.click(0, 0, 1 if shift else 0, wait=0); p.settle(6)
    after = list(p.inv if small else p.win[2])
    return shown, after


ONE = {335, 326, 327, 261, 346, 325, 387, 386} | (TOOLS - {262}) | {282, 355, 333}
SIXTEEN = {332, 344, 368, 425, 390, 387}


def clean(p, small, after):
    """Empty every slot, grid included."""
    lo = 9 if small else 10
    for k in range(1, 5 if small else 10):
        if after[k][0] > 0: p.click(k, 0, 0, wait=0); p.click(-999, 0, 0, wait=0)
    p.settle(6)
    for s in range(9, 45): p.put(s, EMPTY)
    p.click(lo, 0, 0, item=EMPTY, wait=0); p.settle(6)


def craft_all(todo, workers=2, small=False):
    """Craft every recipe of the list; the result taken must be the vanilla one."""
    from concurrent.futures import ThreadPoolExecutor
    with Arena(size=10) as w:
        players = [w.a] + [w.player(n) for n in ("Bob", "Cleo", "Dora")[:workers - 1]]
        for i, p in enumerate(players):
            if i: p.tp(8.5 + 3 * i, Y, 8.5)
            if not small:
                w.a.setblock(8 + 3 * i, Y, 11, 58)
        time.sleep(0.3)

        def work(i):
            p = players[i]; bad = []
            for s in range(1, 45): p.put(s, EMPTY)
            if not small: p.open((8 + 3 * i, Y, 11), "crafting_table")
            for g, shaped, rw, rh, res in todo[i::len(players)]:
                shown, after = craft_here(p, g, small)
                want = (res[0], res[2], res[1])
                got = sum(s[1] for s in after[9 if small else 10:] if (s[0], s[2]) == (res[0], res[1]))
                rest = [s[0] for s in after[1:5 if small else 10] if s[0] > 0]
                buckets = sum(1 for c in g if c and c[0] in (335, 326, 327))
                if shown[:3] != want or got != res[2] or rest != [325] * buckets:
                    bad.append(f"{[c for c in g if c]} -> {shown[:3]} (taken {got}, left {rest}) instead of {want}")
                clean(p, small, after)
            return bad
        with ThreadPoolExecutor(len(players)) as ex: bad = sum(ex.map(work, range(len(players))), [])
    check(not bad, f"{len(bad)}/{len(todo)} wrong: " + "; ".join(bad[:6]))
    return f"{len(todo)} recipes crafted and taken"


def fits_small(r): return r[2] <= 2 and r[3] <= 2


@proof("Craft 2×2 dans l'inventaire")
def craft_2x2():
    todo = [r for r in RECIPES if fits_small(r) and r[4][0] not in TOOLS]
    return craft_all(todo, 2, small=True) + " in the player's own 2x2 grid"


@proof("Recettes de base (planches, bâtons, établi, torches)")
def craft_basic():
    todo = [r for r in RECIPES if r[4][0] in BASIC]
    for wood in range(6):  # any plank makes sticks and tables
        todo.append(([(5, wood), None, None, (5, wood)] + [None] * 5, True, 1, 2, (280, 0, 4)))
        todo.append(([(5, wood), (5, 5 - wood), None, (5, wood), (5, wood)] + [None] * 4, True, 2, 2, (58, 0, 1)))
    todo.append(([(263, 1), None, None, (280, 0)] + [None] * 5, True, 1, 2, (50, 0, 4)))
    out = craft_all(todo, 2)
    with Arena(size=6) as w:  # shift-click crafts until the grid is empty
        a = w.a
        for s in range(1, 45): a.put(s, EMPTY)
        a.put(36, (17, 10, 0, b"")); a.click(36, wait=0); a.click(1, wait=0); a.settle()
        a.click(0, 0, 1); a.settle()
        check(a.count(5, 0) == 40 and a.count(17) == 0, f"shift-click gave {a.count(5, 0)} planks from 10 logs")
        a.put(9, (3, 5, 0, b"")); a.click(9, wait=0); a.click(1, wait=0); a.settle()
        check(a.inv[0][0] < 0, "dirt crafts something")
    return out + "; shift-click: 10 logs -> 40 planks"


@proof("Recettes outils/armures/armes")
def craft_tools():
    todo = [r for r in RECIPES if r[4][0] in TOOLS]
    # wooden tools take any plank, and a mirrored axe is still an axe
    todo.append(([(5, 3), (5, 1), None, (280, 0), (5, 2), None, (280, 0), None, None], True, 2, 3, (271, 0, 1)))
    todo.append(([(265, 0), (265, 0), None, (280, 0), (265, 0), None, (280, 0), None, None], True, 2, 3, (258, 0, 1)))
    todo = [r for r in todo if not (sum(1 for c in r[0] if c) == 2 and [c for c in r[0] if c][0][0] == r[4][0])]
    return craft_all(todo, 3)


@proof("Recettes redstone, rails, pistons, hoppers…")
def craft_redstone():
    return craft_all([r for r in RECIPES if r[4][0] in REDSTONE], 3)


@proof("Établi 3×3 et recettes vanilla (~200 recettes 1.8.9)")
def craft_table():
    todo = [r for r in RECIPES if r[4][0] not in TOOLS | REDSTONE | BASIC | DYES]
    return craft_all(todo, 3)


@proof("Recettes teintures, laine colorée, verre teinté, bannières")
def craft_dyes():
    todo = [r for r in RECIPES if r[4][0] in DYES]
    for d in range(15): todo.append(([(35, 0), (351, d)] + [None] * 7, False, 2, 1, (35, 15 - d, 1)))
    for c in range(16):
        w = (35, c)
        todo.append(([w, w] + [None] * 7, True, 2, 1, (171, c, 3)))
        todo.append(([w] * 6 + [None, (280, 0), None], True, 3, 3, (425, 15 - c, 1)))
    out = craft_all(todo, 3)
    # The 38 banner patterns, each drawn with its own dye.
    shapes = {"bl": "......#..", "br": "........#", "tl": "#........", "tr": "..#......", "bs": "......###", "ts": "###......",
              "ls": "#..#..#..", "rs": "..#..#..#", "cs": ".#..#..#.", "ms": "...###...", "drs": "#...#...#", "dls": "..#.#.#..",
              "ss": "#.##.#...", "cr": "#.#.#.#.#", "sc": ".#.###.#.", "bt": "....#.#.#", "tt": "#.#.#....", "bts": "...#.#.#.",
              "tts": ".#.#.#...", "ld": "##.#.....", "rd": ".....#.##", "lud": "...#..##.", "rud": ".##..#...", "mc": "....#....",
              "mr": ".#.#.#.#.", "vh": "##.##.##.", "hh": "######...", "vhr": ".##.##.##", "hhb": "...######", "bo": "####.####",
              "gra": "#.#.#..#.", "gru": ".#..#.#.#"}
    extra = {"cbo": (106, 0), "bri": (45, 0), "cre": (397, 4), "sku": (397, 1), "flo": (38, 8), "moj": (322, 1)}
    with Arena(size=6) as w:
        a = w.a; a.setblock(8, Y, 11, 58); time.sleep(.2); a.open((8, Y, 11), "crafting_table")
        jobs = []
        for i, (code, s) in enumerate(shapes.items()):
            g = [(351, i % 16) if ch == "#" else None for ch in s]
            free = [k for k in range(9) if g[k] is None]; g[free[-1]] = (425, 4); jobs.append((code, i % 16, g))
        for code, it in extra.items(): jobs.append((code, 5, [(425, 4), it, (351, 5)] + [None] * 6))
        bad = []
        for code, dye, g in jobs:
            shown, after = craft_here(a, g)
            want = b"\x08\x00\x07Pattern" + struct.pack(">H", len(code)) + code.encode()
            if shown[:3] != (425, 1, 4) or want not in shown[3] or b"\x03\x00\x05Color" + struct.pack(">i", dye) not in shown[3]:
                bad.append((code, shown))
            clean(a, False, after)
        check(not bad, f"{len(bad)}/38 banner patterns wrong: {bad[:3]}")
    return out + f"; {len(jobs)} banner patterns with their colour"


@proof("Recettes spéciales (cartes, livres, feux d'artifice, réparation)")
def craft_special():
    with Arena(size=6) as w:
        a = w.a; a.setblock(8, Y, 11, 58); time.sleep(.2); a.open((8, Y, 11), "crafting_table")
        seen = []

        def make(what, grid, want, *inside):
            shown, after = craft_here(a, grid + [None] * (9 - len(grid)))
            check(shown[:3] == want, f"{what}: {shown[:3]} instead of {want}")
            for b in inside: check(b in shown[3], f"{what}: {b} missing from {shown[3]}")
            seen.append(what); keep = after; clean(a, False, after)
            return shown, keep
        ints = lambda *v: struct.pack(">i", len(v)) + b"".join(struct.pack(">i", x) for x in v)
        red, blue = 11743532, 2437522   # ItemDye.dyeColors[1] and [4]
        star, _ = make("star", [(289, 0), (351, 1), (264, 0), (348, 0), (371, 0)], (402, 1, 0),
                       b"\x0b\x00\x06Colors" + ints(red), b"\x01\x00\x04Type\x02", b"\x01\x00\x05Trail\x01", b"\x01\x00\x07Flicker\x01")
        fade, _ = make("fade", [(402, 0, star[3]), (351, 4)], (402, 1, 0), b"\x0b\x00\x0aFadeColors" + ints(blue), b"\x0b\x00\x06Colors" + ints(red))
        make("rocket", [(339, 0), (289, 0), (289, 0), (402, 0, fade[3])], (401, 1, 0), b"\x01\x00\x06Flight\x02", b"Explosions", b"\x0b\x00\x06Colors" + ints(red))
        book = b"\x0a\x00\x00\x08\x00\x05title\x00\x04Test\x08\x00\x06author\x00\x04Anna\x09\x00\x05pages\x08\x00\x00\x00\x01\x00\x0a{\"text\":1}\x00"
        copy, after = make("book copy", [(387, 0, book), (386, 0), (386, 0)], (387, 2, 0), b"\x03\x00\x0ageneration" + struct.pack(">i", 1), b"Test")
        check(any(s[0] == 387 for s in after[1:10]), "the original book did not stay in the grid")
        make("map copies", [(358, 7), (395, 0), (395, 0)], (358, 3, 7))
        leather, _ = make("dyed leather", [(299, 0), (351, 1)], (299, 1, 0), b"\x03\x00\x05color")
        col = struct.unpack(">i", leather[3].split(b"\x05color")[1][:4])[0]
        check(col >> 16 > (col >> 8 & 255) * 2, f"red leather has colour {col:06x}")
        make("writable book", [(288, 0), (340, 0), (351, 0)], (386, 1, 0))
        make("ender eye", [(368, 0), (377, 0)], (381, 1, 0))
        make("fire charge", [(289, 0), (377, 0), (263, 1)], (385, 3, 0))
        a.close_window()
    return ", ".join(seen)


@proof("Réparation par combinaison sur enclume/grille")
def craft_repair():
    with Arena(size=6) as w:
        a = w.a
        # 2x2 grid: remaining uses add up, plus 5 %, and enchantments are lost.
        full = 250
        shown, after = craft_here(a, [(257, 200, nbt_enchants([(32, 3)])), (257, 180), None, None, None, None, None, None, None], small=True)
        want = full - ((full - 200) + (full - 180) + full * 5 // 100)
        check(shown[:3] == (257, 1, want) and not shown[3], f"grid repair {shown} instead of damage {want}")
        clean(a, True, after)
        a.put(36, (257, 1, 10, b"")); a.put(37, (278, 1, 10, b"")); a.click(36, wait=0); a.click(1, wait=0); a.click(37, wait=0); a.click(2, wait=0); a.settle()
        check(a.inv[0][0] < 0, "two different tools combine")
        a.click(1, 0, 1, wait=0); a.click(2, 0, 1, wait=0); a.settle()
        # Anvil: bonus 12 %, enchantments kept, levels paid.
        a.setblock(8, Y, 11, 145); time.sleep(.2)
        a.cmd("/xp 30L Anna")
        a.put(36, (276, 1, 1000, nbt_enchants([(16, 2)]))); a.put(37, (276, 1, 1200, nbt_enchants([(16, 2)])))
        a.survive(); a.open((8, Y, 11), "anvil")
        a.click(30); a.click(0); a.click(31); a.click(1); a.settle(); time.sleep(.1)
        out = a.win[2][2]
        dmg = 1561 - ((1561 - 1000) + (1561 - 1200) + 1561 * 12 // 100)
        check(out[:3] == (276, 1, dmg), f"anvil shows {out[:3]} instead of damage {dmg}")
        check(b"\x02\x00\x03lvl\x00\x03" in out[3], f"Sharpness II + II is not III: {out[3]}")
        lvl = a.xp_level
        a.click(2, 0, 1); a.settle(); time.sleep(.2)
        check(a.xp_level < lvl and a.count(276) == 1, f"level {lvl} -> {a.xp_level}, swords {a.count(276)}")
    return f"grid 200+180 -> {want}; anvil 1000+1200 -> {dmg} with Sharpness III for {lvl - a.xp_level} levels"


# ---------------------------------------------------------------- furnace
SMELT = [((319, 0), (320, 0), .35), ((363, 0), (364, 0), .35), ((365, 0), (366, 0), .35), ((349, 0), (350, 0), .35), ((349, 1), (350, 1), .35),
         ((411, 0), (412, 0), .35), ((423, 0), (424, 0), .35), ((392, 0), (393, 0), .35),
         ((12, 0), (20, 0), .1), ((12, 1), (20, 0), .1), ((4, 0), (1, 0), .1), ((337, 0), (336, 0), .3), ((82, 0), (172, 0), .35),
         ((17, 0), (263, 1), .15), ((17, 3), (263, 1), .15), ((162, 1), (263, 1), .15), ((87, 0), (405, 0), .1), ((98, 0), (98, 2), .1),
         ((81, 0), (351, 2), .2), ((19, 1), (19, 0), .15), ((15, 0), (265, 0), .7), ((14, 0), (266, 0), 1.0), ((56, 0), (264, 0), 1.0),
         ((21, 0), (351, 4), .2), ((73, 0), (331, 0), .7), ((129, 0), (388, 0), 1.0), ((16, 0), (263, 0), .1), ((153, 0), (406, 0), .2)]


def cook(rows, count=1, fuel=(263, 0)):
    """One furnace per row, loaded by hand. Returns what came out and the time it took."""
    with Arena(size=16) as w:
        a = w.a; at = [(2 + 2 * (i % 7), Y, 4 + 3 * (i // 7)) for i in range(len(rows))]
        for p in at: a.setblock(*p, 61, 2)
        time.sleep(.3)
        a.ticking = True
        t0 = {}
        for p, (raw, _, _) in zip(at, rows):
            a.tp(p[0] + .5, Y, p[2] + 1.5, wait=0.1)
            a.put(36, (raw[0], count, raw[1], b"")); a.put(37, (fuel[0], 1, fuel[1], b""))
            a.open(p, "furnace"); a.click(30, wait=0); a.click(0, wait=0); a.click(31, wait=0); a.click(1, wait=0); a.settle(); t0[p] = time.monotonic()
            a.close_window()
        out = {}
        end = time.monotonic() + 12 * count + 8
        time.sleep(max(0, 10.4 * count - (time.monotonic() - t0[at[0]])))
        for p, (raw, _, _) in zip(at, rows):
            a.tp(p[0] + .5, Y, p[2] + 1.5, wait=0.1)
            a.open(p, "furnace")
            a.wait_until(lambda c: c.win[2][2][1] >= count, max(1, end - time.monotonic()))
            out[raw] = list(a.win[2][:3]); a.close_window()
    return out


def check_cook(rows):
    got = cook(rows); bad = {r[0]: got[r[0]][2] for r in rows if got[r[0]][2][:3] != (r[1][0], 1, r[1][1])}
    check(not bad, f"wrong: {bad}")
    return ", ".join(f"{r[0][0]}:{r[0][1]}->{r[1][0]}:{r[1][1]}" for r in rows)


@proof("Cuisson des aliments")
def cook_food():
    with Arena(size=8) as w:  # raw clownfish and pufferfish do not cook
        a = w.a; a.setblock(8, Y, 11, 61, 2); time.sleep(.2)
        a.put(36, (349, 1, 2, b"")); a.put(37, (263, 1, 0, b"")); a.open((8, Y, 11), "furnace")
        a.click(30); a.click(0); a.click(31); a.click(1); a.settle(); time.sleep(.5)
        check(a.win[2][1][0] == 263, "a clownfish burns coal")
    return check_cook(SMELT[:8]) + "; clownfish refused"


@proof("Fabrication verre, pierre, briques, charbon de bois")
def cook_blocks():
    return check_cook(SMELT[8:])


@proof("Fenêtre ouverte : un changement juste après l'ouverture arrive")
def window_open_race():
    with Arena(size=8) as w:
        a = w.a; a.setblock(8, Y, 11, 61, 2); time.sleep(.2)
        a.put(36, (15, 1, 0, b"")); a.put(37, (263, 1, 0, b"")); a.open((8, Y, 11), "furnace")
        a.click(30); a.click(0); a.click(31); a.click(1); a.settle(); t0 = time.monotonic()
        a.close_window()
        time.sleep(max(0, 8 - (time.monotonic() - t0)))
        a.ticking = False          # the opening is the last packet until the ingot is out
        time.sleep(.2); a.open((8, Y, 11), "furnace")
        check(a.win[2][2][1] == 0, "the ingot is already there")
        time.sleep(max(0, 11 - (time.monotonic() - t0)))
        a.ticking = True
        check(a.wait_until(lambda c: c.win[2][2][:2] == (265, 1), 3), f"the window still shows {a.win[2][:3]}")
    return "an ingot smelted between the opening and the player's next packet shows in the window"


@proof("XP de cuisson")
def cook_xp():
    with Arena(size=8) as w:
        a = w.a; a.setblock(8, Y, 11, 61, 2); time.sleep(.2)
        a.put(36, (14, 3, 0, b"")); a.put(37, (263, 1, 0, b"")); a.put(38, (4, 1, 0, b"")); a.survive()
        a.open((8, Y, 11), "furnace"); a.click(30); a.click(0); a.click(31); a.click(1); a.settle()
        t = time.monotonic(); lit = a.wait_until(lambda c: c.block(8, Y, 11)[0] == 62, 2)
        check(lit, "the furnace does not light up")
        progress = a.wait_until(lambda c: 60 < c.win_props.get(2, 0) < 200, 6)
        check(progress and a.win_props.get(1) == 1600 and 0 < a.win_props.get(0, 0) < 1600, f"no live progress bars: {a.win_props}")
        a.wait_until(lambda c: c.win[2][2][1] >= 1, 12); one = time.monotonic() - t
        near(one, 10.0, 0.8, "seconds for one item")
        a.wait_until(lambda c: c.win[2][2][1] >= 3, 24)
        check(a.xp_total == 0, "XP before taking the ingots")
        a.click(2, 0, 1); a.settle()
        a.wait_until(lambda c: c.xp_total >= 3, 5)
        check(a.xp_total == 3 and a.mobs(type_="orb") is not None, f"3 gold ingots gave {a.xp_total} XP instead of 3")
        orbs = [e for e in a.ents.values() if e.get("type") == "orb"]
        check(orbs, "no XP orb seen")
    return f"one ingot in {one:.1f}s with live bars, 3 gold ingots = {a.xp_total} XP in {len(orbs)} orb(s)"


@proof("Hopper alimentant un four")
def cook_hopper():
    with Arena(size=8) as w:
        a = w.a
        a.setblock(8, Y + 1, 11, 61, 2); a.setblock(8, Y + 2, 11, 154, 0); a.setblock(7, Y + 1, 11, 154, 5); a.setblock(8, Y, 11, 154, 0)
        a.setblock(8, Y + 3, 11, 0); time.sleep(.3)
        a.put(36, (15, 2, 0, b"")); a.put(37, (263, 1, 0, b""))
        a.open((8, Y + 2, 11), "hopper"); a.click(5 + 27); a.click(0); a.settle(); a.close_window()
        a.open((7, Y + 1, 11), "hopper"); a.click(5 + 28); a.click(0); a.settle(); a.close_window()
        a.open((8, Y, 11), "hopper")
        ok = a.wait_until(lambda c: sum(s[1] for s in c.win[2][:5] if s[0] == 265) == 2, 26)
        check(ok, f"the hopper below holds {a.win[2][:5]}")
        a.close_window(); a.open((8, Y + 1, 11), "furnace")
        check([s[0] for s in a.win[2][:3]] == [-1, -1, -1], f"furnace still holds {a.win[2][:3]}")
    return "ore from above, coal from the side, 2 ingots collected below"


# ---------------------------------------------------------------- windows
@proof("Four, distributeur, hopper, alambic : interfaces conteneurs")
def windows():
    kinds = [(61, "furnace", 3), (23, "dispenser", 9), (158, "dropper", 9), (154, "hopper", 5), (117, "brewing_stand", 4)]
    with Arena(size=8) as w:
        a = w.a; b = w.player("Bob"); b.tp(8.5, Y, 9.5); log = []
        for i, (bid, name, n) in enumerate(kinds):
            pos = (6 + i, Y, 11); a.setblock(*pos, bid, 2); time.sleep(.15)
            item = (373, 1, 0) if bid == 117 else (265, 1, 0) if bid == 61 else (4, 20, 0)
            a.put(36, item + (b"",)); win = a.open(pos, name)
            first = 0
            check(len(win[2]) >= n, f"{name}: {len(win[2])} slots")
            a.click(n + 27); a.click(first); a.settle()
            b.open(pos, name)
            check(b.win[2][first][:3] == item, f"{name}: Bob sees {b.win[2][first]}")
            b.click(first, 0, 1); b.settle()  # shift-click back to the inventory
            check(b.win[2][first][0] < 0 and any(s[:3] == item for s in b.win[2][n:]), f"{name}: shift-click left {b.win[2][:n]}")
            ok = a.wait_until(lambda c: c.win[2][first][0] < 0, 1.5)
            check(ok, f"{name}: Anna still sees {a.win[2][first]} after Bob took it")
            a.close_window(); b.close_window()
            for s in range(9, 45): b.put(s, EMPTY)
            log.append(name)
        # A furnace refuses anything in its output slot, a brewing stand refuses dirt as a bottle.
        a.put(36, (3, 5, 0, b"")); a.open((6, Y, 11), "furnace"); a.click(30); a.click(2); a.settle()
        check(a.win[2][2][0] < 0, "dirt placed in the output slot"); a.click(30); a.close_window()
        a.open((10, Y, 11), "brewing_stand"); a.click(31); a.click(0); a.settle(); check(a.win[2][0][0] < 0, "dirt in a bottle slot")
    return ", ".join(log) + ": items in and out, a second viewer sees every change"


# ---------------------------------------------------------------- brewing
def brew(w, pos, bottles, ingredient, wait=True):
    a = w.a
    for i, m in enumerate(bottles): a.put(36 + i, (373, 1, m, b""))
    a.put(39, ingredient + (b"",) if len(ingredient) == 3 else (ingredient[0], 1, ingredient[1], b""))
    a.open(pos, "brewing_stand")
    for i in range(len(bottles)): a.click(4 + 27 + i, wait=0); a.click(i, wait=0)
    a.click(4 + 30, wait=0); a.click(3, wait=0); a.settle(); a.close_window()


def brew_all(steps):
    """steps: [(before, (ingredient, meta), after)]; one stand each, all at once."""
    with Arena(size=16) as w:
        a = w.a; at = [(2 + 2 * (i % 7), Y, 4 + 3 * (i // 7)) for i in range(len(steps))]
        for p in at: a.setblock(*p, 117)
        time.sleep(.3); bad = []
        for p, (before, ing, _) in zip(at, steps):
            a.tp(p[0] + .5, Y, p[2] + 1.5, wait=0.08); brew(w, p, [before], ing)
        last = time.monotonic()
        time.sleep(max(0.0, 20.6 - (time.monotonic() - last)))
        for p, (before, ing, after) in zip(at, steps):
            a.tp(p[0] + .5, Y, p[2] + 1.5, wait=0.08); a.open(p, "brewing_stand")
            got = a.win[2][0]; left = a.win[2][3]
            if after is None: ok = got[:3] == (373, 1, before) and left[0] == ing[0]
            else: ok = got[:3] == (373, 1, after) and left[0] < 0
            if not ok: bad.append(f"{before}+{ing[0]}:{ing[1]} -> {got[:3]}, left {left[:3]} (wanted {after})")
            a.close_window()
    check(not bad, f"{len(bad)}/{len(steps)} wrong: " + "; ".join(bad[:6]))
    return f"{len(steps)} brews"


@proof("Alambic, fioles, verrue du Nether, poudre de blaze")
def brew_stand():
    with Arena(size=8) as w:
        a = w.a; a.setblock(8, Y, 11, 117); a.setblock(10, Y, 11, 9); a.setblock(10, Y - 1, 11, 1); time.sleep(.3)
        a.survive(); a.cmd("/gamemode 1"); a.put(36, (374, 3, 0, b"")); a.survive()
        a.hold(0); a.tp(10.5, Y, 9.5); a.look_at(10.5, Y + .5, 11.5)
        for _ in range(3): a.use(); time.sleep(.25)
        water = a.count(373, 0)
        check(water == 3 and a.count(374) == 0, f"{water} water bottles filled, {a.count(374)} empty left")
        a.cmd("/gamemode 1"); a.tp(8.5, Y, 9.5)
        brew(w, (8, Y, 11), [0, 0, 0], (372, 0))
        t = time.monotonic(); a.open((8, Y, 11), "brewing_stand"); time.sleep(.3)
        check(0 < a.win_props.get(0, 0) <= 400, f"no brewing progress {a.win_props}")
        check(a.block(8, Y, 11)[1] == 7, f"the block shows bottles {a.block(8, Y, 11)[1]:03b}")
        ok = a.wait_until(lambda c: [s[2] for s in c.win[2][:3]] == [16, 16, 16], 24); took = time.monotonic() - t
        check(ok, f"stand holds {a.win[2][:4]}"); near(took, 20.0, 1.2, "seconds to brew")
        check(a.win[2][3][0] < 0, "nether wart not used"); check(a.heard("random.fizz"), "no fizz")
        # Taking a bottle out stops the brewing. Blaze powder makes strength from it.
        a.put(39, (377, 2, 0, b"")); a.click(4 + 30); a.click(3); a.settle(); time.sleep(1.5)
        running = a.win_props.get(0, 0)
        for i in range(3): a.click(i, 0, 1)
        a.settle(); time.sleep(.3)
        check(running > 0 and a.win_props.get(0, 1) == 0, f"brewing goes on without bottles: {running} -> {a.win_props}")
    return f"3 bottles filled from water, awkward potions in {took:.1f}s, cancelled without bottles"


@proof("Potions de base (maladroite, banale, épaisse)")
def brew_base():
    mundane = [(0, (i, 0), 8192) for i in (353, 375, 377, 378, 370, 382, 414)]
    return brew_all([(0, (372, 0), 16), (0, (348, 0), 32), (0, (331, 0), 64)] + mundane +
                    [(16, (3, 0), None), (0, (396, 0), None)]) + ": awkward, thick, mundane; dirt does nothing"


@proof("Modificateurs (redstone durée, glowstone puissance, poudre à canon jetable, souffle de dragon hors 1.8.9)")
def brew_modifiers():
    steps = [(8194, (331, 0), 8258), (8194, (348, 0), 8226), (8226, (331, 0), 8258), (8258, (348, 0), 8226), (8194, (289, 0), 16386),
             (8258, (289, 0), 16450), (8226, (289, 0), 16418), (8193, (331, 0), 8257), (8196, (348, 0), 8228), (8197, (348, 0), 8229),
             (8197, (331, 0), None), (8195, (348, 0), None), (8194, (376, 0), 8202), (8197, (376, 0), 8204), (8198, (376, 0), 8206),
             (8196, (376, 0), 8204), (8201, (376, 0), 8200), (16386, (289, 0), None)]
    out = brew_all(steps)
    with Arena(size=8) as w:  # drink: longer, stronger
        a = w.a; seen = {}
        for m in (8194, 8258, 8226):
            a.cmd("/gamemode 1"); a.put(36, (373, 1, m, b"")); a.hold(0); a.survive(); a.use(); time.sleep(1.9)
            check(1 in a.effects, f"potion {m} gives no speed"); seen[m] = a.effects[1][:2]
            check(a.count(374) >= 1, "no empty bottle back"); a.cmd("/effect Anna clear"); time.sleep(.2)
    check(seen == {8194: (0, 3600), 8258: (0, 9600), 8226: (1, 1800)}, f"speed potions give {seen}")
    return out + "; speed 3:00, 8:00 and II 1:30"


@proof("Balise (beacon) et effets de zone")
def beacon():
    with Arena(size=12) as w:
        a = w.a
        for k in range(1, 5): a.fill((8 - k, Y + 5 - k, 8 - k), (8 + k, Y + 5 - k, 8 + k), 42)
        a.setblock(8, Y + 5, 8, 138); time.sleep(.3)
        a.tp(8.5, Y + 5, 6.5); a.put(36, (264, 3, 0, b""))
        a.open((8, Y + 5, 8), "beacon"); time.sleep(.3)
        check(a.win_props.get(0) == 4, f"pyramid level {a.win_props.get(0)} instead of 4")
        a.click(1 + 27); a.click(0, 1); a.settle()
        from prooflib import enc_str
        a.send(0x17, enc_str("MC|Beacon") + struct.pack(">ii", 1, 10)); time.sleep(.4)
        check(a.win[2][0][0] < 0, f"payment not taken: {a.win[2][0]}")
        ok = a.wait_until(lambda c: 1 in c.effects and 10 in c.effects, 5)
        check(ok, f"effects {a.effects}"); near(a.effects[1][1], 340, 0, "duration in ticks at level 4")
        a.close_window(); a.cmd("/effect Anna clear"); a.tp(8.5 + 55, Y + 5, 8.5); a.cmd("/effect Anna clear"); time.sleep(4.5)
        check(1 not in a.effects, "effect 55 blocks away (range is 50)")
        a.tp(8.5 + 45, Y + 5, 8.5); ok = a.wait_until(lambda c: 1 in c.effects, 5); check(ok, "no effect 45 blocks away")
        # Break the pyramid down to level 1: range 20, no regeneration.
        a.setblock(12, Y + 1, 12, 0); a.setblock(5, Y + 2, 5, 0); a.setblock(6, Y + 3, 6, 0); time.sleep(.3)
        a.tp(8.5 + 45, Y + 5, 8.5); a.cmd("/effect Anna clear"); time.sleep(4.5)
        check(1 not in a.effects, "level 1 still reaches 45 blocks")
        a.tp(8.5, Y + 6, 10.5); a.cmd("/effect Anna clear"); a.wait_until(lambda c: 1 in c.effects, 5)
        check(1 in a.effects and 10 not in a.effects and a.effects[1][1] == 220, f"level 1 gives {a.effects}")
        a.setblock(8, Y + 9, 8, 1); time.sleep(.3); a.cmd("/effect Anna clear"); time.sleep(4.5)
        check(1 not in a.effects, "beacon works under a roof")
    return "level 4: speed + regeneration 17 s, range 50; level 1: 11 s, range 20; roof stops it"


if __name__ == "__main__":
    main()
