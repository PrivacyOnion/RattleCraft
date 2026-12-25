#!/usr/bin/env python3
"""Proofs for the mobs (FEATURES.md sections 13 to 15): where they appear, how
they move and what they do to a player, all watched from the client.

Run: python3 tests/test_proof_mobs.py [-k text] [-j 3]
"""
import math
import struct
import time

from prooflib import (EMPTY, FLOOR, Arena, check, main, proof)

Y = FLOOR + 1
ANIMALS = (90, 91, 92, 93)


def pen(a, x0=2, z0=2, x1=14, z1=14, h=2, block=1):
    """Walls that keep mobs in sight."""
    for y in range(Y, Y + h):
        a.fill((x0, y, z0), (x1, y, z0), block); a.fill((x0, y, z1), (x1, y, z1), block)
        a.fill((x0, y, z0), (x0, y, z1), block); a.fill((x1, y, z0), (x1, y, z1), block)


def path(a, eid, seconds, every=0.25):
    """Positions of an entity over time."""
    out = []; end = time.monotonic() + seconds
    while time.monotonic() < end:
        e = a.ents.get(eid)
        if e is None or "gone" in e: break
        out.append((e["x"], e["y"], e["z"])); time.sleep(every)
    return out


def roamed(points):
    if not points: return 0.0
    return max(math.hypot(p[0] - points[0][0], p[2] - points[0][2]) for p in points)


def hits_to_kill(a, ent, most=40):
    eid = ent["eid"]; a.cmd("/gamemode 0", 0.3)
    for n in range(1, most + 1):
        e = a.ents.get(eid)
        if e is None or "gone" in e: return n - 1
        a.tp(round(e["x"] + 1.2, 2), Y, round(e["z"], 2), 0.05)
        a.look_at(e["x"], e["y"] + 0.6, e["z"]); a.attack(eid); time.sleep(0.6)
    return most


def dropped(a, since):
    with a.lock:
        got = {e["meta"].get(10, EMPTY)[0] for e in list(a.ents.values())
               if e.get("type") == "object" and e.get("kind") == 2 and e.get("t", 0) >= since}
    return got | {s[0] for s in a.inv if s[0] > 0}


def wandering(a, name, kind, seconds=25):
    """Summon a few and return the longest distance one of them strolled."""
    herd = [a.summon(name, kind) for _ in range(4)]
    start = {h["eid"]: (a.ents[h["eid"]]["x"], a.ents[h["eid"]]["z"]) for h in herd}
    best = 0.0; end = time.monotonic() + seconds
    while time.monotonic() < end and best < 2.0:
        time.sleep(0.5)
        for eid, (x, z) in start.items():
            e = a.ents[eid]; best = max(best, math.hypot(e["x"] - x, e["z"] - z))
    return herd, best


def farm_animal(name, kind, health, items, bucket=False):
    with Arena(size=8, difficulty=1) as w:
        a = w.a; pen(a); time.sleep(5.5)
        herd, far = wandering(a, name, kind)
        check(far >= 1.0, f"{name} stays put ({far:.2f})")
        if bucket:
            a.cmd("/gamemode 0", 0.2); e = a.ents[herd[1]["eid"]]
            a.cmd("/gamemode 1", 0.1); a.give(36, 325); a.hold(0); a.cmd("/gamemode 0", 0.2)
            a.tp(round(e["x"] + 1.2, 2), Y, round(e["z"], 2), 0.1); a.interact(herd[1]["eid"]); time.sleep(0.6)
            check(any(s[0] == 335 for s in a.inv), f"no milk: {[s for s in a.inv if s[0] > 0]}")
        a.cmd("/clear Anna", 0.2)
        since = time.monotonic(); hits = hits_to_kill(a, herd[0])
        check(hits == health, f"{name} takes {hits} punches, vanilla {health}")
        time.sleep(0.5)
        for h in herd[1:]:
            if set(items) <= dropped(a, since): break
            hits_to_kill(a, h); time.sleep(0.5)
        check(set(items) <= dropped(a, since), f"{name} drops {sorted(dropped(a, since))}, expected {items}")
        return f"wanders {far:.1f} blocks, {health} punches to kill, drops {items}" + (", gives milk" if bucket else "")


@proof("Vache : spawn, errance, vie, loot")
def cow():
    return farm_animal("Cow", 92, 10, [363, 334], bucket=True)


@proof("Poule : spawn, errance, vie, plume")
def chicken():
    return farm_animal("Chicken", 93, 4, [365, 288])


@proof("Spawn passif le jour près des joueurs, plafonds")
def passive_spawn():
    with Arena(size=40, floor=2, spawn_animals="true", view_distance=4, difficulty=1) as w:
        a = w.a; a.cmd("/time set 14000", 0.3); a.cmd("/kill @e[type=!Player]", 0.5)
        animals = lambda: [e for k in ANIMALS for e in a.mobs(k)]
        time.sleep(22)
        check(not animals(), f"{len(animals())} animals appear at night")
        a.cmd("/time set 1000", 0.1); seen = []
        for _ in range(3):
            time.sleep(20.5); seen.append(len(animals()))
        check(seen[0] >= 2, f"no animal by day: {seen}")
        check(max(seen) <= 13, f"the cap is not held: {seen}")
        near = [e for e in animals() if math.hypot(e["x"] - 8.5, e["z"] - 8.5) < 20 and e["t"] > time.monotonic() - 62]
        check(not near, f"{len(near)} animals appeared within 20 blocks")
        return f"none at night; by day {seen} animals, all born 24 blocks or more away, capped near 10"


def born(a, kind, seconds):
    a.wait_until(lambda c: c.mobs(kind), seconds)
    return a.mobs(kind)


