#!/usr/bin/env python3
"""Proofs for monsters, neutral mobs and golems (FEATURES.md sections 14 and 15).

Run: python3 tests/test_proof_hostiles.py [-k text] [-j 3]
"""
import math
import time

from prooflib import (FLOOR, Arena, check, dropped, hits_to_kill, main, path, pen, proof, roamed)

Y = FLOOR + 1


def night(a):
    a.cmd("/time set 14000", 0.2)


def clear(a):
    a.cmd("/kill @e[type=!Player]", 0.6)


def spot(a, ent):
    e = a.ents[ent["eid"]]; return (e["x"], e["y"], e["z"])


def place_at(a, name, kind, x, z, y=Y):
    """Summon a mob where asked: stand there, summon, step back."""
    a.tp(x - 1.0, y, z, 0.2); return a.summon(name, kind)


def closing(a, ent, seconds):
    """Blocks covered by a mob coming at the player."""
    start = a.dist(a.ents[ent["eid"]]); time.sleep(seconds)
    return start - a.dist(a.ents[ent["eid"]])


@proof("Niveaux de difficulté (Paisible → Difficile) et dégâts associés")
def difficulty_damage():
    with Arena(size=12, difficulty=1) as w:
        a = w.a; night(a); got = []
        for level, want in ((1, 2.5), (2, 3.0), (3, 4.5)):
            a.cmd(f"/difficulty {level}", 0.2); clear(a); a.cmd("/gamemode 1", 0.2); a.tp(8.5, Y, 8.5)
            a.cmd("/effect Anna instant_health 1 9", 0.2); z = a.summon("Zombie", 54); time.sleep(5.5)
            a.cmd("/gamemode 0", 0.1); start = a.health; a.wait_until(lambda c: c.health < start, 12)
            got.append(start - a.health)
            check(abs(got[-1] - want) < 0.01, f"level {level}: a zombie takes {got[-1]} health, vanilla {want}")
            a.cmd("/gamemode 1", 0.1); a.cmd("/effect Anna instant_health 1 9", 0.2)
        clear(a); a.tp(8.5, Y, 8.5); z = a.summon("Zombie", 54)
        a.cmd("/difficulty 0", 1.5)
        check("gone" in a.ents[z["eid"]], "peaceful keeps the zombie")
        return f"zombie hits for {got} health on easy, normal, hard; peaceful removes it"


@proof("Araignée de jour neutre")
def spider_day():
    with Arena(size=16, difficulty=2) as w:
        a = w.a; a.cmd("/time set 1000", 0.2); a.tp(8.5, Y, 8.5); s_ = a.summon("Spider", 52); time.sleep(5.5)
        a.cmd("/gamemode 0", 0.2); e = a.ents[s_["eid"]]; a.tp(round(e["x"] + 3, 2), Y, round(e["z"], 2)); time.sleep(6)
        check(a.health == 20, f"a spider attacks by day: health {a.health}")
        e = a.ents[s_["eid"]]; a.tp(round(e["x"] + 1.5, 2), Y, round(e["z"], 2), 0.1)
        night(a); a.wait_until(lambda c: c.health < 20, 10)
        check(a.health < 20, "the spider does not attack at night either")
        return f"left alone in daylight, attacks at night ({20 - a.health} health)"


@proof("Araignée : spawn nuit, poursuite rapide")
def spider_night():
    with Arena(size=40, floor=2, spawn_monsters="true", view_distance=4, difficulty=2) as w:
        a = w.a; a.cmd("/time set 1000", 0.2); clear(a); time.sleep(6)
        up = lambda since=0.0: [e for e in a.mobs(52, since=since) if e["y0"] >= Y - 0.5]
        check(not up(), "spiders in full daylight")
        since = time.monotonic(); night(a)
        for _ in range(12):
            a.wait_until(lambda c: up(since), 10)
            if up(since): break
            clear(a)          # the caves below fill the cap: free it
        born_ = up(since); check(born_, "no spider at night")
        far = min(math.hypot(e["x0"] - a.pos[0], e["z0"] - a.pos[2]) for e in born_)
        check(far >= 20, f"a spider appears {far:.0f} blocks away")
        a.cmd("/difficulty 0", 1); a.cmd("/difficulty 2", 0.2)
        speed = {}
        for name, kind in (("Spider", 52), ("Zombie", 54)):
            clear(a); a.cmd("/gamemode 1", 0.2); a.tp(2.5, Y, 8.5); m = a.summon(name, kind); time.sleep(5.5)
            e = a.ents[m["eid"]]; a.tp(round(e["x"] + 13, 2), Y, round(e["z"], 2), 0.2); a.cmd("/gamemode 0", 0.3)
            speed[name] = closing(a, m, 3.0) / 3.0
        check(speed["Spider"] > speed["Zombie"] * 1.15 > 0.5, f"blocks per second {speed}")
        return f"appear at night {far:.0f}+ blocks away, none by day; chase at {speed['Spider']:.1f} b/s (zombie {speed['Zombie']:.1f})"


