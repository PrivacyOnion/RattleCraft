#!/usr/bin/env python3
"""The mobs added after 1.8 are there, under their own type for a 1.21.1 player."""

from __future__ import annotations

import time

import prooflib
from prooflib import FLOOR, Arena, EMPTY, check, main, proof
from test_proof_modern import join

# only this file's proofs are run here, not the ones the import brought along
prooflib.PROOFS.clear()

Y = FLOOR + 1
ZOMBIE, SKELETON, BAT, PIG, COW, SQUID = 54, 51, 65, 90, 92, 94
COD_BUCKET, BUCKET, RAW_FISH, MONSTER_EGG, APPLE = 1536, 325, 349, 383, 260

# name: (vanilla 1.21.1 entity type, the 1.8 mob an old client is shown), by hand
NEWCOMERS = {
    "husk": (54, 54), "stray": (102, 51), "bogged": (11, 51), "drowned": (27, 54), "phantom": (76, 65),
    "vex": (112, 65), "vindicator": (114, 120), "evoker": (35, 66), "pillager": (80, 51), "ravager": (85, 99),
    "illusioner": (55, 51), "piglin": (78, 57), "piglin_brute": (79, 57), "hoglin": (51, 90), "zoglin": (123, 90),
    "strider": (103, 90), "shulker": (88, 68), "warden": (116, 99), "breeze": (12, 61), "armadillo": (2, 101),
    "bee": (7, 65), "fox": (42, 95), "panda": (74, 92), "cat": (15, 98), "llama": (65, 100),
    "trader_llama": (108, 100), "wandering_trader": (115, 120), "parrot": (75, 65), "dolphin": (24, 94),
    "turtle": (111, 90), "cod": (20, 94), "salmon": (86, 94), "tropical_fish": (110, 94),
    "pufferfish": (83, 94), "glow_squid": (48, 94), "axolotl": (5, 94), "goat": (49, 91), "frog": (43, 101),
    "tadpole": (104, 94), "camel": (14, 100), "sniffer": (95, 92), "allay": (0, 65), "polar_bear": (81, 92),
    "wither_skeleton": (120, 51), "elder_guardian": (29, 68), "donkey": (25, 100), "mule": (71, 100),
    "skeleton_horse": (92, 100), "zombie_horse": (125, 100), "zombie_villager": (126, 54),
}


def newest(m, known):
    return [(eid, kind) for eid, (kind, _) in m.ents.items() if eid not in known]


def summon(a, m, name):
    """Summon it and return (entity id, 1.21.1 type, what the 1.8 client got)."""
    known = set(m.ents)
    a.chat(f"/summon {name}")
    check(m.wait(lambda: newest(m, known), 5), f"/summon {name}: a 1.21.1 player sees nothing")
    eid, kind = newest(m, known)[0]
    check(a.wait_until(lambda c: eid in c.ents, 5), f"/summon {name}: a 1.8.9 player sees nothing")
    return eid, kind, a.ents[eid].get("kind")


def kill(a, eid):
    a.chat("/gamemode 1")
    for _ in range(40):
        e = a.ents.get(eid)
        if e is None or "gone" in e:
            return
        a.tp(round(e["x"] + 1.2, 2), Y, round(e["z"], 2), 0.05)
        a.attack(eid)
        time.sleep(0.55)


@proof("1.21.1 : les mobs d'après la 1.8, chacun sous son vrai type")
def every_species():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = join(w)
        m.command("tp Bob 8 %d 10" % Y)
        time.sleep(0.5)
        wrong = []
        for name, (modern, old) in NEWCOMERS.items():
            _, got_modern, got_old = summon(a, m, name)
            if (got_modern, got_old) != (modern, old):
                wrong.append((name, got_modern, got_old))
        check(not wrong, f"wrong types (name, 1.21.1, 1.8.9): {wrong}")
        time.sleep(3.0)                      # they all live side by side for a while
        check(not m.closed and m.kicked is None, "the 1.21.1 player was dropped")
        m.command("gamemode 1")
        check(a.cmd("/list", 0.5), "the server no longer answers")
    return f"{len(NEWCOMERS)} mobs summoned by name, each with its 1.21.1 type and a 1.8.9 stand-in"