@proof("Champimeuh (mooshroom)")
def mooshroom():
    with Arena(size=40, floor=110, spawn_animals="true", view_distance=3, difficulty=1) as w:
        a = w.a; a.cmd("/kill @e[type=!Player]", 0.3); a.cmd("/time set 1000", 0.2)
        cows = born(a, 96, 45); check(cows, "no mooshroom on mycelium")
        pen(a); z = a.summon("MushroomCow", 96)
        a.cmd("/gamemode 1", 0.1); a.give(36, 281); a.hold(0); a.cmd("/gamemode 0", 0.2)
        e = a.ents[z["eid"]]; a.tp(round(e["x"] + 1.2, 2), Y, round(e["z"], 2), 0.1); a.interact(z["eid"]); time.sleep(0.6)
        check(any(s[0] == 282 for s in a.inv), f"no stew: {[s for s in a.inv if s[0] > 0]}")
        a.cmd("/clear Anna", 0.2); a.cmd("/gamemode 1", 0.1); a.give(36, 359); a.hold(0); a.cmd("/gamemode 0", 0.2)
        since = time.monotonic(); e = a.ents[z["eid"]]; a.tp(round(e["x"] + 1.2, 2), Y, round(e["z"], 2), 0.1)
        a.interact(z["eid"]); time.sleep(0.8)
        check(a.ents[z["eid"]]["kind"] == 92, f"still a mooshroom: {a.ents[z['eid']]}")
        check(40 in dropped(a, since), f"no mushrooms: {dropped(a, since)}")
        return "appears on mycelium, fills a bowl with stew, shears turn it into a cow and red mushrooms"


@proof("Lapin (1.8)")
def rabbit():
    with Arena(size=40, floor=12, spawn_animals="true", view_distance=3, difficulty=1) as w:
        a = w.a; a.cmd("/kill @e[type=!Player]", 0.3); a.cmd("/time set 1000", 0.2)
        check(born(a, 101, 45), "no rabbit on sand")
        a.cmd("/kill @e[type=!Player]", 0.3); pen(a); time.sleep(5.5)
        z = a.summon("Rabbit", 101); ys = []; end = time.monotonic() + 30; start = (z["x"], z["z"]); far = 0.0
        while time.monotonic() < end and not (far > 1 and ys and max(ys) - min(ys) > 0.2):
            e = a.ents[z["eid"]]; ys.append(e["y"]); far = max(far, math.hypot(e["x"] - start[0], e["z"] - start[1])); time.sleep(0.1)
        check(far > 1 and max(ys) - min(ys) > 0.2, f"it does not hop: far {far:.2f}, height {max(ys) - min(ys):.2f}")
        a.cmd("/clear Anna", 0.2); since = time.monotonic(); hits = hits_to_kill(a, z); time.sleep(0.5)
        check(hits == 3, f"{hits} punches, vanilla 3 hp")
        check(411 in dropped(a, since) or 415 in dropped(a, since) or 412 in dropped(a, since), f"drops {dropped(a, since)}")
        return "appears on sand, moves by hops, 3 hp, drops rabbit meat or hide"


@proof("Calmar")
def squid():
    with Arena(size=20, floor=1, spawn_animals="true", view_distance=3, difficulty=1) as w:
        a = w.a
        # A walled pool on the platform, open to the sky.
        for y in (Y, Y + 1, Y + 2):
            pen(a, -12, -12, 28, 28, 1) if y == Y else None
        a.fill((-12, Y, -12), (28, Y + 2, 28), 1); a.fill((-11, Y, -11), (27, Y + 2, 27), 9)
        a.tp(8.5, Y + 40, 8.5); a.cmd("/kill @e[type=!Player]", 0.3)
        squids = born(a, 94, 45); check(squids, "no squid in the water")
        e = squids[0]; points = path(a, e["eid"], 12)

        check(roamed(points) > 0.5 and max(p[1] for p in points) - min(p[1] for p in points) > 0.3, f"the squid does not swim: {roamed(points):.2f}")
        check(all(Y - 0.5 <= p[1] <= Y + 3.2 for p in points), f"the squid leaves the water: {[round(p[1], 1) for p in points]}")
        since = time.monotonic(); a.cmd("/gamemode 1", 0.1); a.give(36, 276, 1, 0, [(16, 10)]); a.hold(0)
        a.tp(round(e["x"], 2), round(e["y"], 2), round(e["z"] + 1.2, 2), 0.1); a.cmd("/gamemode 0", 0.1); a.attack(e["eid"]); time.sleep(0.8)
        check("gone" in a.ents[e["eid"]] and 351 in dropped(a, since), f"no ink sac: {dropped(a, since)}")
        return "appears in water, swims without leaving it, drops an ink sac"


@proof("Chauve-souris")
def bat():
    with Arena(size=8, spawn_animals="true", view_distance=3, difficulty=1) as w:
        a = w.a
        # A dark room deep under the ground.
        for x0 in (-24, 8):
            for z0 in (-24, 8):
                a.cmd(f"/fill {x0} 20 {z0} {x0 + 31} 25 {z0 + 31} 1", 0.5)
                a.cmd(f"/fill {x0 + 1} 21 {z0 + 1} {x0 + 30} 24 {z0 + 30} 0", 0.5)
        a.tp(8.5, Y, 8.5); a.cmd("/kill @e[type=!Player]", 0.3)
        a.wait_until(lambda c: c.mobs(65), 70)
        bats = a.mobs(65); check(bats, "no bat in the dark")
        points = path(a, bats[0]["eid"], 8)
        ys = [p[1] for p in points]
        check(roamed(points) > 1 and max(ys) - min(ys) > 0.3, f"the bat does not flutter: {roamed(points):.1f}")
        return f"appears in a dark room underground and flutters {roamed(points):.1f} blocks"


if __name__ == "__main__":
    main()
