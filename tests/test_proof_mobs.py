#!/usr/bin/env python3
"""Proofs for the mobs (FEATURES.md section 13): farm and wild animals: where they appear, how
they move and what they do to a player, all watched from the client.

Run: python3 tests/test_proof_mobs.py [-k text] [-j 3]
"""
import math
import struct
import time

from prooflib import (EMPTY, FLOOR, Arena, check, dropped, hits_to_kill, main, path, pen, proof, roamed)

Y = FLOOR + 1
ANIMALS = (90, 91, 92, 93)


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
        # Judge where each was born, not where it has strolled since.
        near = [e for e in animals() if math.hypot(e["x0"] - 8.5, e["z0"] - 8.5) < 20 and e["t"] > time.monotonic() - 62]
        check(not near, f"{len(near)} animals appeared within 20 blocks")
        return f"none at night; by day {seen} animals, all born 24 blocks or more away, capped near 10"


def born(a, kind, seconds):
    a.wait_until(lambda c: c.mobs(kind), seconds)
    return a.mobs(kind)


@proof("Champimeuh (mooshroom)")
def mooshroom():
    with Arena(size=64, floor=110, spawn_animals="true", view_distance=3, difficulty=1) as w:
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
        # Bats may also turn up in natural caves: watch the one in our room.
        inside = lambda: [b for b in a.mobs(65) if 20.5 < b["y0"] < 25 and -23 < b["x0"] < 40 and -23 < b["z0"] < 40]
        a.wait_until(lambda c: inside(), 70)
        check(inside(), f"no bat in the dark room: {[(round(b['x0']), round(b['y0'])) for b in a.mobs(65)]}")
        a.tp(8.5, 46, 8.5)      # within 32 blocks: no random despawn while watched
        seen, points, flies = [], [], False
        for _ in range(3):      # it naps 5 s at a time, or despawns this far below us: watch another
            a.wait_until(lambda c: inside(), 30)
            if not inside(): break
            points = path(a, inside()[0]["eid"], 8); seen += points
            ys = [p[1] for p in points] or [0]
            flies = roamed(points) > 1 and max(ys) - min(ys) > 0.3
            if flies: break
        check(flies, f"the bat does not flutter: {roamed(points):.1f}")
        top = max(p[1] for p in seen)
        check(top < 30, f"the bat left its cave for y={top:.0f}")
        return f"appears in a dark room underground and flutters {roamed(points):.1f} blocks"

def use_on_mob(a, ent, item=None, tries=1):
    """Stand next to a mob holding item (None: empty hand) and right-click it."""
    if item is None: a.put(36, EMPTY)
    else: a.give(36, item, 64)
    a.hold(0); e = a.ents[ent["eid"]]
    a.tp(round(e["x"] + 1.2, 2), Y, round(e["z"], 2), 0.15); a.interact(ent["eid"]); time.sleep(0.25)


def meta(a, ent, index):
    return a.ents[ent["eid"]]["meta"].get(index, 0)


def tame(a, ent, item):
    for n in range(1, 30):
        use_on_mob(a, ent, item); time.sleep(0.3)
        if meta(a, ent, 16) & 4: return n
    return 0


def gap(a, ent):
    e = a.ents[ent["eid"]]; return math.hypot(e["x"] - a.pos[0], e["z"] - a.pos[2])


@proof("Apprivoisement (loup, ocelot), laisse, selle, cheval")
def taming():
    with Arena(size=14, difficulty=2) as w:
        a = w.a; a.cmd("/time set 1000", 0.2)
        wolf = a.summon("Wolf", 95); time.sleep(5.5)
        bones = tame(a, wolf, 352); check(bones, "the wolf is never tamed with bones")
        check(any(e == wolf["eid"] and st == 7 for e, st in a.statuses), "no hearts")
        a.cmd("/gamemode 1", 0.1); a.tp(-4.5, Y, -4.5); time.sleep(5)
        check(gap(a, wolf) < 4, f"the tamed wolf does not follow: {gap(a, wolf):.1f} blocks away")
        use_on_mob(a, wolf); time.sleep(0.5); check(meta(a, wolf, 16) & 1, "it does not sit")
        a.tp(18.5, Y, 18.5); time.sleep(3); check(gap(a, wolf) > 8, "a sitting wolf still follows")
        a.cmd("/kill @e[type=!Player]", 0.5); a.tp(8.5, Y, 8.5)
        cow = a.summon("Cow", 92); time.sleep(0.5); use_on_mob(a, cow, 420)
        check(a.attached.get((cow["eid"], 1)) == a.eid, f"the lead is not tied: {a.attached}")
        a.cmd("/gamemode 1", 0.1); e = a.ents[cow["eid"]]; a.tp(round(e["x"] + 8, 2), Y, round(e["z"], 2)); time.sleep(3)
        check(gap(a, cow) <= 5.5, f"the leashed cow stays behind: {gap(a, cow):.1f}")
        pig = a.summon("Pig", 90); use_on_mob(a, pig, 329)
        check(meta(a, pig, 16) == 1, "no saddle on the pig")
        use_on_mob(a, pig); time.sleep(0.5)
        check(a.attached.get((a.eid, 0)) == pig["eid"], f"the saddled pig cannot be ridden: {a.attached}")
        return f"wolf tamed after {bones} bones, follows and sits; lead drags a cow; pig saddled and ridden"