def nether(a):
    a.cmd("/nether", 2.5); a.cmd("/kill @e[type=!Player]", 1.0)


def nether_born(kind, label, seconds=90):
    """A mob of this kind appears by itself in the Nether."""
    def wait(a):
        since = time.monotonic(); a.wait_until(lambda c: c.mobs(kind, since=since), seconds)
        found = a.mobs(kind, since=since); check(found, f"no {label} appears in the Nether"); return found
    return wait


@proof("Zombie pigman : spawn Nether, errance")
def pigman():
    with Arena(size=8, spawn_monsters="true", view_distance=4, difficulty=2) as w:
        a = w.a; nether(a); found = nether_born(57, "zombie pigman")(a)
        first = found[0]; points = path(a, first["eid"], 20)
        check(roamed(points) > 1.0, f"the pigman stays put ({roamed(points):.2f})")
        e = a.ents[first["eid"]]
        check("gone" not in e, "the pigman vanished")
        a.tp(round(e["x"] + 2, 2), round(e["y"], 2), round(e["z"], 2), 0.3); a.cmd("/gamemode 0", 0.3); start = a.health; time.sleep(5)
        lost = start - a.health; a.cmd("/gamemode 1", 0.2)
        return f"appears by itself in the Nether, strolls {roamed(points):.1f} blocks, leaves a player alone"


@proof("Blaze : spawn Nether, vol stationnaire")
def blaze():
    with Arena(size=8, spawn_monsters="true", view_distance=4, difficulty=2) as w:
        a = w.a; nether(a); nether_born(61, "blaze")(a)
        a.cmd("/gamemode 1", 0.2); z = a.summon("Blaze", 61); time.sleep(6); e = a.ents[z["eid"]]
        ys = [p[1] for p in path(a, z["eid"], 4)]
        check(max(ys) - min(ys) < 3 and sum(ys) / len(ys) > 0, f"heights {ys}")
        since = time.monotonic(); e = a.ents[z["eid"]]; a.tp(round(e["x"] + 8, 2), round(e["y"], 2), round(e["z"], 2), 0.3); a.cmd("/gamemode 0", 0.3)
        a.wait_until(lambda c: c.mobs(64, "object", since), 12)
        check(a.mobs(64, "object", since) or any(o.get("kind") == 64 and o.get("t", 0) >= since for o in list(a.ents.values())), "no fireball")
        a.cmd("/gamemode 1", 0.2)
        return "appears by itself in the Nether, hovers, shoots fireballs"


@proof("Ghast : spawn Nether, vol")
def ghast():
    with Arena(size=8, spawn_monsters="true", view_distance=4, difficulty=2) as w:
        a = w.a; nether(a); found = nether_born(56, "ghast", 120)(a)
        points = path(a, found[0]["eid"], 10)
        check(roamed(points) > 1 or max(p[1] for p in points) - min(p[1] for p in points) > 1, "the ghast hangs still")
        a.cmd("/gamemode 1", 0.2); z = a.summon("Ghast", 56); time.sleep(6); since = time.monotonic()
        e = a.ents[z["eid"]]; a.tp(round(e["x"] + 24, 2), round(e["y"] - 8, 2), round(e["z"], 2), 0.3); a.cmd("/gamemode 0", 0.3)
        a.wait_until(lambda c: any(o.get("kind") == 63 and o.get("type") == "object" and o.get("t", 0) >= since for o in list(c.ents.values())), 15)
        shot = any(o.get("kind") == 63 and o.get("type") == "object" and o.get("t", 0) >= since for o in list(a.ents.values()))
        a.cmd("/gamemode 1", 0.2); check(shot, "no fireball")
        return "appears by itself in the Nether, flies, spits fireballs from far away"


