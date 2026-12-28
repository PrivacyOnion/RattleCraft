#!/usr/bin/env python3
"""Proofs for sections 6 and 7 of FEATURES.md: placing, turning, mining and
dropping blocks. Every block is placed and broken the way a client does it.

Run: python3 tests/test_proof_blocks.py [-k text] [-j 4]
"""
import struct
import time

from prooflib import (EMPTY, FLOOR, Arena, check, main, near, nbt_enchants, proof)

Y = FLOOR + 1
FACES = {0: (0, -1, 0), 1: (0, 1, 0), 2: (0, 0, -1), 3: (0, 0, 1), 4: (-1, 0, 0), 5: (1, 0, 0)}
YAW = {"south": 0, "west": 90, "north": 180, "east": 270}
SPOT = (8, Y, 11)                       # the cell in front of the player


def hand(a, item, meta=0, count=64, nbt=b""):
    a.put(36, (item, count, meta, nbt)); a.hold(0); time.sleep(0.05)


def empty(a, *cells):
    for c in cells: a.setblock(*c, 0)
    time.sleep(0.15)


def place(a, clicked, face=1, cursor=(8, 8, 8), wait=0.18):
    a.use(*clicked, face, cursor=cursor); time.sleep(wait)
    d = FACES[face]
    return a.block(clicked[0] + d[0], clicked[1] + d[1], clicked[2] + d[2])


def on_floor(a, item, meta=0, yaw=0, cursor=(8, 8, 8), pitch=30, cell=SPOT):
    """Place on the floor under `cell` while looking that way; returns (id, meta)."""
    empty(a, cell, (cell[0], cell[1] + 1, cell[2]))
    a.look(yaw, pitch); hand(a, item, meta)
    return place(a, (cell[0], cell[1] - 1, cell[2]), 1, cursor)


@proof("Dalles et escaliers (toutes variantes, orientation)")
def slabs_stairs():
    with Arena(size=8) as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        stairs = (53, 67, 108, 109, 114, 128, 134, 135, 136, 156, 163, 164, 180)
        want = {0: 2, 90: 1, 180: 3, 270: 0}
        for n, sid in enumerate(stairs):
            yaw = (0, 90, 180, 270)[n % 4]
            got = on_floor(a, sid, yaw=yaw)
            check(got == (sid, want[yaw]), f"stairs {sid} looking {yaw}: {got}")
        for yaw, m in want.items():
            check(on_floor(a, 53, yaw=yaw) == (53, m), f"stairs yaw {yaw}")
        # Upside down: clicked from below, or high on a side.
        a.setblock(8, Y + 2, 11, 1); time.sleep(.15); a.look(0, -20); hand(a, 53)
        a.use(8, Y + 2, 11, 0); time.sleep(.2)
        check(a.block(8, Y + 1, 11) == (53, 6), f"stairs under a ceiling {a.block(8, Y + 1, 11)}")
        empty(a, (8, Y + 2, 11), (8, Y + 1, 11), SPOT); a.setblock(8, Y, 12, 1); time.sleep(.15)
        a.look(0, 20); hand(a, 67); place(a, (8, Y, 12), 2, cursor=(8, 14, 0))
        check(a.block(8, Y, 11) == (67, 6), f"stairs high on a side {a.block(8, Y, 11)}")
        slabs = [(44, m) for m in (0, 1, 3, 4, 5, 6, 7)] + [(126, m) for m in range(6)] + [(182, 0)]
        for sid, m in slabs:
            empty(a, (8, Y, 12))
            got = on_floor(a, sid, m)
            check(got == (sid, m), f"slab {sid}:{m} on the floor: {got}")
            a.use(8, Y, 11, 1); time.sleep(.2)          # a second one on top
            double = {44: 43, 126: 125, 182: 181}[sid]
            check(a.block(*SPOT) == (double, m), f"slab {sid}:{m} doubled gives {a.block(*SPOT)}")
            empty(a, SPOT); a.setblock(8, Y, 12, 1); time.sleep(.15)
            a.look(0, 20); hand(a, sid, m); place(a, (8, Y, 12), 2, cursor=(8, 12, 0))
            check(a.block(*SPOT) == (sid, m | 8), f"upper slab {sid}:{m}: {a.block(*SPOT)}")
    return f"{len(stairs)} stairs in 4 directions and upside down, {len(slabs)} slabs low, high and doubled"


