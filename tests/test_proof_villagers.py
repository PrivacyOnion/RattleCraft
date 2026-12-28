#!/usr/bin/env python3
"""Live proofs of villagers: professions and doors, reputation, siege, cure."""
import math
import time

from prooflib import (FLOOR, Arena, check, main, pen, proof)

Y = FLOOR + 1


def arena(**props):
    props.setdefault("difficulty", 2)
    return Arena(size=24, spawn_monsters="true", view_distance=4, **props)


def where(a, e):
    cur = a.ents[e["eid"]]
    return (cur["x"], cur["y"], cur["z"])


def flag(a, e, index, default=0):
    return a.ents.get(e["eid"], {}).get("meta", {}).get(index, default)


def offers(a, eid):
    there = a.ents[eid]                      # it wanders: stand beside it, within reach
    a.tp(round(there["x"] + 1.5, 2), there["y"], round(there["z"], 2), 0.2)
    with a.lock:
        mark = len(a.events)
    a.interact(eid)
    a.wait_until(lambda c: any(pid == 0x3F and b"MC|TrList" in data for pid, data in c.events[mark:]), 3)
    with a.lock:
        got = [data[data.index(b"MC|TrList") + 13:] for pid, data in a.events[mark:]
               if pid == 0x3F and b"MC|TrList" in data]
    a.close_window()
    return got[0] if got else b""


def house(a):
    """A 5x5 hut whose only door faces east."""
    for y in (Y, Y + 1):
        a.fill((6, y, 6), (10, y, 6), 5); a.fill((6, y, 10), (10, y, 10), 5)
        a.fill((6, y, 6), (6, y, 10), 5); a.fill((10, y, 6), (10, y, 10), 5)
    a.setblock(10, Y, 8, 64, 2); a.setblock(10, Y + 1, 8, 64, 8)


@proof("Villageois (professions, robes, IA, portes)")
def villagers():
    with arena() as w:
        a = w.a; a.tp(16.5, Y, 16.5)
        folk = [a.summon("Villager", 120) for _ in range(14)]
        time.sleep(1.0)
        robes = {}
        for v in folk:
            robes.setdefault(flag(a, v, 16, -1), v)
        check(len(robes) >= 3 and set(robes) <= set(range(6)), f"robes {sorted(robes)}")
        lists = {offers(a, v["eid"]) for v in robes.values()}
        check(len(lists - {b""}) >= 2, "every profession sells the same things")
        a.cmd("/kill @e[type=!Player]", 0.5)
        # A zombie makes a villager run, even when another one far off came first.
        a.fill((28, Y - 12, 28), (30, Y - 12, 30), 1); a.tp(8.5, Y, 8.5)
        a.summon("Zombie 29.5 %d 29.5" % (Y - 11), 54)
        v = a.summon("Villager", 120); time.sleep(5.5)
        a.tp(where(a, v)[0] + 3, Y, where(a, v)[2], 0.2); z = a.summon("Zombie", 54); a.tp(-2.5, Y, -2.5)
        # The zombie gives chase: measure from where it first stood.
        danger = where(a, z); first = math.dist(where(a, v), danger)
        a.wait_until(lambda c: math.dist(where(c, v), danger) > first + 4, 20)
        later = math.dist(where(a, v), danger)
        check(later > first + 4, f"does not flee: {first:.1f} then {later:.1f} blocks from where the zombie stood")
        a.cmd("/kill @e[type=!Player]", 0.5)
        # At night it walks home through the door and shuts it. No night spawns:
        # a zombie on the platform would send it running instead.
        a.cmd("/gamerule doMobSpawning false", 0.2)
        a.cmd("/time set 14000", 0.2); house(a)
        a.tp(2.5, Y, 2.5); v = a.summon("Villager 8.5 %d 8.5" % Y, 120); time.sleep(5.5)
        a.cmd("/tp @e[type=Villager] 13.5 %d 8.5" % Y, 0.3)
        a.wait_until(lambda c: c.block(10, Y, 8)[1] & 4, 30)
        check(a.block(10, Y, 8)[1] & 4, f"the door stays shut, villager at {where(a, v)} zombies {[where(a, m) for m in a.mobs(54)]}")
        a.wait_until(lambda c: where(c, v)[0] < 9.5, 20)
        check(where(a, v)[0] < 9.5, f"never comes in: {where(a, v)}")
        a.wait_until(lambda c: not c.block(10, Y, 8)[1] & 4, 20)
        check(not a.block(10, Y, 8)[1] & 4, "the door is left open")
        return f"{len(robes)} professions with their own trades, flees zombies, opens and shuts its door at night"


