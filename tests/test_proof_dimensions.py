#!/usr/bin/env python3
"""Live proofs of the Nether and the End: portals, fortress, spawns, water, sounds."""
import math
import struct
import time

from prooflib import FLOOR, Arena, check, main, proof

Y = FLOOR + 1
PORTAL, OBSIDIAN = 90, 49


def arena(**props):
    props.setdefault("view_distance", 4)
    return Arena(size=24, **props)


def forget(a):
    """The client keeps blocks by position only: drop them before changing dimension."""
    with a.lock:
        a.blocks.clear(); a.chunks.clear(); a.ents.clear()


def around(a, at, bid, reach=4):
    x, y, z = (math.floor(c) for c in at)
    return [(x + dx, y + dy, z + dz) for dx in range(-reach, reach + 1) for dy in range(-2, 6)
            for dz in range(-reach, reach + 1) if a.block(x + dx, y + dy, z + dz)[0] == bid]


def go(a, command, dim):
    forget(a)
    a.cmd(command, 1.5)
    check(a.wait_until(lambda c: c.dim == dim, 6), f"{command}: still in dimension {a.dim}")
    time.sleep(0.5)


def build_portal(a, x, z=8):
    """An obsidian frame on the platform, lit with flint and steel."""
    a.tp(x + 1.5, Y, z + 3.5)
    a.fill((x, Y, z), (x + 3, Y + 4, z), OBSIDIAN)
    a.fill((x + 1, Y + 1, z), (x + 2, Y + 3, z), 0)
    a.give(36, 259); a.hold(0)
    a.use(x + 1, Y, z, 1)
    check(a.wait_until(lambda c: c.block(x + 1, Y + 1, z)[0] == PORTAL, 4), f"the frame at {x} does not light")


def step_in(a, x, y, z, dim):
    """Walk into the portal cell and wait to come out on the other side."""
    forget(a)
    a.tp(x, y, z, 0.2)
    check(a.wait_until(lambda c: c.dim == dim, 8), f"the portal at {(x, y, z)} leads nowhere (dimension {a.dim})")
    check(a.wait_until(lambda c: len(c.chunks) > 20, 8), "the other side never loads")
    time.sleep(1.0)
    return a.pos


@proof("Portail fixe près du spawn (cadre obsidienne 4×5, intérieur 2×3)")
def arrival_portal():
    with arena() as w:
        a = w.a
        go(a, "/nether", -1)
        portal = around(a, a.pos, PORTAL)
        check(len(portal) == 6, f"interior of {len(portal)} portal blocks")
        xs, ys, zs = ([p[i] for p in portal] for i in range(3))
        check(len(set(zs)) == 1 and len(set(xs)) == 2 and len(set(ys)) == 3, f"not 2x3: {portal}")
        z, x0, y0 = zs[0], min(xs) - 1, min(ys) - 1
        frame = [(x0 + i, y0 + j, z) for i in range(4) for j in range(5) if i in (0, 3) or j in (0, 4)]
        check(all(a.block(*p)[0] == OBSIDIAN for p in frame), "the obsidian frame is not 4x5")
        check(math.dist(a.pos, (min(xs) + 1, min(ys), z)) < 3, f"arrival far from the portal: {a.pos}")
    return f"a 4x5 obsidian frame with a 2x3 portal at {(x0, y0, z)} where one arrives"


@proof("Liaison dynamique des portails (recherche du portail proche)")
def linking():
    with arena() as w:
        a = w.a
        build_portal(a, 20)
        there = step_in(a, 22.0, Y + 1, 8.5, -1)
        check(abs(there[0] - 22 / 8) < 20 and abs(there[2] - 8.5 / 8) < 20, f"not near x/8: {there}")
        check(around(a, there, PORTAL), "no portal was built on the other side")
        away = (there[0], there[1], there[2] + 3)
        a.tp(*away, 2.0)
        back = step_in(a, *there, 0)
        check(math.dist(back, (22.0, Y + 1, 8.5)) < 2.5, f"the way back leads elsewhere: {back}")
        a.tp(22.0, Y + 1, 12.5, 2.0)
        build_portal(a, -4)          # another one, three blocks away seen from the Nether
        again = step_in(a, -2.0, Y + 1, 8.5, -1)
        check(math.dist(again, there) < 2.5, f"a second portal nearby built its own exit: {there} then {again}")
    return f"x/8 arrival at {tuple(round(c, 1) for c in there)}, the way back returns to the first portal, a second one links to the same"