@proof("Métadonnées/orientations vanilla des blocs (rotation, états)")
def orientations():
    seen = []
    with Arena(size=8) as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        for sid, table in ((61, (2, 5, 3, 4)), (54, (2, 5, 3, 4)), (130, (2, 5, 3, 4)), (23, (2, 5, 3, 4)),
                           (33, (2, 5, 3, 4)), (158, (2, 5, 3, 4)), (86, (2, 3, 0, 1)), (91, (2, 3, 0, 1)),
                           (107, (0, 1, 2, 3)), (93, (2, 3, 0, 1)), (149, (2, 3, 0, 1)), (145, (1, 2, 3, 0))):
            item = {93: 356, 149: 404}.get(sid, sid)
            for yaw, m in zip((0, 90, 180, 270), table):
                got = on_floor(a, item, yaw=yaw)
                check(got == (sid, m), f"block {sid} looking {yaw}: {got} instead of meta {m}")
            seen.append(sid)
        # Looking up or down at a piston or a dispenser turns it that way.
        empty(a, (8, Y + 3, 9), (8, Y + 2, 9)); a.setblock(8, Y + 4, 9, 1); time.sleep(.15)
        a.look(0, -80); hand(a, 33); a.use(8, Y + 4, 9, 0); time.sleep(.2)
        check(a.block(8, Y + 3, 9) == (33, 0), f"piston seen from below {a.block(8, Y + 3, 9)}")
        empty(a, (8, Y + 3, 9), (8, Y + 4, 9)); a.setblock(8, Y - 3, 9, 1); a.setblock(8, Y - 1, 9, 0); time.sleep(.15)
        a.tp(8.5, Y + 2, 9.5); a.look(0, 89); hand(a, 23); a.use(8, Y - 3, 9, 1); time.sleep(.2)
        check(a.block(8, Y - 2, 9) == (23, 1), f"dispenser seen from above {a.block(8, Y - 2, 9)}")
        a.setblock(8, Y - 1, 9, 1); a.tp(8.5, Y, 8.5)
        # Logs, hay and quartz pillars follow the face they are put against.
        for sid, m, axes in ((17, 2, (2, 6, 10)), (162, 1, (1, 5, 9)), (170, 0, (0, 4, 8)), (155, 2, (2, 3, 4))):
            for face, want in zip((1, 4, 2), axes):
                empty(a, SPOT); hand(a, sid, m)
                d = FACES[face]; back = (8 - d[0], Y - d[1], 11 - d[2])
                a.setblock(*back, 1); time.sleep(.12)
                got = place(a, back, face)
                check(got == (sid, want), f"{sid}:{m} on face {face}: {got}")
                if face != 1: empty(a, back)
        # Torches, ladders, levers and buttons hang on the clicked side.
        for sid, table in ((50, {4: 2, 2: 4, 5: 1, 3: 3, 1: 5}), (76, {4: 2, 2: 4, 1: 5}), (65, {4: 4, 2: 2, 5: 5, 3: 3}),
                           (69, {4: 2, 2: 4, 1: 5}), (77, {4: 2, 2: 4, 1: 5}), (143, {4: 2, 2: 4, 1: 5})):
            for face, want in table.items():
                empty(a, SPOT); d = FACES[face]; back = (8 - d[0], Y - d[1], 11 - d[2])
                a.setblock(*back, 1); time.sleep(.12); a.look(0, 30); hand(a, sid)
                got = place(a, back, face)
                check(got == (sid, want), f"{sid} against face {face}: {got} instead of meta {want}")
                if face != 1: empty(a, back)
            seen.append(sid)
        # A torch with nothing to hang on is refused, and falls when its wall goes.
        empty(a, SPOT); a.setblock(7, Y, 11, 1); time.sleep(.12); hand(a, 50, count=2)
        place(a, (7, Y, 11), 5); check(a.block(*SPOT) == (50, 1), f"wall torch {a.block(*SPOT)}")
        a.setblock(7, Y, 11, 0); time.sleep(.3)
        check(a.block(*SPOT)[0] == 0 and a.items(50), "the torch stays without its wall")
        # Doors: the lower half turns with the player, the upper one carries the hinge.
        for item, sid in ((324, 64), (427, 193), (428, 194), (429, 195), (430, 196), (431, 197), (330, 71)):
            for yaw, m in ((0, 1), (90, 2), (180, 3), (270, 0)):
                got = on_floor(a, item, yaw=yaw)
                check(got == (sid, m) and a.block(8, Y + 1, 11)[0] == sid and a.block(8, Y + 1, 11)[1] & 8,
                      f"door {item} looking {yaw}: {got} {a.block(8, Y + 1, 11)}")
        # Bed: foot where clicked, head one step further.
        for yaw, m, head in ((0, 0, (8, Y, 12)), (90, 1, (7, Y, 11)), (180, 2, (8, Y, 10)), (270, 3, (9, Y, 11))):
            empty(a, SPOT, head)
            got = on_floor(a, 355, yaw=yaw)
            check(got == (26, m) and a.block(*head) == (26, m | 8), f"bed looking {yaw}: {got} {a.block(*head)}")
            empty(a, head)
        # Standing sign: 16 directions, and the client gets the writing screen.
        opened = []
        orig = a._more
        a._more = lambda pid, b, now: (opened.append(b) if pid == 0x36 else None, orig(pid, b, now))[1]
        for yaw in (0, 45, 90, 180, 270, 337):
            got = on_floor(a, 323, yaw=yaw)
            check(got == (63, int((yaw + 180) * 16 / 360 + .5) & 15), f"sign looking {yaw}: {got}")
        check(len(opened) == 6, f"writing screen opened {len(opened)} times")
        empty(a, SPOT); a.setblock(8, Y, 12, 1); time.sleep(.15); hand(a, 323)
        check(place(a, (8, Y, 12), 2) == (68, 2), f"wall sign {a.block(*SPOT)}")
        # Sneaking puts a block against a chest instead of opening it.
        empty(a, SPOT); a.setblock(8, Y, 12, 54); time.sleep(.15); hand(a, 1)
        a.action(0); time.sleep(.15); got = place(a, (8, Y, 12), 2); a.action(1)
        check(got == (1, 0) and a.win is None, f"sneaking against a chest: {got}, window {a.win and a.win[1]}")
        # A repeater sends its signal away from the player who placed it.
        empty(a, (8, Y, 12), SPOT)
        for yaw, out, back in ((0, (0, 1), (0, -1)), (90, (-1, 0), (1, 0))):
            rx, rz = 8, 12
            empty(a, (rx, Y, rz), (rx + out[0], Y, rz + out[1]), (rx + back[0], Y, rz + back[1]))
            on_floor(a, 356, yaw=yaw, cell=(rx, Y, rz))
            a.setblock(rx + out[0], Y, rz + out[1], 123); a.setblock(rx + back[0], Y, rz + back[1], 152); time.sleep(.8)
            check(a.block(rx + out[0], Y, rz + out[1])[0] == 124, f"repeater looking {yaw}: the lamp ahead stays off")
            empty(a, (rx, Y, rz), (rx + out[0], Y, rz + out[1]), (rx + back[0], Y, rz + back[1])); time.sleep(.3)
    return f"{len(seen)} oriented blocks, doors, beds, signs, logs, wall fixtures, repeater direction, sneak placing"


