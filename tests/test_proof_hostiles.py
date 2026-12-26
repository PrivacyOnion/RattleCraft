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
        # The cap refills within a second: many short draws, not a few long ones.
        for _ in range(40):
            a.wait_until(lambda c: up(since), 3)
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
    a.cmd("/nether", 2.5)
    # /nether arrive dans le portail fixe : s'en ecarter sur une plate-forme.
    a.fill((13, 50, 13), (21, 50, 21), 87); a.fill((13, 51, 13), (21, 54, 21), 0); a.tp(17.5, 51, 17.5, 1.0)
    a.cmd("/kill @e[type=!Player]", 1.0)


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
        time.sleep(4); since = {e["eid"]: spot(a, e) for e in a.mobs(57)}; time.sleep(20)
        walked = {eid: math.hypot(a.ents[eid]["x"] - p[0], a.ents[eid]["z"] - p[2]) for eid, p in since.items() if "gone" not in a.ents[eid]}
        check(walked, "every pigman vanished")
        best = max(walked, key=walked.get); check(walked[best] > 1.0, f"pigmen stay put ({walked[best]:.2f})")
        a.cmd("/gamerule doMobSpawning false", 0.2); a.cmd("/gamemode 1", 0.2); a.tp(17.5, 51, 17.5, 0.3); clear(a)
        for y in (51, 52):                            # nothing strolls into the lava
            a.fill((13, y, 13), (21, y, 13), 87); a.fill((13, y, 21), (21, y, 21), 87)
            a.fill((13, y, 13), (13, y, 21), 87); a.fill((21, y, 13), (21, y, 21), 87)
        z = a.summon("PigZombie", 57); time.sleep(5.5); e = a.ents[z["eid"]]
        beside = lambda e, d: (round(e["x"] - d if e["x"] > 17 else e["x"] + d, 2), 51, round(e["z"], 2))
        a.tp(*beside(e, 2), 0.3); a.cmd("/gamemode 0", 0.3); a.cmd("/heal Anna", 0.3)
        a.cmd("/difficulty 2", 0.2); time.sleep(5); calm = a.health; a.cmd("/gamemode 1", 0.2)
        check(calm == 20, f"a pigman attacks unprovoked: health {calm}")
        a.give(36, 268); a.hold(0); e = a.ents[z["eid"]]; a.tp(*beside(e, 1.5), 0.2)
        a.attack(z["eid"]); a.cmd("/gamemode 0", 0.2); a.wait_until(lambda c: c.health < 20, 8); angry = a.health; a.cmd("/gamemode 1", 0.2)
        check(angry < 20, "a struck pigman does not retaliate")
        return f"appears by itself in the Nether, strolls {walked[best]:.1f} blocks, neutral until struck"


@proof("Blaze : spawn Nether, vol stationnaire")
def blaze():
    with Arena(size=8, spawn_monsters="true", view_distance=4, difficulty=2) as w:
        a = w.a; nether(a)
        # On the fortress bridge at x = 128.
        a.fill((127, 53, 98), (129, 56, 102), 0); a.tp(128.5, 53, 100.5, 3.0); a.cmd("/kill @e[type=!Player]", 1.0)
        since = time.monotonic(); a.wait_until(lambda c: c.mobs(61, since=since), 90)
        born_ = a.mobs(61, since=since); check(born_, "no blaze appears on the fortress")
        e = born_[0]; check(abs(e["x0"] - 128.5) < 2 or abs(e["z0"] - 128.5) < 2, f"born off the fortress at {e['x0']}, {e['z0']}")
        time.sleep(3); ys = [p[1] for p in path(a, e["eid"], 4)]
        check(ys and max(ys) - min(ys) < 3 and min(ys) > 53.5, f"heights {ys}")
        since = time.monotonic(); e = a.ents[e["eid"]]; a.cmd("/gamemode 0", 0.3)
        a.wait_until(lambda c: any(o.get("kind") == 64 and o.get("type") == "object" and o.get("t", 0) >= since for o in list(c.ents.values())), 40)
        shot = any(o.get("kind") == 64 and o.get("type") == "object" and o.get("t", 0) >= since for o in list(a.ents.values()))
        a.cmd("/gamemode 1", 0.2); check(shot, f"no fireball: health {a.health}, blaze {spot(a, e)}, player {a.pos}")
        return f"born on the fortress bridge only, hovers {min(ys) - 53:.1f} blocks above it, shoots fireballs"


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
        clear(a); a.fill((-616, FLOOR, 2680), (-584, FLOOR, 2712), 1); a.tp(-599.5, Y, 2702.5, 1.0)
        a.setblock(-600, Y, 2696, 80); a.setblock(-600, Y + 1, 2696, 80); since = time.monotonic(); a.use(-600, Y + 1, 2696, 1, (86, 8, 0))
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


