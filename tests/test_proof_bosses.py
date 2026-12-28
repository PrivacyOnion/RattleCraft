#!/usr/bin/env python3
"""Live proofs of the bosses: Ender Dragon, Wither, boss bars, elder guardian."""
import math
import struct
import time

from prooflib import (FLOOR, Arena, check, dec_varint, main, path, proof)

Y = FLOOR + 1
SWORD = (36, 276, 1, 0, [(16, 255)])


def arena(**props):
    return Arena(size=30, spawn_monsters="true", difficulty=2, view_distance=5, **props)


def spot(a, e):
    cur = a.ents[e["eid"]]
    return (cur["x"], cur["y"], cur["z"])


def health_of(a, eid):
    return a.ents.get(eid, {}).get("meta", {}).get(6)


def name_of(a, eid):
    value = a.ents.get(eid, {}).get("meta", {}).get(2)
    return value.decode() if isinstance(value, bytes) else value


def kill(a, eid, tries=8):
    """Stand by the mob and strike until it dies."""
    a.give(*SWORD); a.hold(0)
    for _ in range(tries):
        e = a.ents[eid]
        if "gone" in e:
            return True
        a.tp(round(e["x"] + 1.5, 2), round(e["y"], 2), round(e["z"], 2), 0.05)
        a.attack(eid); time.sleep(0.6)
    return "gone" in a.ents[eid]


def game_states(a, mark):
    with a.lock:
        return [struct.unpack(">Bf", data[:5]) for pid, data in a.events[mark:] if pid == 0x2B]


def flown(a, eid, mark):
    """Every position the server sent for an entity since mark."""
    out = []
    for pid, data in list(a.events[mark:]):
        if pid == 0x18:
            who, at = dec_varint(data, 0)
            if who == eid:
                out.append(tuple(v / 32 for v in struct.unpack_from(">iii", data, at)))
    return out


def the_end(a):
    a.cmd("/end", 3.0)
    a.wait_until(lambda c: c.mobs(63), 10)
    found = a.mobs(63); check(found, "no dragon waits in the End")
    return found[0]


@proof("Ender Dragon (combat, phases, barre de vie)")
def dragon_fight():
    with arena() as w:
        a = w.a; spawned = len(a.events); boss = the_end(a); eid = boss["eid"]
        a.wait_until(lambda c: len(c.mobs(51, "object")) >= 10, 6)
        crystals = a.mobs(51, "object"); check(len(crystals) == 10, f"{len(crystals)} crystals on the pillars")
        path(a, eid, 4)
        ring = [math.hypot(x, z) for x, _, z in flown(a, eid, spawned)]
        round_ = [r for r in ring if 38 < r < 46]     # since it appeared: it swoops after 8 s
        check(len(round_) >= 4, f"the dragon does not circle: {ring[:8]}")
        # It comes down to perch on the fountain, then leaves again.
        a.wait_until(lambda c: math.hypot(c.ents[eid]["x"], c.ents[eid]["z"]) < 1 and c.ents[eid]["y"] < 68, 30)
        perch = spot(a, boss); check(math.hypot(perch[0], perch[2]) < 1 and perch[1] < 68, f"never perches: {perch}")
        a.give(*SWORD[:4], [(16, 20)]); a.hold(0)
        a.tp(1.5, 67, 0.5, 0.1); full = health_of(a, eid); a.attack(eid); time.sleep(0.8)
        hurt = health_of(a, eid); check(full and hurt < full, f"a sword hit leaves it at {hurt} of {full}")
        a.wait_until(lambda c: c.ents[eid]["y"] > 80, 30); check(spot(a, boss)[1] > 80, "it never takes off again")
        a.wait_until(lambda c: health_of(c, eid) > hurt, 20)
        healed = health_of(a, eid); check(healed > hurt, f"the crystals do not heal it: {hurt} then {healed}")
        crystal = a.mobs(51, "object")[0]; a.tp(crystal["x"] + 1.5, crystal["y"], crystal["z"], 0.3)
        a.attack(crystal["eid"]); a.wait_until(lambda c: len(c.mobs(51, "object")) < 10, 4)
        check(len(a.mobs(51, "object")) < 10, "a crystal survives a hit")
        return f"10 crystals, circles at {sum(round_)/len(round_):.0f} blocks, perches, health {full:.0f}->{hurt:.0f}->{healed:.0f}"


