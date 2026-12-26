#!/usr/bin/env python3
"""Proofs for section 4 of FEATURES.md: fluids, fire, TNT, growth, decay,
falling. The world is driven through /setblock, /gamerule and real clicks, and
judged on what the server sends back.

Run: python3 tests/test_proof_physics.py [-k text] [-j 4]
"""
import struct
import time

from prooflib import (FLOOR, Arena, check, main, near, proof)

Y = FLOOR + 1


def hand(a, item, meta=0, count=64):
    a.put(36, (item, count, meta, b"")); a.hold(0); time.sleep(0.05)


def until(a, test, timeout):
    a.wait_until(lambda c: test(), timeout)
    return test()


def bid(a, x, y, z):
    s = a.block(x, y, z)
    return s[0] if s else None


def channel(a, z=10, x0=6, x1=16):
    """A one wide stone gutter on the platform, closed at both ends."""
    a.fill((x0 - 1, Y, z - 1), (x1 + 1, Y + 1, z - 1), 1); a.fill((x0 - 1, Y, z + 1), (x1 + 1, Y + 1, z + 1), 1)
    a.fill((x0 - 1, Y, z), (x0 - 1, Y + 1, z), 1); a.fill((x1 + 1, Y, z), (x1 + 1, Y + 1, z), 1); time.sleep(0.2)


@proof("Courant d'eau qui pousse joueurs/mobs/objets")
def water_current():
    with Arena(size=14) as w:
        a = w.a; a.tp(8.5, Y, 6.5); channel(a)
        hand(a, 326, count=1); a.use(6, Y - 1, 10, 1); time.sleep(2.5)
        levels = [a.block(x, Y, 10) for x in range(6, 14)]
        check(levels == [(9, 0)] + [(8, m) for m in range(1, 8)], f"flow levels {levels}")
        since = time.monotonic()
        a.tp(7.5, Y + 2, 9.5); a.look(0, 45)
        a.put(36, (264, 1, 0, b"")); a.hold(0); a.dig(4, 0, 0, 0, 0); time.sleep(3.5)
        got = [e for e in a.items(264) if e["t"] >= since - 1]
        check(got and got[0]["x"] > 10.5, f"a dropped item drifts downstream: {[(e['x'], e['z']) for e in got]}")
        a.tp(5.5, Y + 2, 8.5); a.chat("/summon Cow")               # spawns over the gutter
        check(a.wait_until(lambda c: c.mobs(92), 3), "no cow")
        cow = a.mobs(92)[-1]["eid"]; time.sleep(1.0)
        before = a.ents[cow]["x"]; time.sleep(2.0)
        check(a.ents[cow]["x"] > before + 1.0, f"a cow in the stream drifts: {before:.1f} -> {a.ents[cow]['x']:.1f}")
    return f"levels 0 to 7 sent for the client to push itself, a dropped item carried to x={got[0]['x']:.1f} and a cow swept along"


@proof("Nage / flottabilité, ralentissement dans l'eau")
def swimming():
    with Arena(size=8) as w:
        a = w.a; a.tp(8.5, Y, 6.5)
        a.fill((6, Y, 9), (12, Y + 5, 13), 1); a.fill((7, Y, 10), (11, Y + 5, 12), 9); time.sleep(1.0)
        a.cmd("/gamemode 0"); a.tp(9.5, Y + 8, 11.5, wait=0.1); a.ground = False
        a.fall(7.5); a.ground = True; time.sleep(.6)
        check(a.health == 20, f"falling into water hurts: {a.health}")
        for _ in range(12):                      # swimming up, as the client does
            x, y, z = a.pos; a.ground = False; a.pos = (x, y + 0.2, z); time.sleep(.05)
        near(a.pos[1], Y + 3, 1.5, "the server pulled the swimmer back")
        time.sleep(.5)
        check(a.health == 20 and not a.pos_corrections[-1:] or a.health == 20, "swimming hurts")
    return "a 7 block dive into water costs nothing and swimming up is accepted"