@proof("Réputation, golem de fer de village")
def reputation():
    with arena() as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        first, second = a.summon("Villager", 120), a.summon("Villager", 120)
        time.sleep(5.5); a.tp(14.5, Y, 8.5); golem = a.summon("VillagerGolem", 99); time.sleep(1)
        a.cmd("/gamemode 0", 0.3); a.cmd("/heal Anna", 0.2); time.sleep(4)
        check(a.health == 20, f"the golem attacks a stranger: {a.health}")
        a.cmd("/gamemode 1", 0.3)
        for hit in range(18):
            v = (first, second)[hit % 2]
            if "gone" in a.ents[v["eid"]]:
                continue
            a.tp(round(where(a, v)[0] + 1.0, 2), Y, round(where(a, v)[2], 2), 0.05)
            a.attack(v["eid"]); time.sleep(0.4)
        a.tp(round(where(a, golem)[0] + 5, 2), Y, round(where(a, golem)[2], 2), 0.3)
        a.cmd("/gamemode 0", 0.3); a.cmd("/heal Anna", 0.2)
        a.wait_until(lambda c: c.health < 20, 15); hurt = a.health
        a.cmd("/gamemode 1", 0.2)
        check(hurt < 20, "beating villagers leaves the golem calm")
        return f"golem ignores a stranger, attacks after the villagers are beaten (health {hurt:.0f})"


@proof("Siège zombie")
def siege():
    with arena() as w:
        a = w.a; a.cmd("/time set 1000", 0.2)
        # Ten doors: street side open to the sky, house side roofed.
        for y in (Y, Y + 1):
            a.fill((-2, y, 2), (18, y, 2), 5)
        a.fill((-2, Y + 2, 2), (18, Y + 2, 7), 5)
        for x in range(-1, 19, 2):
            a.setblock(x, Y, 2, 64, 1); a.setblock(x, Y + 1, 2, 64, 8)
        a.tp(8.5, Y, 12.5)
        for _ in range(21):
            a.summon("Villager", 120)
        a.cmd("/time set 18000", 0.2); time.sleep(1.5)
        a.cmd("/time set 1000", 0.2); time.sleep(1.5)
        since = time.monotonic(); nights = 0
        said = len(a.chats)          # a siege may have started before the count
        for nights in range(1, 90):
            a.cmd("/time set 18000", 0.1); time.sleep(1.2)
            if any("Siege zombie" in c for c in a.chats[said:]):
                break
            a.cmd("/time set 1000", 0.1); time.sleep(1.2)
        doors = sum(a.block(x, Y, 2)[0] == 64 for x in range(-1, 19, 2))
        check(any("Siege zombie" in c for c in a.chats[said:]),          # needs 10 doors and 20 villagers
              f"no siege in {nights} nights ({doors} doors, {len(a.mobs(120))} villagers)")
        a.wait_until(lambda c: len(c.mobs(54, since=since)) >= 20, 5)
        horde = a.mobs(54, since=since)
        check(len(horde) >= 20, f"only {len(horde)} zombies")
        return f"night {nights}: {len(horde)} zombies besiege 21 villagers behind ten doors"