@proof("Ender Dragon")
def dragon_death():
    with arena() as w:
        a = w.a; boss = the_end(a); eid = boss["eid"]
        a.cmd("/gamemode 1", 0.2)
        a.wait_until(lambda c: math.hypot(c.ents[eid]["x"], c.ents[eid]["z"]) < 1 and c.ents[eid]["y"] < 68, 30)
        with a.lock: mark = len(a.events)
        check(kill(a, eid), f"the dragon survives: health {health_of(a, eid)}")
        for _ in range(40):       # the XP lies where it died: walk to the orbs left
            a.tp(3.5, 66, 3.5, 0.5)
            left = [e for e in list(a.ents.values()) if e.get("type") == "orb" and "gone" not in e]
            if not left: break
            a.tp(round(left[0]["x"], 2), round(left[0]["y"], 2), round(left[0]["z"], 2), 0.5)
        ring = [a.block(1, 62, 0)[0], a.block(-1, 62, 0)[0], a.block(0, 62, 1)[0]]
        check(ring == [119, 119, 119], f"no exit portal: {ring}")
        check(a.block(0, 67, 0)[0] == 122, f"no dragon egg: {a.block(0, 67, 0)}")
        with a.lock: levels = [data for pid, data in a.events[mark:] if pid == 0x1F]
        check(levels, "no experience for the kill")
        xp = [(dec_varint(d, 4)[0], dec_varint(d, dec_varint(d, 4)[1])[0]) for d in levels]  # level, total
        totals = [total for _, total in xp]
        check(totals == sorted(set(totals)) and totals[-1] == 12000,
              f"the total should only grow, to 12000 once: {totals}")
        level = xp[-1][0]
        check(not a.mobs(63), "a dragon is still there")
        return f"killed: exit portal, egg, 12000 XP from its orbs, level {level}"


def build_wither(a, x, z):
    a.fill((x, Y, z), (x, Y, z), 88)
    a.fill((x - 1, Y + 1, z), (x + 1, Y + 1, z), 88)
    a.give(36, 397, 3, 1); a.hold(0)
    for dx in (-1, 0, 1):
        a.use(x + dx, Y + 1, z, 1); time.sleep(0.2)


def summon_wither(a):
    a.tp(8.5, Y, 4.5); since = time.monotonic()
    build_wither(a, 8, 8)
    a.wait_until(lambda c: c.mobs(64, since=since), 5)
    found = a.mobs(64, since=since); check(found, "the soul sand and skulls make nothing")
    return found[0]


@proof("Wither (invocation, têtes explosives, étoile du Nether)")
def wither():
    with arena() as w:
        a = w.a; boss = summon_wither(a); eid = boss["eid"]
        check(a.block(8, Y, 8)[0] == 0 and a.block(8, Y + 1, 8)[0] == 0, "the structure stays")
        a.wait_until(lambda c: health_of(c, eid) is not None, 3)
        young = health_of(a, eid); check(young and young < 220, f"born at {young} health")
        a.give(*SWORD); a.hold(0); a.tp(round(spot(a, boss)[0] + 1.5, 2), Y, 8.5, 0.2); a.attack(eid); time.sleep(0.6)
        check("gone" not in a.ents[eid] and health_of(a, eid) >= young, "it can be hurt while charging")
        a.tp(8.5, Y, -6.5)
        a.wait_until(lambda c: health_of(c, eid) >= 299, 16)
        check(health_of(a, eid) >= 299, f"charged to {health_of(a, eid)} only")
        a.wait_until(lambda c: c.block(8, Y - 1, 8)[0] == 0, 4)
        check(a.block(8, Y - 1, 8)[0] == 0, "no blast at the end of the charge")
        a.fill((-6, FLOOR, -6), (22, FLOOR, 22), 49)
        since = time.monotonic(); a.cmd("/gamemode 0", 0.3); a.cmd("/heal Anna", 0.2)
        a.wait_until(lambda c: c.health < 20 or c.dead, 25); struck = a.health
        with a.lock:
            skulls = [o for o in a.ents.values() if o.get("type") == "object" and o.get("kind") == 66 and o.get("t", 0) >= since]
        a.cmd("/gamemode 1", 0.3)
        check(skulls, "no skull is fired"); check(struck < 20, "the skulls never hurt")
        if a.dead: a.respawn()                       # a dead player cannot strike
        check(kill(a, eid, 20), f"the wither survives: {health_of(a, eid)}")
        a.wait_until(lambda c: c.items(399) or any(s and s[0] == 399 for s in c.inv), 5)
        check(a.items(399) or any(s and s[0] == 399 for s in a.inv), "no nether star")
        return f"built, charged {young:.0f}->300, blast, {len(skulls)} skulls, dropped the nether star"