def meta(a, ent, index):
    return a.ents[ent["eid"]]["meta"].get(index, 0)


def flat(a, one, two):
    return math.hypot(a.ents[one["eid"]]["x"] - two[0], a.ents[one["eid"]]["z"] - two[1])


def objects(a, kind, since):
    with a.lock:
        return [o for o in a.ents.values() if o.get("type") == "object" and o.get("kind") == kind and o.get("t", 0) >= since]


@proof("Enderman (téléportation, vol de blocs, regard)")
def enderman():
    with Arena(size=30, difficulty=2) as w:
        a = w.a; night(a); a.tp(8.5, Y, 8.5); clear(a)
        a.tp(-14.5, Y, -14.5)
        for x in range(2, 15, 2):
            for z in range(2, 15, 2): a.setblock(x, Y, z, 46)          # things to pick up
        a.tp(8.5, Y, 9.5)
        eds = [a.summon("Enderman", 58) for _ in range(20)]
        a.cmd("/kill @e[type=Item]", 0.1)
        a.wait_until(lambda c: any(meta(c, e, 16) == 46 for e in eds), 40)
        time.sleep(20)                                # several thieves
        thief = [e for e in eds if meta(a, e, 16) == 46]
        check(thief, "no enderman picks a block up")
        a.wait_until(lambda c: any(meta(c, e, 16) == 0 for e in thief), 180)
        check(any(meta(a, e, 16) == 0 for e in thief), "the carried block is never put down")
        clear(a); a.tp(8.5, Y, 8.5); e = a.summon("Enderman", 58); time.sleep(5.5)
        a.cmd("/gamemode 1", 0.1); a.give(36, 261); a.give(9, 262, 16); a.hold(0); a.survive(); jump = 0.0
        for _ in range(12):
            here = spot(a, e); a.tp(round(here[0] + 2.2, 2), Y, round(here[2], 2), 0.3)
            a.use(item=(261, 1, 0, b"")); time.sleep(1.2); here = spot(a, e); a.look_at(here[0], here[1] + 1.4, here[2])
            a.release(); time.sleep(0.8)
            now = spot(a, e); jump = math.hypot(now[0] - here[0], now[2] - here[2])
            if jump > 4: break
        check(jump > 4, f"an arrow at an enderman moves it only {jump:.1f} (enderman at {spot(a, e)}, "
              f"me at {a.pos}, {a.count(262)} arrows, gone: {'gone' in a.ents[e['eid']]})")
        clear(a); a.cmd("/gamemode 1", 0.1); a.look(0, -30); a.tp(2.5, Y, 8.5); e = a.summon("Enderman", 58); time.sleep(5.5)
        a.cmd("/gamemode 0", 0.3); a.cmd("/heal Anna", 0.3); spot_ = spot(a, e); a.tp(round(spot_[0] + 10, 2), Y, round(spot_[2], 2), 0.3)
        a.look(0, -30); time.sleep(3); check(a.health == 20, "it attacks a player who is not looking at it")
        here = spot(a, e); since = time.monotonic(); a.look_at(here[0], here[1] + 2.55, here[2]); time.sleep(0.4)
        a.wait_until(lambda c: c.health < 20, 12)
        check(a.health < 20, "staring at its head does nothing")
        a.cmd("/gamemode 1", 0.1)
        return f"picks a block up and sets it down, teleports {jump:.0f} blocks away from an arrow, attacks only once stared at"