@proof("Forteresse du Nether")
def fortress():
    with arena(spawn_monsters="true", difficulty=2) as w:
        a = w.a
        go(a, "/nether", -1)
        forget(a)
        a.tp(128.5, 70, 128.5, 2.0)
        check(a.wait_until(lambda c: all((i, j) in c.chunks for i in range(6, 11) for j in range(6, 11)), 10), "no fortress chunks")
        brick = lambda x, y, z: a.block(x, y, z)[0] == 112
        deck = sum(brick(x, 52, 128) for x in range(97, 160)) + sum(brick(128, 52, z) for z in range(97, 160))
        rails = sum(a.block(130, 53, z)[0] == 113 for z in range(97, 122))
        pillars = sum(brick(x, 30, z) for x in (100, 112, 144, 156) for z in (126, 130))
        wart = sum(a.block(x, 53, z)[0] == 115 and a.block(x, 52, z)[0] == 88 for x in range(131, 138) for z in range(131, 138))
        cages = [p for p in [(158, 53, 128), (98, 53, 128)] if a.block(*p)[0] == 52]
        chests = [p for p in [(129, 53, 152), (127, 53, 104)] if a.block(*p)[0] == 54]
        check(deck >= 120 and rails >= 15 and pillars >= 6 and wart >= 20, f"deck {deck}, rails {rails}, pillars {pillars}, wart {wart}")
        check(len(cages) == 2 and len(chests) == 2, f"{len(cages)} spawners, {len(chests)} chests")
        a.tp(129.5, 53, 151.5, 0.5); a.open(chests[0], "minecraft:chest")
        loot = [s for s in a.win[2][:27] if s[0] > 0]; a.close_window()
        check(loot, "the fortress chest is empty")
        since = time.monotonic()
        a.tp(150.5, 53, 128.5, 0.3); a.survive(); a.cmd("/effect Anna resistance 90 4"); a.cmd("/effect Anna fire_resistance 90")
        born = lambda c: [m for m in c.mobs(61, since=since) if math.dist((m["x0"], m["z0"]), (158, 128)) < 6]
        check(a.wait_until(born, 25), "no blaze from the cage")
    return f"brick bridges on pillars with rails, a wart garden, 2 blaze cages and 2 chests ({len(loot)} loot stacks)"


@proof("Spawn de mobs du Nether (pigman, blaze, ghast)")
def nether_spawns():
    with arena(spawn_monsters="true", difficulty=2) as w:
        a = w.a
        go(a, "/nether", -1)
        a.tp(128.5, 60, 128.5, 1.0)
        a.cmd("/gamemode 0"); a.cmd("/effect Anna resistance 600 4"); a.cmd("/effect Anna fire_resistance 600")
        a.fill((127, 59, 127), (129, 59, 129), 112)
        since = time.monotonic()
        seen = lambda c: {k for k in (56, 57, 61) if c.mobs(k, since=since)}
        a.wait_until(lambda c: len(seen(c)) == 3, 75)
        check(seen(a) == {56, 57, 61}, f"born by themselves: {seen(a)} (56 ghast, 57 pigman, 61 blaze)")
        overworld = [m["kind"] for m in a.mobs(since=since) if m["kind"] in (50, 52, 54)]
        check(not overworld, f"overworld monsters in the Nether: {overworld}")
        count = {k: len(a.mobs(k, since=since)) for k in (57, 56, 61)}
    return f"with no summon: {count[57]} pigmen, {count[56]} ghasts and {count[61]} blazes (fortress), no overworld monster"


@proof("Eau impossible à poser / s'évapore dans le Nether")
def water():
    with arena() as w:
        a = w.a
        go(a, "/nether", -1)
        a.tp(300.5, 71, 300.5, 1.5)
        a.fill((298, 70, 298), (303, 70, 303), 112); a.fill((298, 71, 298), (303, 73, 303), 0)
        a.give(36, 326); a.hold(0)
        a.cmd("/gamemode 0"); a.cmd("/effect Anna fire_resistance 90")
        since = time.monotonic()
        a.use(302, 70, 300, 1); time.sleep(1.0)
        check(a.block(302, 71, 300)[0] not in (8, 9), "water stays in the Nether")
        check(a.heard("random.fizz", since), "no hiss when it boils away")
        check(a.count(325) == 1 and a.count(326) == 0, f"bucket not emptied: {a.count(325)} empty, {a.count(326)} full")
        a.cmd("/gamemode 1"); a.give(36, 327); a.cmd("/gamemode 0")
        a.use(299, 70, 300, 1); time.sleep(0.8)
        check(a.block(299, 71, 300)[0] in (10, 11), "lava can still be poured")
    return "a water bucket hisses and leaves only the empty bucket, lava pours normally"