@proof("Le recul d'un coup ne fait pas traverser les murs")
def shoved():
    with arena() as w:
        a = w.a; a.cmd("/gamerule doMobSpawning false", 0.2); a.cmd("/kill @e[type=!Player]", 0.5)
        pen(a, 7, 6, 13, 11, h=3); a.tp(11.5, Y, 8.5)
        golem = a.summon("IronGolem 8.4 %d 8.5" % Y, 99); eid = golem["eid"]; time.sleep(0.5)
        a.give(36, 276, 1, 0, [(19, 2)]); a.hold(0)          # a sword with Knockback II
        lowest, highest = 99.0, 0.0
        for _ in range(12):
            x, _, z = where(a, golem); a.tp(round(x + 2.0, 2), Y, round(z, 2), 0.1)
            a.look(0, 0); a.attack(eid); time.sleep(0.6)      # facing south: blows push to +z
            x, _, z = where(a, golem); lowest, highest = min(lowest, x), max(highest, z)
            print("DBG", (x, z), where(a, golem), a.pos, flush=True)
        hits = sum(1 for t in a.anims if t == (eid, 1))
        check(hits >= 8, f"only {hits} blows landed")
        check(highest < 11.0, f"knocked into the wall: z={highest:.2f}, the wall starts at 11.0")
        check(lowest >= 8.0, f"walked into the wall: x={lowest:.2f}, the wall ends at 8.0")
        return f"{hits} blows towards a wall, it stays inside: x>={lowest:.2f}, z<={highest:.2f}"


@proof("Villageois zombie et guérison")
def cure():
    with arena(difficulty=3) as w:
        a = w.a; a.cmd("/gamerule doMobSpawning false", 0.2); a.cmd("/time set 18000", 0.2)
        a.cmd("/kill @e[type=!Player]", 0.5)   # no stray zombie from the night
        # One block of room: a villager runs from a zombie and would get away.
        pen(a, 7, 7, 9, 9, 3); time.sleep(0.3)
        a.tp(8.5, Y, 8.5); victim = a.summon("Villager 8.5 %d 8.5" % Y, 120); time.sleep(0.3)
        since = time.monotonic(); zombie = a.summon("Zombie 8.5 %d 8.5" % Y, 54); a.tp(-8.5, Y, -8.5)
        a.wait_until(lambda c: "gone" in c.ents[victim["eid"]], 60)
        check("gone" in a.ents[victim["eid"]], f"the zombie never kills: {where(a, victim)} {where(a, zombie)}")
        turned = lambda c: [m for m in c.mobs(54, since=since) if m["meta"].get(13) == 1]
        a.wait_until(turned, 5); found = turned(a); check(found, "the victim does not rise as a zombie villager")
        sick = found[0]
        a.fill((7, Y, 7), (9, Y + 2, 9), 0); time.sleep(0.3)
        # Keep it on the platform: far below, it would despawn during the cure.
        x, z = int(math.floor(where(a, sick)[0])), int(math.floor(where(a, sick)[2]))
        pen(a, x - 3, z - 3, x + 3, z + 3, 3); time.sleep(0.3)
        here = where(a, sick); a.tp(round(here[0] + 2, 2), Y, round(here[2], 2), 0.3)
        a.give(36, 322, 2, 0); a.hold(0); a.interact(sick["eid"]); time.sleep(0.4)
        check((sick["eid"], 16) not in a.statuses, "a healthy zombie takes the apple as a cure")
        a.give(37, 373, 1, 16424); a.hold(1)
        here = where(a, sick); a.tp(round(here[0] + 1.5, 2), Y, round(here[2], 2), 0.2); a.look(90, 60)
        a.use(item=(373, 1, 16424, b"")); time.sleep(0.8)
        a.hold(0); here = where(a, sick); a.tp(round(here[0] + 1.5, 2), Y, round(here[2], 2), 0.2)
        a.cmd("/time set 14000", 0.2)   # the cure can last past sunrise, which burns zombies
        a.interact(sick["eid"]); a.wait_until(lambda c: (sick["eid"], 16) in c.statuses, 3)
        check((sick["eid"], 16) in a.statuses, "the weakened zombie villager refuses the golden apple")
        since = time.monotonic()
        a.wait_until(lambda c: "gone" in c.ents[sick["eid"]] and c.mobs(120, since=since), 360)
        cured_after = time.monotonic() - since
        check("gone" in a.ents[sick["eid"]] and a.mobs(120, since=since), "no villager comes back")
        check(cured_after > 120, f"cured in only {cured_after:.0f}s")
        return f"killed on hard, rises, takes weakness then a golden apple, villager again after {cured_after:.0f}s"


if __name__ == "__main__":
    main()