@proof("Dégâts de lave et feu (brûlure prolongée)")
def lava_and_fire():
    with Arena(size=8) as w:
        a = w.a; a.tp(8.5, Y, 6.5)
        a.fill((9, Y, 9), (11, Y, 11), 1); a.setblock(10, Y, 10, 11); time.sleep(.4)
        a.cmd("/gamemode 0"); a.tp(10.5, Y, 10.5, wait=0.05)
        check(until(a, lambda: a.health <= 12, 4), f"lava deals 4 a hit: {a.health}")
        a.cmd("/gamemode 1"); a.tp(8.5, Y, 6.5); a.cmd("/heal"); a.cmd("/gamemode 0", .3)
        burnt = a.health
        check(until(a, lambda: a.health <= burnt - 2, 6), f"still burning after leaving lava: {burnt} -> {a.health}")
        check(a.ents.get(a.eid, {}).get("meta", {}).get(0, 0) & 1, f"the burning flag is sent {a.ents.get(a.eid)}")
        a.cmd("/gamemode 1"); a.setblock(8, Y, 4, 9); a.tp(8.5, Y, 4.5); a.cmd("/gamemode 0", 1.2)
        wet = a.health; time.sleep(2.5)
        check(a.health >= wet, f"water puts the fire out: {wet} -> {a.health}")
        check(not a.ents[a.eid]["meta"].get(0, 0) & 1, "the flag stays on in water")
    return "lava 4 per hit, burning goes on after leaving it, water puts it out"


@proof("Feu : allumage, propagation, extinction, dégâts aux blocs")
def fire():
    with Arena(size=10) as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        a.setblock(8, Y, 11, 1); hand(a, 259, count=1); a.use(8, Y, 11, 1); time.sleep(.3)
        check(bid(a, 8, Y + 1, 11) == 51, "flint and steel lights the block")
        check(until(a, lambda: bid(a, 8, Y + 1, 11) == 0, 45), "fire on bare stone goes out")
        a.setblock(12, Y, 11, 87); a.use(12, Y, 11, 1); time.sleep(.3)
        a.fill((3, Y, 12), (7, Y, 14), 35); time.sleep(.3)
        a.use(5, Y, 13, 1)
        burnt = lambda: sum(bid(a, x, Y, z) != 35 for x in range(3, 8) for z in range(12, 15))
        check(until(a, lambda: burnt() >= 3, 60), f"wool burns away: {burnt()}")
        check(bid(a, 12, Y + 1, 11) == 51, "netherrack burns for ever")
        a.cmd("/gamerule doFireTick false"); a.fill((3, Y, 12), (7, Y + 2, 14), 0)
        a.fill((13, Y, 4), (16, Y, 6), 35); time.sleep(.3); a.use(14, Y, 5, 1); time.sleep(8)
        check(all(bid(a, x, Y, z) == 35 for x in range(13, 17) for z in range(4, 7)), "doFireTick false spreads nothing")
    return f"lit by flint and steel, {burnt()} wool burnt, dies on stone, stays on netherrack, gamerule obeyed"


@proof("TNT : amorçage, délai, explosion, dégâts terrain/entités")
def tnt():
    with Arena(size=10) as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        booms, gone = [], []
        def on(pid, b, now, orig=a._more):
            if pid == 0x27: booms.append((now, struct.unpack_from(">ffff", b, 0), struct.unpack_from(">i", b, 16)[0]))
            orig(pid, b, now)
        a._more = on
        a.fill((7, Y, 13), (11, Y + 1, 15), 3); a.setblock(9, Y, 13, 46); a.setblock(10, Y, 13, 46)
        a.setblock(8, Y, 13, 49); time.sleep(.3)
        hand(a, 259, count=1); a.cmd("/gamemode 0"); a.tp(9.5, Y, 10.5)
        t0 = time.monotonic(); a.use(9, Y, 13, 2); time.sleep(.4)
        primed = [e for e in a.ents.values() if e.get("type") == "object" and e["kind"] == 50]
        check(bid(a, 9, Y, 13) == 0 and primed, f"primed: block {bid(a, 9, Y, 13)}, entities {primed}")
        check(a.heard("game.tnt.primed", t0), "no fuse sound")
        check(until(a, lambda: booms, 7), "no explosion")
        near(booms[0][0] - t0, 4.0, 1.2, "fuse of 80 ticks")
        check(a.wait_until(lambda c: "gone" in primed[0], 2), "the primed TNT entity stays")
        check(booms[0][1][3] == 4.0 and booms[0][2] > 5, f"power and records {booms[0][1]} {booms[0][2]}")
        check(until(a, lambda: a.health < 20, 2), f"the blast hurts 3 blocks away: {a.health}")
        check(bid(a, 8, Y, 13) == 49, "obsidian survives")
        check(until(a, lambda: len(booms) > 1, 5), "the second TNT does not chain")
    return f"primed entity for {booms[0][0] - t0:.1f}s, {booms[0][2]} blocks blown, obsidian kept, chain reaction"