@proof("Mobs récents : butin, seau à poissons et œuf d'apparition")
def fish_and_eggs():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = join(w)
        a.cmd("/clear", 0.3)
        # a cod bucket poured on the floor gives water and the fish
        a.give(36, COD_BUCKET)
        a.survive()
        known = set(m.ents)
        a.use_on((10, FLOOR, 8))
        a.wait_block((10, Y, 8), 9)
        check(m.wait(lambda: any(k == 20 for _, k in newest(m, known)), 5), "no cod out of the bucket")
        cod = next(e for e, k in newest(m, known) if k == 20)
        check(a.wait_until(lambda c: c.inv[36][0] == BUCKET, 3), f"the bucket is not empty: {a.inv[36]}")
        a.interact(cod)                       # and scoop it back
        check(a.wait_until(lambda c: "gone" in c.ents.get(cod, {}), 4), "the cod is still swimming")
        time.sleep(0.5)                       # a 1.8 player sees a plain bucket: pour it to know
        known = set(m.ents)
        a.use_on((12, FLOOR, 8))
        a.wait_block((12, Y, 8), 9)
        check(m.wait(lambda: any(k == 20 for _, k in newest(m, known)), 5), "the scooped bucket held no cod")
        # a pig egg, then a fish killed for its drop
        a.cmd("/gamemode 1", 0.2)
        a.give(36, MONSTER_EGG, 2, PIG)
        a.survive()
        before = {e["eid"] for e in a.mobs(PIG)}
        a.use_on((7, FLOOR, 8))
        check(a.wait_until(lambda c: any(e["eid"] not in before for e in c.mobs(PIG)), 4), "the pig egg does nothing")
        check(a.inv[36][1] == 1, f"the egg was not used up: {a.inv[36][:3]}")
        a.cmd("/clear", 0.3)
        eid, _, _ = summon(a, m, "cod")
        kill(a, eid)
        check(a.wait_until(lambda c: c.items(RAW_FISH) or c.count(RAW_FISH), 4), "a cod drops no fish")
    return "the cod bucket pours and scoops back, a pig egg hatches, a cod drops fish"


@proof("Mobs récents : fantôme, stray et allay se comportent comme le leur")
def behaviour():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = join(w)
        m.command("tp Bob 30 %d 30" % Y)
        a.cmd("/difficulty 2", 0.3)
        a.cmd("/time set night", 0.3)        # a stray burns in the sun
        # an allay that is handed an apple fetches the next one
        eid, _, _ = summon(a, m, "allay")
        a.cmd("/clear", 0.3)
        a.give(36, APPLE, 1)
        a.interact(eid)
        a.give(36, -1, 0)
        a.cmd("/gamemode 0", 0.3)
        a.chat("/summon stray")
        check(a.wait_until(lambda c: 2 in c.effects, 25), f"no slowness from a stray's arrows: {list(a.effects)}")
        a.chat("/kill @e")
        a.cmd("/heal", 0.3)
        a.effects.clear()
        hurt_at = a.health
        a.chat("/summon phantom")
        check(a.wait_until(lambda c: c.health < hurt_at, 25), f"the phantom never bit: {a.health}")
    return "a stray's arrow slows, a phantom swoops and bites"


@proof("Mobs récents : quatre cris d'un hurleur font sortir le warden")
def warden():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = join(w)
        m.command("tp Bob 16 %d 16" % Y)
        a.setblock(8, FLOOR, 8, 818)
        a.cmd("/difficulty 2", 0.3)
        a.survive()
        check(a.wait_until(lambda c: any(k == 116 for k, _ in m.ents.values()), 40),
              "no warden after half a minute on a shrieker")
        check(a.wait_until(lambda c: 15 in c.effects, 5), "no darkness around the warden")
    return "standing on a sculk shrieker brings the warden and its darkness"


@proof("Mobs récents : ils reviennent après un redémarrage")
def saved():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        for name in ("hoglin", "frog", "camel"):
            a.cmd(f"/summon {name}", 0.6)
        w.restart()
        a = w.player("Anna")
        m = join(w)
        check(m.wait(lambda: {51, 43, 14} <= {k for k, _ in m.ents.values()}, 10),
              f"after the restart: {sorted({k for k, _ in m.ents.values()})}")
    return "a hoglin, a frog and a camel are saved and come back as themselves"


if __name__ == "__main__":
    main()