@proof("Barres de vie de boss")
def boss_bars():
    with arena() as w:
        a = w.a; boss = summon_wither(a); eid = boss["eid"]
        a.wait_until(lambda c: name_of(c, eid), 3)
        check(name_of(a, eid) == "Wither", f"wither bar named {name_of(a, eid)}")
        first = health_of(a, eid); time.sleep(3); later = health_of(a, eid)
        check(later > first, f"the bar does not fill: {first} {later}")
        a.tp(8.5, Y, -6.5); a.wait_until(lambda c: health_of(c, eid) >= 299, 16); full = health_of(a, eid)
        a.give(36, 276, 1, 0, [(16, 20)]); a.hold(0)
        e = a.ents[eid]; a.tp(round(e["x"] + 1.5, 2), round(e["y"], 2), round(e["z"], 2), 0.1); a.attack(eid)
        a.wait_until(lambda c: health_of(c, eid) < full, 3)
        hurt = health_of(a, eid); check(hurt < full, f"the bar stays at {hurt}")
        a.cmd("/kill @e[type=!Player]", 0.5)
        dragon = the_end(a); d = dragon["eid"]
        a.wait_until(lambda c: name_of(c, d), 5)
        check(name_of(a, d) == "Ender Dragon" and health_of(a, d) == 200, f"dragon bar {name_of(a, d)} {health_of(a, d)}")
        return f"wither bar {first:.0f}->{full:.0f}->{hurt:.0f}, dragon bar 200"


@proof("Gardien ancien (boss de monument)")
def elder():
    with arena() as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        a.fill((4, Y, 4), (14, Y + 3, 14), 9)
        a.tp(9.5, Y, 9.5); e = a.summon("ElderGuardian", 68); eid = e["eid"]
        a.wait_until(lambda c: c.ents[eid]["meta"].get(16) is not None, 5)
        check(a.ents[eid]["meta"].get(16, 0) & 4, f"not an elder: {a.ents[eid]['meta']}")
        with a.lock: mark = len(a.events)
        a.cmd("/gamemode 0", 0.3); a.wait_until(lambda c: 4 in c.effects and c.health < 20, 75)
        check(4 in a.effects and a.effects[4][0] == 2, f"no mining fatigue III: {a.effects}")
        check(any(reason == 10 for reason, _ in game_states(a, mark)), "no ghostly guardian appears")
        hurt = a.health; check(hurt < 20, "its beam never hurts")
        a.cmd("/gamemode 1", 0.3); a.cmd("/heal Anna", 0.2)
        a.give(36, 276, 1, 0, [(16, 20)]); a.hold(0)
        c = a.ents[eid]; a.tp(round(c["x"] + 1.5, 2), round(c["y"], 2), round(c["z"], 2), 0.2)
        for hits in range(1, 12):
            c = a.ents[eid]                # it swims away: follow it, within reach
            a.tp(round(c["x"] + 1.5, 2), round(c["y"], 2), round(c["z"], 2), 0.1)
            a.attack(eid); time.sleep(0.6)
            if "gone" in a.ents[eid]: break
        check("gone" in a.ents[eid] and hits >= 3, f"an elder guardian takes {hits} strong hits")
        a.wait_until(lambda c: c.items(), 4)
        got = sorted({o["meta"].get(10, (0,))[0] for o in a.items()})
        check(got, "no drops")
        return f"mining fatigue III, beam down to {hurt:.0f} health, {hits} hits to kill, drops {got}"


if __name__ == "__main__":
    main()