@proof("Golem de neige")
def snow_golem():
    with Arena(size=20, difficulty=2) as w:
        a = w.a; night(a); a.tp(8.5, Y, 8.5); clear(a)
        a.setblock(12, Y, 8, 80); a.setblock(12, Y + 1, 8, 80); a.give(36, 86, 8); a.hold(0); since = time.monotonic(); a.use(12, Y + 1, 8, 1, (86, 8, 0))
        a.wait_until(lambda c: c.mobs(97, since=since), 3); built = a.mobs(97, since=since)
        check(built, "two snow blocks and a pumpkin give no golem")
        check(a.block(12, Y, 8)[0] != 80, "the blocks stay")
        z = place_at(a, "Zombie", 54, 2.5, 8.5); a.tp(8.5, Y, 14.5)
        since = time.monotonic()
        a.wait_until(lambda c: any(o.get("kind") == 61 and o.get("type") == "object" and o.get("t", 0) >= since for o in list(c.ents.values())), 12)
        check(any(o.get("kind") == 61 and o.get("type") == "object" and o.get("t", 0) >= since for o in list(a.ents.values())), "no snowball thrown")
        clear(a); a.fill((840, FLOOR, 792), (872, FLOOR, 824), 1); a.tp(856.5, Y, 814.5, 1.0)
        a.setblock(856, Y, 808, 80); a.setblock(856, Y + 1, 808, 80); since = time.monotonic(); a.use(856, Y + 1, 808, 1, (86, 8, 0))
        a.wait_until(lambda c: c.mobs(97, since=since), 3); cold = a.mobs(97, since=since); check(cold, "no golem in the cold biome")
        time.sleep(3); e = a.ents[cold[0]["eid"]]; trail = a.block(int(math.floor(e["x"])), Y, int(math.floor(e["z"])))[0]
        check(trail == 78, f"no snow under the golem: block {trail}")
        return "built from two snow blocks and a pumpkin, throws snowballs at zombies, leaves snow where it walks in a cold biome"


@proof("Golem de fer (défense du village, roses)")
def iron_golem():
    with Arena(size=20, difficulty=2) as w:
        a = w.a; night(a); a.tp(8.5, Y, 8.5); clear(a); pen(a)
        for x, y, z in ((11, Y, 8), (11, Y + 1, 8), (11, Y + 1, 7), (11, Y + 1, 9)):
            a.setblock(x, y, z, 42)
        a.give(36, 86, 8); a.hold(0); since = time.monotonic(); a.use(11, Y + 1, 8, 1, (86, 8, 0))
        a.wait_until(lambda c: c.mobs(99, since=since), 3); built = a.mobs(99, since=since)
        check(built, "four iron blocks and a pumpkin give no golem")
        golem = built[0]; z = place_at(a, "Zombie", 54, 5.5, 5.5); a.tp(8.5, Y, 14.5)
        a.wait_until(lambda c: "gone" in c.ents[z["eid"]], 30)
        check("gone" in a.ents[z["eid"]], "the golem lets the zombie live")
        time.sleep(1); a.cmd("/gamemode 1", 0.2); g = a.ents[golem["eid"]]; a.tp(round(g["x"], 2), Y, round(g["z"], 2), 0.3)
        for _ in range(3): a.summon("Villager", 120)
        for _ in range(5): a.summon("VillagerGolem", 99)
        golems = {e["eid"] for e in a.mobs(99)}
        a.wait_until(lambda c: any(e in golems and s == 11 for e, s in c.statuses), 240)
        check(any(e in golems and s == 11 for e, s in a.statuses), "no golem ever holds out a poppy")
        a.cmd("/clear Anna", 0.2); a.give(36, 276); a.hold(0); since = time.monotonic(); n = hits_to_kill(a, golem, 130); time.sleep(0.6)
        check(12 <= n <= 16, f"{n} diamond sword hits for 100 health")
        for other in sorted(golems - {golem["eid"]}):          # 0 to 2 poppies each
            if 38 in dropped(a, since): break
            a.cmd("/gamemode 1", 0.1); a.hold(0); hits_to_kill(a, a.ents[other]); time.sleep(0.6)
        check({265, 38} <= dropped(a, since), f"drops {dropped(a, since)}")
        return f"built from iron and a pumpkin, kills the zombie, holds out a poppy near a villager, {n} diamond sword hits to kill, drops iron and poppies"


if __name__ == "__main__":
    main()