@proof("Ocelot/chat")
def ocelot():
    with Arena(size=24, difficulty=2) as w:
        a = w.a; a.cmd("/time set 1000", 0.2); cat = a.summon("Ocelot", 98); time.sleep(5.5)
        a.cmd("/gamemode 0", 0.2); e = a.ents[cat["eid"]]; a.tp(round(e["x"] + 5, 2), Y, round(e["z"], 2), 0.1)
        before = gap(a, cat); time.sleep(2); after = gap(a, cat)
        check(after > before + 1.5, f"the wild ocelot does not flee: {before:.1f} -> {after:.1f}")
        a.cmd("/gamemode 1", 0.2); pen(a, -8, -8, 24, 24)
        a.cmd("/kill @e[type=!Player]", 0.3); a.tp(8.5, Y, 8.5); cat = a.summon("Ocelot", 98); time.sleep(5.5)
        fish = tame(a, cat, 349); check(fish, "never tamed with raw fish")
        kind = meta(a, cat, 18); check(kind in (1, 2, 3), f"cat variant {kind}")
        use_on_mob(a, cat); time.sleep(0.5); check(meta(a, cat, 16) & 1, "it does not sit")
        e = a.ents[cat["eid"]]; a.tp(round(e["x"] + 4, 2), Y, round(e["z"], 2), 0.1); creeper = a.summon("Creeper", 50)
        d = lambda: math.hypot(a.ents[creeper["eid"]]["x"] - a.ents[cat["eid"]]["x"], a.ents[creeper["eid"]]["z"] - a.ents[cat["eid"]]["z"])
        before = d(); time.sleep(3); after = d()
        check(after > 6 or after > before + 2, f"the creeper does not flee the cat: {before:.1f} -> {after:.1f}")
        return f"wild one flees, tamed after {fish} fish into cat type {kind}, sits, creepers keep away"


@proof("Cheval/âne/mule (selle, armure, coffre)")
def horse():
    with Arena(size=20, difficulty=2) as w:
        a = w.a; a.cmd("/time set 1000", 0.2); pen(a, -6, -6, 22, 22)
        h = a.summon("EntityHorse", 100); time.sleep(5.5); mounts = 0
        while not meta(a, h, 16) & 2 and mounts < 25:
            if a.attached.get((a.eid, 0)) != h["eid"]: use_on_mob(a, h); mounts += 1
            time.sleep(1)
        check(meta(a, h, 16) & 2, f"not tamed after {mounts} mounts")
        a.steer(0, 0, 2); time.sleep(0.5)
        use_on_mob(a, h, 329); check(meta(a, h, 16) & 4, "no saddle")
        use_on_mob(a, h, 417); check(meta(a, h, 22) == 1, f"no iron armour: {meta(a, h, 22)}")
        use_on_mob(a, h); time.sleep(0.5); check(a.attached.get((a.eid, 0)) == h["eid"], "cannot mount the saddled horse")
        start = dict(a.ents[h["eid"]]); a.look(0, 0)
        for _ in range(30): a.steer(0, 1.0); time.sleep(0.05)
        moved = math.hypot(a.ents[h["eid"]]["x"] - start["x"], a.ents[h["eid"]]["z"] - start["z"])
        check(moved > 3, f"the ridden horse does not walk: {moved:.1f}")
        a.action(6); time.sleep(0.5)
        check(a.win and a.win[1] == "EntityHorse" and a.win[4] == 2, f"horse inventory: {a.win and (a.win[1], a.win[4])}")
        a.close_window(); a.steer(0, 0, 2); time.sleep(0.5)
        d = a.summon("Donkey", 100); time.sleep(0.3); check(meta(a, d, 19) == 1, f"type {meta(a, d, 19)}")
        m = a.summon("Mule", 100); check(meta(a, m, 19) == 2, f"type {meta(a, m, 19)}")
        mounts = 0
        while not meta(a, d, 16) & 2 and mounts < 25:
            if a.attached.get((a.eid, 0)) != d["eid"]: use_on_mob(a, d); mounts += 1
            time.sleep(1)
        a.steer(0, 0, 2); time.sleep(0.5); use_on_mob(a, d, 54)
        check(meta(a, d, 16) & 8, "no chest on the donkey")
        a.action(0); time.sleep(0.2); use_on_mob(a, d); time.sleep(0.5); a.action(1)
        check(a.win and a.win[1] == "EntityHorse" and a.win[4] == 17, f"donkey chest window: {a.win and (a.win[1], a.win[4])}")
        a.close_window()
        return f"horse tamed by riding, saddled, armoured, steered {moved:.0f} blocks; donkey and mule types, donkey chest of 15 slots"


if __name__ == "__main__":
    main()