@proof("Silverfish, endermite (1.8)")
def small_pests():
    with Arena(size=30, difficulty=2) as w:
        a = w.a; night(a); a.tp(8.5, Y, 8.5); clear(a)
        a.setblock(10, Y, 8, 97); since = time.monotonic(); a.survive(); a.put(36, (0, 0, 0, b"")); a.hold(0)
        a.look_at(10.5, Y + 0.5, 8.5); a.mine((10, Y, 8), 4.0); time.sleep(0.8)
        check(a.block(10, Y, 8)[0] == 0, "the infested block does not break")
        fish = a.mobs(60, since=since); check(fish, "no silverfish comes out")
        a.wait_until(lambda c: c.health < 20, 12); check(a.health < 20, "the silverfish does not bite")
        a.cmd("/gamemode 1", 0.2); clear(a); since = time.monotonic(); n = 0
        a.give(36, 368, 64); a.hold(0)
        while not a.mobs(67, since=since) and n < 80:
            a.look(0, 60); a.use(item=(368, 64, 0)); n += 1; time.sleep(0.4)
        check(a.mobs(67, since=since), f"no endermite after {n} pearls")
        return f"silverfish leaves a broken infested block and bites; an endermite came after {n} ender pearls (vanilla 5 %)"


@proof("Sorcière (potions)")
def witch():
    with Arena(size=20, difficulty=2) as w:
        a = w.a; night(a); a.tp(8.5, Y, 8.5); clear(a)
        z = a.summon("Witch", 66); time.sleep(5.5); e = a.ents[z["eid"]]
        since = time.monotonic(); a.tp(round(e["x"] + 8, 2), Y, round(e["z"], 2), 0.3); a.cmd("/gamemode 0", 0.3)
        a.wait_until(lambda c: objects(c, 73, since) and c.effects, 20)
        check(objects(a, 73, since), "no potion thrown")
        check(a.effects, "the potion gives no effect")
        got = sorted(a.effects); a.cmd("/gamemode 1", 0.1)
        return f"throws splash potions that give effects {got}"


@proof("Gardien / gardien ancien (1.8, monument)")
def guardian():
    with Arena(size=20, difficulty=2) as w:
        a = w.a; night(a); a.tp(8.5, Y, 8.5); clear(a)
        a.fill((-6, Y, -6), (22, Y + 3, 22), 1); a.fill((-5, Y, -5), (21, Y + 3, 21), 9)
        a.tp(2.5, Y, 8.5); z = a.summon("Guardian", 68); time.sleep(5.5); e = a.ents[z["eid"]]
        since = time.monotonic(); a.tp(round(e["x"] + 7, 2), Y, round(e["z"], 2), 0.3); a.cmd("/gamemode 0", 0.3)
        a.wait_until(lambda c: c.health < 20, 20)
        check(a.health < 20 and a.heard("mob.guardian", since), f"no beam: health {a.health}")
        beam = 20 - a.health; a.cmd("/gamemode 1", 0.2); a.cmd("/effect Anna instant_health 1 9", 0.2); clear(a)
        a.tp(2.5, Y, 8.5); elder = a.summon("ElderGuardian", 68); check(meta(a, elder, 16) & 4, f"no elder flag: {meta(a, elder, 16)}")
        a.wait_until(lambda c: 4 in c.effects, 75); check(4 in a.effects, "no mining fatigue")
        since = time.monotonic(); a.give(36, 276, 1, 0, [(16, 10)]); a.hold(0); a.cmd("/clear Bob", 0.1)
        hits_to_kill(a, elder); time.sleep(0.6); got = dropped(a, since)
        check(409 in got or 19 in got, f"drops {got}")
        return f"guardian beam takes {beam} health; the elder gives mining fatigue and drops prismarine or a sponge"