def timed(a, pos, seconds):
    """Mine for that long; True if the block is gone."""
    a.mine(pos, seconds); time.sleep(.15)
    return a.block(*pos)[0] == 0


@proof("Dureté, résistance aux explosions, outil requis par bloc")
def hardness():
    cases = [  # block, tool, vanilla seconds, item dropped (None = nothing)
        (1, -1, 7.5, None), (1, 270, 1.15, 4), (1, 274, 0.6, 4), (1, 257, 0.4, 4), (3, -1, 0.75, 3), (3, 269, 0.4, 3),
        (17, -1, 3.0, 17), (17, 271, 1.5, 17), (15, 270, 7.5, None), (15, 274, 1.15, 15), (56, 274, 3.75, None),
        (56, 257, 0.75, 264), (49, 278, 9.4, 49), (35, 359, 0.25, 35), (30, 268, 0.4, 287), (5, -1, 3.0, 5),
        (20, -1, 0.45, None), (80, 269, 0.15, 332)]
    with Arena(size=8) as w:
        a = w.a; a.tp(8.5, Y, 9.5); a.look(0, 30)
        for sid, tool, secs, drop in cases:
            a.cmd("/gamemode 1"); a.cmd("/kill @e[type=Item]"); a.setblock(*SPOT, sid)
            hand(a, tool, count=1) if tool > 0 else a.put(36, EMPTY); a.hold(0); a.survive()
            a.wait_block(SPOT, sid, 2)
            if secs >= 0.4:
                check(not timed(a, SPOT, secs * 0.4), f"block {sid} with {tool} breaks in {secs * 0.4:.2f}s instead of {secs}s")
            before = {e["eid"] for e in a.items()}
            check(timed(a, SPOT, secs + 0.05), f"block {sid} with {tool} still there after {secs}s")
            time.sleep(.2)
            fresh = lambda: [e["meta"].get(10, EMPTY)[0] for e in a.items() if e["eid"] not in before]
            if drop is not None:            # sous charge, le drop peut tarder
                a.wait_until(lambda c: drop in fresh() or a.count(drop) > 0, 2.0)
            new = fresh()
            if drop is None: check(not new, f"block {sid} with {tool} drops {new}")
            else: check(drop in new or a.count(drop) > 0, f"block {sid} with {tool} drops {new}, expected {drop}")
        # Bedrock never breaks; tools wear; efficiency is faster.
        a.cmd("/gamemode 1"); a.setblock(*SPOT, 7); hand(a, 278, count=1); a.survive()
        check(not timed(a, SPOT, 3.0), "bedrock broken")
        a.cmd("/gamemode 1"); a.setblock(*SPOT, 1); hand(a, 274, count=1, nbt=nbt_enchants([(32, 5)])); a.survive()
        check(timed(a, SPOT, 0.2), "efficiency V stone pickaxe is not faster")
        check(a.inv[36][2] == 1, f"pickaxe wear {a.inv[36][2]}")
        # Explosion: dirt goes, stone close by goes, obsidian stays.
        a.cmd("/gamemode 1"); a.tp(8.5, Y, 1.5)
        for cell, sid in (((9, Y, 11), 3), ((7, Y, 11), 49)): a.setblock(*cell, sid)
        a.setblock(8, Y, 11, 46); time.sleep(.2); hand(a, 259, count=1); a.tp(8.5, Y, 8.5)
        a.use(8, Y, 11, 2); time.sleep(.5); a.tp(8.5, Y, 1.5); time.sleep(4.3)
        check(a.block(9, Y, 11)[0] == 0 and a.block(7, Y, 11)[0] == 49, f"after TNT: dirt {a.block(9, Y, 11)} obsidian {a.block(7, Y, 11)}")
    return f"{len(cases)} block/tool pairs at vanilla times and drops; bedrock, efficiency, wear and blast resistance"