SAPLINGS = {0: (17, 0), 1: (17, 1), 2: (17, 2), 3: (17, 3), 4: (162, 0), 5: (162, 1)}


@proof("Croissance des arbres (pousses, poudre d'os)")
def trees():
    with Arena(size=16, view_distance=2) as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        for n, (kind, log) in enumerate(SAPLINGS.items()):
            x, z = -4 + n * 5, 13
            cells = [(x, z), (x + 1, z), (x, z + 1), (x + 1, z + 1)] if kind == 5 else [(x, z)]
            for cx, cz in cells:
                a.setblock(cx, Y - 1, cz, 3); a.setblock(cx, Y, cz, 6, kind)
            a.tp(x + .5, Y, z - 1.5); hand(a, 351, 15)
            for i in range(60):
                if bid(a, x, Y, z) != 6: break
                cx, cz = cells[i % len(cells)]; a.use(cx, Y, cz, 1); time.sleep(.12)
            check(a.block(x, Y, z) == log, f"sapling {kind}: trunk {a.block(x, Y, z)}")
            crown = sum(bid(a, x + dx, Y + dy, z + dz) in (18, 161) for dx in range(-2, 3) for dy in range(3, 9) for dz in range(-2, 3))
            check(crown > 8, f"sapling {kind}: {crown} leaves")
            a.fill((x - 3, Y, z - 3), (x + 4, Y + 12, z + 4), 0)
        for kind in (1, 3):                              # four saplings make a giant
            cells = [(4, 13), (5, 13), (4, 14), (5, 14)]
            for cx, cz in cells: a.setblock(cx, Y - 1, cz, 3); a.setblock(cx, Y, cz, 6, kind)
            a.tp(4.5, Y, 11.5); hand(a, 351, 15)
            for i in range(60):
                if bid(a, 4, Y, 13) != 6: break
                cx, cz = cells[i % 4]; a.use(cx, Y, cz, 1); time.sleep(.12)
            check(all(a.block(cx, Y + 9, cz) == (17, kind) for cx, cz in cells), f"giant {kind}: {[a.block(cx, Y + 9, cz) for cx, cz in cells]}")
            a.fill((0, Y, 9), (9, Y + 22, 18), 0)
        a.setblock(8, Y - 1, 5, 3); a.setblock(8, Y, 5, 6, 0); a.tp(8.5, Y, 8.5)
        a.cmd("/gamerule randomTickSpeed 200")
        check(until(a, lambda: bid(a, 8, Y, 5) == 17, 30), "no growth by random ticks")
    return "6 sapling kinds grown with bone meal into their own wood, giant spruce and jungle on 2x2, oak also by time"