@proof("Zombie villageois, bébé zombie, variantes")
def zombie_variants():
    with Arena(size=20, difficulty=2) as w:
        a = w.a; night(a); a.tp(8.5, Y, 8.5); clear(a)
        plain = a.summon("Zombie", 54); a.chat("/summon Zombie ~3 ~ ~ {IsBaby:1}"); time.sleep(0.6)
        a.chat("/summon Zombie ~-3 ~ ~ {IsVillager:1}"); time.sleep(0.6)
        zs = a.mobs(54); baby = [e for e in zs if meta(a, e, 12) == 1]; village = [e for e in zs if meta(a, e, 13) == 1]
        check(len(baby) == 1 and len(village) == 1 and meta(a, plain, 12) == 0 and meta(a, plain, 13) == 0,
              f"flags {[(meta(a, e, 12), meta(a, e, 13)) for e in zs]}")
        speed = {}
        for name, tag in (("adult", ""), ("baby", " {IsBaby:1}")):
            clear(a); a.cmd("/gamemode 1", 0.2); a.tp(-6.5, Y, 8.5); a.chat(f"/summon Zombie ~1 ~ ~{tag}"); time.sleep(5.5)
            z = a.mobs(54)[0]; e = a.ents[z["eid"]]; a.tp(round(e["x"] + 13, 2), Y, round(e["z"], 2), 0.2); a.cmd("/gamemode 0", 0.3)
            speed[name] = closing(a, z, 3.0) / 3.0
        check(speed["baby"] > speed["adult"] * 1.25, f"blocks per second {speed}")
        return f"baby (flag 12) and villager (flag 13) zombies; the baby runs {speed['baby']:.1f} b/s against {speed['adult']:.1f}"


@proof("Spawners de donjon/forteresse")
def spawner():
    with Arena(size=30, spawn_monsters="true", difficulty=2) as w:
        a = w.a; a.cmd("/time set 1000", 0.2); a.cmd("/gamerule doMobSpawning false", 0.2); a.tp(8.5, Y, 8.5); clear(a)
        since = time.monotonic(); a.setblock(12, Y, 8, 52)
        up = lambda c: [e for e in c.mobs(54, since=since) if e["y0"] >= Y - 0.5]
        a.wait_until(up, 45); born_ = up(a); check(born_, "the spawner does nothing")
        near = max(math.hypot(e["x0"] - 12.5, e["z0"] - 8.5) for e in born_)
        check(near <= 6, f"a zombie appears {near:.1f} blocks from the spawner")
        a.setblock(12, Y, 8, 0); clear(a); since = time.monotonic(); time.sleep(22)
        check(not up(a), "it goes on after the spawner is gone")
        return f"a placed spawner brings zombies out within {near:.1f} blocks, and stops once broken"


@proof("Pathfinding vanilla (contournement d'obstacles)")
def pathfinding():
    with Arena(size=24, difficulty=2) as w:
        a = w.a; night(a); a.tp(8.5, Y, 8.5); clear(a)
        a.fill((8, Y, -2), (8, Y + 2, 14), 1); a.fill((2, Y, 14), (8, Y + 2, 14), 1); a.fill((2, Y, -2), (8, Y + 2, -2), 1)
        a.tp(4.5, Y, 6.5); z = a.summon("Zombie", 54); time.sleep(5.5)
        a.cmd("/gamemode 0", 0.2); a.tp(12.5, Y, 6.5, 0.2)
        a.wait_until(lambda c: c.health < 20, 40)
        check(a.health < 20, f"the zombie stays behind the wall, at {spot(a, z)}")
        return "a zombie walks out of a U-shaped wall and round it to reach the player"


@proof("Drops rares et XP des mobs")
def drops_and_xp():
    with Arena(size=16, difficulty=2) as w:
        a = w.a; night(a); a.tp(8.5, Y, 8.5); clear(a); a.give(36, 276, 1, 0, [(16, 30), (21, 3)]); a.hold(0)
        rare, common, orbs, kills = set(), set(), [], 0
        since = time.monotonic()
        while not rare and kills < 150:
            z = a.summon("Zombie", 54); at = spot(a, z); a.tp(round(at[0] + 1.2, 2), Y, round(at[2], 2), 0.1)
            a.attack(z["eid"]); a.wait_until(lambda c: "gone" in c.ents[z["eid"]], 1.5); time.sleep(0.15)
            kills += "gone" in a.ents[z["eid"]]
            got = dropped(a, since); rare |= got & {265, 391, 392}; common |= got & {367}
            orbs = [o["xp"] for o in list(a.ents.values()) if o.get("type") == "orb" and o.get("t", 0) >= since]
        check(367 in common, "no rotten flesh")
        check(rare, f"no rare drop in {kills} kills")
        check(sum(orbs) >= 5 * min(kills, 3), f"experience orbs {orbs[:6]}")
        return f"rotten flesh, experience orbs, and a rare drop {sorted(rare)} after {kills} zombies"


if __name__ == "__main__":
    main()