@proof("Outils (pioches, haches, pelles, houes : bois → diamant)")
def tools():
    tiers = {"wood": (270, 271, 269, 290), "stone": (274, 275, 273, 291), "iron": (257, 258, 256, 292),
             "diamond": (278, 279, 277, 293), "gold": (285, 286, 284, 294)}
    speed = {"wood": 2, "stone": 4, "iron": 6, "diamond": 8, "gold": 12}
    with Arena(size=8) as w:
        a = w.a; a.tp(8.5, Y, 9.5); a.look(0, 30); done = 0
        for name, (pick, axe, shovel, hoe) in tiers.items():
            for tool, sid, hard in ((pick, 4, 2.0), (axe, 5, 2.0), (shovel, 3, 0.5)):
                a.cmd("/gamemode 1"); a.setblock(*SPOT, sid); hand(a, tool, count=1); a.survive(); a.wait_block(SPOT, sid, 2)
                secs = max(0.05, -(-hard * 1.5 * 20 // speed[name]) / 20)
                if secs >= 0.3: check(not timed(a, SPOT, secs * 0.4), f"{name} tool {tool} too fast on {sid}")
                check(timed(a, SPOT, secs + 0.06), f"{name} tool {tool}: block {sid} still there after {secs:.2f}s")
                check(a.inv[36][0] == tool and a.inv[36][2] == 1, f"{name} tool {tool} wear {a.inv[36]}")
                done += 1
            a.cmd("/gamemode 1"); a.setblock(8, Y - 1, 11, 2); empty(a, SPOT); hand(a, hoe, count=1); a.survive()
            a.use(8, Y - 1, 11, 1); time.sleep(.25)
            check(a.block(8, Y - 1, 11)[0] == 60, f"{name} hoe leaves {a.block(8, Y - 1, 11)}")
            check(a.inv[36][2] == 1, f"{name} hoe wear {a.inv[36]}")
            a.cmd("/gamemode 1"); a.setblock(8, Y - 1, 11, 1); done += 1
    return f"{done} tools: tier speeds, one point of wear each, hoes make farmland"


@proof("Têtes de mobs/joueurs")
def skulls():
    with Arena(size=8) as w:
        a = w.a; a.tp(8.5, Y, 9.5)
        for kind in range(5):
            a.cmd("/gamemode 1"); empty(a, SPOT); a.look(0, 30); hand(a, 397, kind, count=1)
            a.tiles.pop(SPOT, None)
            check(place(a, (8, Y - 1, 11), 1) == (144, 1), f"skull {kind}: {a.block(*SPOT)}")
            action, data = a.tiles.get(SPOT, (0, b""))
            check(action == 4 and b"SkullType" + bytes([kind]) in data and b"Rot" + bytes([8]) in data, f"skull {kind} tile {action} {data}")
            a.survive(); a.cmd("/kill @e[type=Item]")
            check(timed(a, SPOT, 1.6), "skull not broken"); time.sleep(.3)
            got = [e["meta"].get(10, EMPTY) for e in a.items(397)]
            check(got and got[0][2] == kind or a.count(397, kind) > 0, f"skull {kind} drops {got}")
        a.cmd("/gamemode 1"); a.setblock(8, Y, 12, 1); hand(a, 397, 2, count=1); time.sleep(.15)
        check(place(a, (8, Y, 12), 2) == (144, 2), f"wall skull {a.block(*SPOT)}")
        w.restart(); b = w.player("Anna")
        b.wait_until(lambda c: SPOT in c.tiles, 6)
        check(SPOT in b.tiles and b"SkullType\x02" in b.tiles[SPOT][1], f"after restart {b.tiles.get(SPOT)}")
    return "5 skull types on floor and wall, drop keeps the type, kept after a restart"


def banner_nbt():
    """Banner with two patterns, as the client's own item."""
    def s(k): return struct.pack(">H", len(k)) + k
    patterns = b""
    for code, colour in ((b"bs", 1), (b"cr", 4)):
        patterns += b"\x08" + s(b"Pattern") + s(code) + b"\x03" + s(b"Color") + struct.pack(">i", colour) + b"\x00"
    body = b"\x09" + s(b"Patterns") + b"\x0a" + struct.pack(">i", 2) + patterns
    return b"\x0a\x00\x00" + b"\x0a" + s(b"BlockEntityTag") + body + b"\x00" + b"\x00"


@proof("Bannières et motifs (1.8)")
def banners():
    with Arena(size=8) as w:
        a = w.a; a.tp(8.5, Y, 9.5); a.look(0, 30)
        nbt = banner_nbt()
        empty(a, SPOT); hand(a, 425, 4, count=1, nbt=nbt)
        check(place(a, (8, Y - 1, 11), 1) == (176, 8), f"standing banner {a.block(*SPOT)}")
        action, data = a.tiles.get(SPOT, (0, b""))
        check(action == 6 and b"Base" + struct.pack(">i", 4) in data and b"Patterns" in data and b"bs" in data and b"cr" in data,
              f"banner tile {action} {data}")
        a.survive(); a.cmd("/kill @e[type=Item]"); check(timed(a, SPOT, 1.7), "banner not broken"); time.sleep(1.0)
        got = [s for s in a.inv if s[0] == 425] or [e["meta"].get(10, EMPTY) for e in a.items(425)]
        check(got and got[0][2] == 4 and b"Patterns" in got[0][3] and b"cr" in got[0][3], f"broken banner gives {got}")
        a.cmd("/gamemode 1"); a.cmd("/kill @e[type=Item]"); a.setblock(8, Y, 12, 1); hand(a, 425, 1, count=1, nbt=nbt); time.sleep(.15)
        check(place(a, (8, Y, 12), 2) == (177, 2), f"wall banner {a.block(*SPOT)}")
        a.setblock(8, Y, 12, 0); time.sleep(.4)
        got = [e["meta"].get(10, EMPTY) for e in a.items(425)]
        check(a.block(*SPOT)[0] == 0 and got and b"Patterns" in got[0][3], f"wall banner without its wall: {a.block(*SPOT)} {got}")
    return "base colour and patterns shown, kept when broken or when the wall goes"


@proof("Sons de blocs (casser/poser/marcher)")
def block_sounds():
    cases = [(1, "dig.stone", 50), (5, "dig.wood", 50), (3, "dig.gravel", 50), (2, "dig.grass", 50), (35, "dig.cloth", 50),
             (12, "dig.sand", 50), (80, "dig.snow", 50), (20, "dig.stone", 50), (42, "dig.stone", 75), (145, "random.anvil_land", 50)]
    with Arena(size=8) as w:
        a = w.a; b = w.player("Bob"); a.tp(8.5, Y, 9.5); b.tp(10.5, Y, 9.5); a.look(0, 30)
        for sid, sound, pitch in cases:
            empty(a, SPOT); hand(a, sid)
            t = time.monotonic(); n = len(a.level_effects); m = len(b.level_effects)
            place(a, (8, Y - 1, 11), 1)
            got = [s for s in b.sound_log if s[0] >= t]
            check(any(s[1] == sound and s[6] == pitch and abs(s[2] - 8.5) < .2 for s in got), f"placing {sid}: {[(s[1], s[6]) for s in got]}")
            a.mine(SPOT, 0.1); time.sleep(.25)           # creative: at once
            seen = [e for e in b.level_effects[m:] if e[0] == 2001]
            check(seen and seen[0][1:4] == SPOT and seen[0][4] & 0xFFF == sid, f"breaking {sid}: {seen}")
            check(not [e for e in a.level_effects[n:] if e[0] == 2001], "the breaker hears their own break twice")
        a.cmd("/gamemode 0"); a.tp(8.5, Y, 4.5)
        for sid, sound in ((1, "step.stone"), (5, "step.wood"), (35, "step.cloth")):
            a.cmd("/gamemode 1"); a.fill((8, FLOOR, 2), (14, FLOOR, 6), sid); a.cmd("/gamemode 0"); a.tp(8.5, Y, 4.5)
            t = time.monotonic(); a.walk(13.5, 4.5); time.sleep(.2)
            steps = [s for s in b.sound_log if s[0] >= t and s[1].startswith("step.")]
            check(len(steps) in (2, 3, 4) and {s[1] for s in steps} == {sound}, f"walking 5 blocks of {sid}: {[s[1] for s in steps]}")
            check(not [s for s in a.sound_log if s[0] >= t and s[1].startswith("step.")], "the walker is sent their own steps")
        a.action(0); t = time.monotonic(); a.walk(8.5, 4.5); time.sleep(.2)
        check(not [s for s in b.sound_log if s[0] >= t and s[1].startswith("step.")], "sneaking is not silent")
    return f"{len(cases)} materials: place sound and pitch for everyone, break effect 2001 and footsteps for the others"


@proof("Armes (épées, arc + flèches)")
def weapons():
    hearts = {268: 5, 283: 5, 272: 6, 267: 7, 276: 8}
    with Arena(size=8, spawn_monsters="false") as w:
        a = w.a; b = w.player("Bob", mode=0); b.tp(8.5, Y, 11.5); a.tp(8.5, Y, 9.5); a.survive()
        for sword, dmg in hearts.items():
            a.cmd("/heal Bob"); a.cmd("/gamemode 1"); hand(a, sword, count=1); a.survive(); time.sleep(.6)
            a.look(0, 0); b.wait_until(lambda c: c.health >= 20, 3)
            a.attack(b.eid); b.wait_until(lambda c: c.health < 20, 2)
            near(20 - b.health, dmg, 0.05, f"sword {sword} damage")
            check(a.inv[36][2] == 1, f"sword wear {a.inv[36]}")
        a.cmd("/gamemode 1"); hand(a, 261, count=1); a.put(37, (262, 5, 0, b"")); a.survive(); a.cmd("/heal Bob"); time.sleep(.6)
        a.look_at(8.5, Y + 1.2, 11.5); a.use(); time.sleep(1.1); a.release(); time.sleep(.8)
        check(b.health < 15 and a.count(262) == 4, f"full bow shot leaves Bob at {b.health}, {a.count(262)} arrows")
    return "5 swords deal 5 to 8 half hearts and wear; a drawn bow spends one arrow and hits"


@proof("Briquet, boussole, horloge, carte, laisse, selle, étiquette")
def utility_items():
    with Arena(size=24, spawn_monsters="false") as w:
        a = w.a; a.tp(8.5, Y, 8.5); a.look(0, 30)
        empty(a, SPOT); hand(a, 259, count=1); a.survive(); a.use(8, Y - 1, 11, 1); time.sleep(.3)
        check(a.block(*SPOT)[0] == 51 and a.inv[36][2] == 1, f"flint and steel: {a.block(*SPOT)} wear {a.inv[36]}")
        a.cmd("/gamemode 1"); empty(a, SPOT)
        a.chat("/summon Pig"); a.wait_until(lambda c: c.mobs(90), 3); pig = a.mobs(90)[0]
        hand(a, 329, count=1); a.survive(); a.interact(pig["eid"]); time.sleep(.3)
        meta = a.ents[pig["eid"]].get("meta", {})
        check(meta.get(16, 0) & 1 == 1 and a.inv[36][0] < 0, f"saddle: meta {meta} inv {a.inv[36]}")
        a.cmd("/gamemode 1"); a.chat("/summon Cow"); a.wait_until(lambda c: c.mobs(92), 3); cow = a.mobs(92)[0]
        hand(a, 420, count=1); a.survive(); a.interact(cow["eid"]); time.sleep(.3)
        check(a.attached.get((cow["eid"], 1)) == a.eid and a.inv[36][0] < 0, f"lead: {a.attached} {a.inv[36]}")
        a.cmd("/gamemode 1"); c = a.ents[cow["eid"]]; x0 = c["x"]; a.tp(x0 + 8, Y, c["z"]); time.sleep(4.0)
        # measured from where the cow was: it starts walking while the teleport is still being confirmed
        d1 = a.dist(a.ents[cow["eid"]]); walked = a.ents[cow["eid"]]["x"] - x0
        check(walked > 3 and d1 < 4.5, f"the leashed cow does not follow: walked {walked:.1f}, {d1:.1f} blocks away")
        a.interact(cow["eid"]); time.sleep(.3)
        check(a.attached.get((cow["eid"], 1)) == -1 and (a.items(420) or a.count(420)), f"lead not undone {a.attached}")
        a.chat("/summon Cow"); a.wait_until(lambda c: len(c.mobs(92)) > 1, 3); other = [m for m in a.mobs(92) if m["eid"] != cow["eid"]][0]
        a.cmd("/gamemode 1"); hand(a, 420, count=1); a.interact(other["eid"]); time.sleep(.3)
        a.tp(other["x"] + 15, Y, other["z"]); time.sleep(.6)
        check(a.attached.get((other["eid"], 1)) == -1, "the lead does not break 15 blocks away")
        def named(text):
            t = text.encode()
            disp = b"\x08\x00\x04Name" + struct.pack(">H", len(t)) + t + b"\x00"
            return b"\x0a\x00\x00" + b"\x0a\x00\x07display" + disp + b"\x00"
        p = a.ents[pig["eid"]]; a.tp(p["x"] + 1.5, Y, p["z"]); time.sleep(.3)
        hand(a, 421, count=1, nbt=named("Bouboule")); a.survive(); a.interact(pig["eid"]); time.sleep(.3)
        meta = a.ents[pig["eid"]].get("meta", {})
        check(meta.get(2) == "Bouboule" and a.inv[36][0] < 0, f"name tag: {meta}")
        spawns, clock, maps = [], [], []
        def on(pid, b, now, orig=a._more):
            if pid == 0x05: spawns.append(struct.unpack_from(">Q", b, 0)[0])
            elif pid == 0x03: clock.append(struct.unpack_from(">qq", b, 0)[1])
            elif pid == 0x34: maps.append(b)
            orig(pid, b, now)
        a._more = on
        a.cmd("/gamemode 1"); a.cmd("/setworldspawn 100 70 -40", .5)     # where a compass points
        word = spawns[-1] if spawns else 0
        check((word >> 38, (word >> 26) & 0xFFF, word & 0x3FFFFFF) == (100, 70, (1 << 26) - 40), f"compass target {word:x}")
        a.cmd("/time set 13000", .5)                                   # what a clock shows
        check(clock and 13000 <= abs(clock[-1]) % 24000 < 13100, f"clock time {clock[-1:]}")
        hand(a, 395, count=1); a.use(); time.sleep(.6)
        check(a.inv[36][0] == 358 and maps and len(maps[0]) > 16384, f"map: {a.inv[36]} {[len(m) for m in maps]}")
    return "fire lit, pig saddled, cow led and freed, name tag, compass target, clock time, a filled map drawn"


if __name__ == "__main__":
    main()