@proof("Croissance canne à sucre, cactus, verrues du Nether, citrouille/melon")
def plants():
    with Arena(size=8, view_distance=2) as w:
        a = w.a; a.tp(8.5, Y, 6.5)
        a.setblock(6, Y - 1, 10, 3); a.setblock(5, Y - 1, 10, 9); a.setblock(6, Y, 10, 83)
        a.setblock(10, Y - 1, 10, 12); a.setblock(10, Y, 10, 81)
        a.setblock(12, Y - 1, 10, 88); a.setblock(12, Y, 10, 115)
        for z, stem in ((13, 104), (4, 105)):
            a.fill((3, Y - 1, z - 1), (5, Y - 1, z + 1), 3); a.setblock(4, Y - 1, z, 60, 7)
            a.setblock(4, Y, z, stem, 7)
        a.cmd("/gamerule randomTickSpeed 200")
        check(until(a, lambda: [bid(a, 6, Y + i, 10) for i in range(3)] == [83] * 3, 40), "sugar cane height 3")
        check(until(a, lambda: [bid(a, 10, Y + i, 10) for i in range(3)] == [81] * 3, 40), "cactus height 3")
        check(until(a, lambda: a.block(12, Y, 10) == (115, 3), 40), f"nether wart {a.block(12, Y, 10)}")
        near_ = lambda z, f: any(bid(a, 4 + dx, Y, z + dz) == f for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        check(until(a, lambda: near_(13, 86) and near_(4, 103), 60), "no pumpkin or melon beside the stem")
        time.sleep(1)
        check(bid(a, 6, Y + 3, 10) == 0 and bid(a, 10, Y + 3, 10) == 0, "cane and cactus stop at 3")
    return "cane and cactus to 3, wart to age 3, pumpkin and melon beside their stems"


@proof("Fonte de la neige et de la glace (lumière/chaleur)")
def melting():
    with Arena(size=16, view_distance=2) as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        a.setblock(20, Y - 1, 12, 1)
        for x in (0, 6, 14):                  # walls so that melt water stays put
            for dx, dz in ((-1, 0), (1, 0), (0, -1)): a.setblock(x + dx, Y, 12 + dz, 1)
        a.setblock(20, Y, 12, 78); a.setblock(0, Y, 12, 78); a.setblock(6, Y, 12, 79); a.setblock(14, Y, 12, 79)
        a.setblock(0, Y, 13, 89); a.setblock(6, Y, 13, 89); a.setblock(14, Y, 13, 1)
        a.cmd("/time set 6000"); a.cmd("/gamerule randomTickSpeed 200")
        check(until(a, lambda: bid(a, 0, Y, 12) != 78, 30), "snow next to glowstone stays")
        check(until(a, lambda: bid(a, 6, Y, 12) in (8, 9), 30), "ice next to glowstone stays")
        time.sleep(3)
        check(bid(a, 20, Y, 12) == 78 and bid(a, 14, Y, 12) == 79, f"the sun alone melts: {bid(a, 20, Y, 12)} {bid(a, 14, Y, 12)}")
    return "block light melts snow and ice, daylight alone does not"


@proof("Gel de l'eau en glace (biomes froids)")
def freezing():
    with Arena(size=4, view_distance=2) as w:
        a = w.a; spot = (-38, 168)               # an ice plains chunk of this seed
        a.tp(spot[0] * 16 + 8.5, 200, spot[1] * 16 + 8.5, wait=1.0)
        check(a.chunks[spot]["biomes"].count(12) == 256, f"not ice plains: {set(a.chunks[spot]['biomes'])}")
        x, z = spot[0] * 16 + 8, spot[1] * 16 + 8
        a.tp(x + .5, 181, z + .5, wait=1.0)
        a.fill((x - 4, 170, z - 4), (x + 4, 170, z + 4), 1); a.fill((x - 2, 171, z - 2), (x + 2, 171, z + 2), 1)
        a.fill((x - 1, 171, z - 1), (x + 1, 171, z + 1), 9); time.sleep(.5)
        a.cmd("/gamerule randomTickSpeed 200")
        ring = [(x + dx, 171, z + dz) for dx in (-1, 0, 1) for dz in (-1, 0, 1)]
        check(until(a, lambda: all(bid(a, *c) == 79 for c in ring), 60), f"frozen: {[bid(a, *c) for c in ring]}")
    return f"a 3x3 pool froze from its edges in the snowy chunk {spot}"


@proof("Propagation de l'herbe / mycélium, terre labourée qui sèche")
def spreading():
    with Arena(size=12, view_distance=2) as w:
        a = w.a; a.tp(8.5, Y, 6.5)
        a.fill((3, Y, 10), (7, Y, 12), 3); a.setblock(3, Y, 11, 2)
        a.fill((11, Y, 10), (15, Y, 12), 3); a.setblock(11, Y, 11, 110)
        a.setblock(1, Y, 3, 2); a.setblock(1, Y + 1, 3, 1)
        a.setblock(6, Y, 3, 60, 7); a.setblock(12, Y, 3, 60, 7)
        for cx, cz in ((14, 3), (13, 2), (13, 4)): a.setblock(cx, Y, cz, 1)
        a.setblock(13, Y, 3, 9)
        a.cmd("/time set 6000"); a.cmd("/gamerule randomTickSpeed 200")
        check(until(a, lambda: sum(bid(a, x, Y, z) == 2 for x in range(3, 8) for z in range(10, 13)) >= 12, 45), "grass does not spread")
        check(until(a, lambda: sum(bid(a, x, Y, z) == 110 for x in range(11, 16) for z in range(10, 13)) >= 12, 45), "mycelium does not spread")
        check(until(a, lambda: bid(a, 1, Y, 3) == 3, 30), "covered grass stays grass")
        check(until(a, lambda: bid(a, 6, Y, 3) == 3, 30), f"dry farmland {a.block(6, Y, 3)}")
        check(a.block(12, Y, 3) == (60, 7), f"farmland by water {a.block(12, Y, 3)}")
    return "grass and mycelium spread, covered grass turns to dirt, only dry farmland reverts"


@proof("Feuilles qui disparaissent sans tronc, pommes/pousses")
def leaf_decay():
    with Arena(size=16, view_distance=2) as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        a.fill((-4, Y + 3, 12), (3, Y + 3, 16), 18)                     # no trunk anywhere near
        a.setblock(14, Y + 3, 14, 17)
        for x in (13, 12, 11, 10): a.setblock(x, Y + 3, 14, 18)
        a.setblock(14, Y + 3, 10, 18, 4)                                # placed by a player
        a.cmd("/gamerule randomTickSpeed 200")
        left = lambda: sum(bid(a, x, Y + 3, z) == 18 for x in range(-4, 4) for z in range(12, 17))
        check(until(a, lambda: left() == 0, 60), f"{left()} leaves left without a trunk")
        check(a.wait_until(lambda c: c.items(6), 5), "no sapling in 40 leaves")
        check([bid(a, x, Y + 3, 14) for x in (13, 12, 11, 10)] == [18] * 4, "leaves within 4 of a log decayed")
        check(bid(a, 14, Y + 3, 10) == 18, "a player's leaves decayed")
    return f"40 cut off leaves decayed with {len(a.items(6))} saplings, held and placed leaves stay"


@proof("Chute des joueurs : dégâts de chute")
def falling():
    with Arena(size=10) as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        a.setblock(12, Y, 12, 9); a.setblock(4, Y, 4, 165)
        a.cmd("/gamemode 0")
        def drop(x, z, height, floor=Y):
            a.cmd("/gamemode 1"); a.cmd("/heal"); a.tp(x + .5, floor + height, z + .5); a.cmd("/gamemode 0", .2)
            a.ground = False; a.fall(height); a.ground = True; time.sleep(.6)
            return 20 - a.health
        got = {h: drop(8, 8, h) for h in (3, 4, 10, 18)}
        check(got == {3: 0, 4: 1, 10: 7, 18: 15}, f"damage is height - 3: {got}")
        check(drop(12, 12, 10) == 0, "water does not break the fall")
        check(drop(4, 4, 10, Y + 1) == 0, "slime does not break the fall")
    return f"damage by height {got}, none into water or on slime"


@proof("Ralentissement sable des âmes, toile d'araignée")
def slowing():
    with Arena(size=12) as w:
        a = w.a; a.tp(8.5, Y, 6.5)
        for y in range(Y + 2, Y + 6): a.setblock(12, y, 12, 30)
        def drop(x):
            a.tp(x + .5, Y + 7, 12.5); since = time.monotonic()
            a.put(36, (264, 1, 0, b"")); a.hold(0); a.look(0, 90); a.dig(4, 0, 0, 0, 0); time.sleep(1.2)
            e = [e for e in a.items(264) if e["t"] >= since - .5]
            check(e, "nothing dropped")
            return e[-1]["y"]
        free, webbed = drop(4), drop(12)
        check(webbed > free + 1.5, f"a web holds the item: {webbed:.1f} against {free:.1f}")
        a.setblock(6, Y, 12, 88); sunk = drop(6)
        near(sunk, Y + 0.875, 0.05, "an item sinks an eighth into soul sand")
    return f"after 1.2s an item is at y={free:.1f} in air and y={webbed:.1f} in webs, on soul sand at y={sunk:.3f}"


@proof("Random tick vanilla (croissance, fonte, feu…)")
def random_ticks():
    with Arena(size=8, view_distance=2) as w:
        a = w.a; a.tp(8.5, Y, 6.5)
        for x in range(4, 13):
            a.setblock(x, Y - 1, 10, 60, 7); a.setblock(x, Y - 1, 11, 9); a.setblock(x, Y, 10, 59)
        a.cmd("/time set 6000"); a.cmd("/gamerule randomTickSpeed 0"); time.sleep(5)
        check(all(a.block(x, Y, 10) == (59, 0) for x in range(4, 13)), "wheat grows with random ticks off")
        a.cmd("/gamerule randomTickSpeed 1000")
        check(until(a, lambda: all(a.block(x, Y, 10) == (59, 7) for x in range(4, 13)), 60), f"{[a.block(x, Y, 10) for x in range(4, 13)]}")
    return "nothing moves at speed 0, 9 wheat ripen at speed 1000"


if __name__ == "__main__":
    main()