@proof("Brume rouge, ambiance sonore du Nether")
def atmosphere():
    with arena(spawn_monsters="true", difficulty=2) as w:
        a = w.a
        go(a, "/nether", -1)
        check(a.respawns and a.respawns[-1] == -1, "the client is not told it is in the Nether (which is what tints the fog)")
        a.tp(300.5, 71, 300.5, 1.5)
        a.fill((294, 70, 294), (306, 70, 306), 112); a.fill((294, 71, 294), (306, 75, 306), 0)
        # Walls, or the pigman wanders off down the netherrack and out of earshot.
        for x0, z0, x1, z1 in ((293, 293, 307, 293), (293, 307, 307, 307), (293, 294, 293, 306), (307, 294, 307, 306)):
            a.fill((x0, 71, z0), (x1, 72, z1), 112)
        # The pigman first: the ghast's fireballs would blow the floor from under it.
        since = time.monotonic()
        a.cmd("/summon PigZombie 303 71 300")
        a.wait_until(lambda c: c.heard("mob.zombiepig.zpig", since), 60)
        grunts = len(a.heard("mob.zombiepig.zpig", since))
        since = time.monotonic()
        a.cmd("/summon Ghast 296 74 300")
        a.wait_until(lambda c: c.heard("mob.ghast.moan", since), 60)
        moans = len(a.heard("mob.ghast.moan", since))
        check(grunts and moans, f"the Nether is silent: {grunts} grunts, {moans} moans")
    return f"dimension -1 sent to the client (red fog is drawn from it); heard {grunts} pigman grunts and {moans} ghast moans"


@proof("Endermen dans l'End")
def end_endermen():
    with arena(spawn_monsters="true", difficulty=2) as w:
        a = w.a
        go(a, "/end", 1)
        since = time.monotonic()          # whatever was seen before belongs to the overworld
        a.cmd("/gamemode 0"); a.cmd("/effect Anna resistance 600 4")
        check(a.wait_until(lambda c: len(c.mobs(58)) >= 3, 45), f"endermen born by themselves: {len(a.mobs(58))}")
        born = {m["eid"]: (m["x"], m["y"], m["z"]) for m in a.mobs(58)}
        moved = lambda c: [e for e, p in born.items() if e in c.ents and math.dist(p, (c.ents[e]["x"], c.ents[e]["y"], c.ents[e]["z"])) > 4]
        check(a.wait_until(moved, 30), "they never move")
        others = [m["kind"] for m in a.mobs(since=since) if m["kind"] in (50, 51, 52, 54)]
        check(not others, f"other monsters in the End: {others}")
    return f"{len(born)} endermen appear by themselves on the island and roam, no other monster"


def states(a, mark):
    with a.lock:
        return [struct.unpack(">Bf", data[:5]) for pid, data in a.events[mark:] if pid == 0x2B]


@proof("Respawn de l'End vers le spawn Overworld")
def end_return():
    with arena() as w:
        a = w.a
        home = None
        credits = []
        for trip in range(2):
            go(a, "/end", 1)
            a.tp(60.5, 80, 60.5, 0.5)
            a.fill((58, 70, 58), (64, 70, 64), 121)
            a.setblock(62, 71, 60, 119); time.sleep(0.3)
            mark = len(a.events)
            back = step_in(a, 62.5, 71, 60.5, 0)
            rolled = any(reason == 4 for reason, _ in states(a, mark))
            credits.append(rolled)
            if rolled:
                a.respawn()            # what the client sends once the credits are over
            home = back
            check(a.spawn and math.dist(back, (a.spawn[0] + .5, a.spawn[1], a.spawn[2] + .5)) < 2, f"came out at {back}, spawn {a.spawn}")
            a.cmd("/gamemode 1")
            time.sleep(1.0)
        check(credits == [True, False], f"the credits roll once: {credits}")
    return f"the exit portal brings one back to the world spawn {tuple(round(c) for c in home)}, with the credits the first time only"


if __name__ == "__main__":
    main()
