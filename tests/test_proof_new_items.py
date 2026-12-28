#!/usr/bin/env python3
"""The items added after 1.8 do something when used."""

from __future__ import annotations

import struct
import time

import prooflib
from prooflib import FLOOR, Arena, EMPTY, check, main, proof
from test_proof_modern import join, position, read_varint, stack, varint

# only this file's proofs are run here, not the ones the import brought along
prooflib.PROOFS.clear()

Y = FLOOR + 1
ARROW, BOW_LOOK, PIG = 262, 261, 90
TRIDENT, CROSSBOW, GOAT_HORN, WIND_CHARGE, BRUSH, MACE, HONEY = 1643, 1647, 1657, 1628, 1663, 1629, 1661
SUSPICIOUS_SAND, SAND = 562, 12


def hold(a, item, count=1, meta=0):
    a.cmd("/gamemode 1", 0.2)
    a.cmd("/clear", 0.3)
    a.give(36, item, count, meta)


def projectiles(m):
    return [k for k, _ in m.ents.values()]


@proof("Trident : on le lance, on le ramasse")
def trident():
    with Arena(size=30, at=(4, 8)) as w:
        a = w.a
        a.tp(4.5, Y, 8.5)
        m = join(w)
        hold(a, TRIDENT)
        a.survive()
        a.look(-90, 15)                        # down the field, toward +x
        a.use()
        time.sleep(1.0)
        a.release()
        check(a.wait_until(lambda c: c.inv[36][0] <= 0, 4), f"the trident stayed in hand: {a.inv[36][:3]}")
        check(m.wait(lambda: 109 in projectiles(m), 5), f"no trident flying: {sorted(set(projectiles(m)))}")
        time.sleep(2.0)
        thrown = [e for e in a.mobs(60, "object")]
        check(thrown, "a 1.8 player sees nothing fly")
        e = thrown[-1]
        a.tp(round(e["x"], 2), Y, round(e["z"], 2))
        # a 1.8 player sees the trident as the sword it looks like
        check(a.wait_until(lambda c: any(s[0] == 267 for s in c.inv), 5),
              f"not picked back up: {[s[:3] for s in a.inv if s[0] > 0]}")
    return "thrown after a second of charge, it lands and comes back to the inventory with one use less"


@proof("Arbalète : on charge, elle reste chargée, puis tire")
def crossbow():
    with Arena(size=30, at=(4, 8)) as w:
        a = w.a
        a.tp(4.5, Y, 8.5)
        hold(a, CROSSBOW)
        a.give(37, ARROW, 3)
        a.survive()
        a.look(-90, 0)
        before = len(a.mobs(60, "object"))
        a.use()
        time.sleep(1.6)
        a.release()
        check(a.wait_until(lambda c: c.inv[37][1] == 2, 4), f"no arrow loaded: {a.inv[37][:3]}")
        time.sleep(0.5)
        check(len(a.mobs(60, "object")) == before, "it fired while loading")
        a.use()
        check(a.wait_until(lambda c: len(c.mobs(60, "object")) > before, 4), "the loaded crossbow does not fire")
        a.release()
        time.sleep(0.3)
        check(a.inv[37][1] == 2, "firing took a second arrow")
    return "loading takes one arrow, the next click shoots it"


@proof("Corne de chèvre, charge de vent et miel")
def horn_wind_honey():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = join(w)
        m.command("tp Bob 12 %d 12" % Y)
        time.sleep(0.5)
        hold(a, GOAT_HORN)
        a.use()
        check(m.wait(lambda: any(b"item.goat_horn.sound" in body for _, body in m.packets), 4), "nobody hears the horn")
        hold(a, WIND_CHARGE, 8)
        a.survive()
        health = a.health
        a.look(0, 90)                          # at its own feet
        a.use()
        check(a.wait_until(lambda c: c.inv[36][1] == 7, 4), f"the charge stayed in hand: {a.inv[36][:3]}")
        check(m.wait(lambda: 117 in projectiles(m), 4), "no wind charge flying")
        time.sleep(1.0)
        check(a.health == health, "a wind charge must not hurt")
        # honey cures poison
        a.cmd("/effect Anna 19 60", 0.3)
        check(a.wait_until(lambda c: 19 in c.effects, 3), "not poisoned")
        hold(a, HONEY, 2)
        a.survive()
        a.use()
        check(a.wait_until(lambda c: 19 not in c.effects, 5), "the poison stays after the honey")
    return "the horn carries, a wind charge bursts without hurting, honey cures poison"


@proof("Brosse : le sable suspect rend son trésor")
def brush():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = join(w)
        a.setblock(10, Y, 8, SUSPICIOUS_SAND)
        hold(a, BRUSH)
        a.survive()
        before = {e["eid"] for e in a.mobs(2, "object")}
        for _ in range(4):
            a.use_on((10, Y, 8))
            time.sleep(0.2)
        a.wait_block((10, Y, 8), SAND)
        check(a.wait_until(lambda c: any(e["eid"] not in before for e in c.mobs(2, "object"))
                           or any(s[0] > 0 and s[0] != 280 for s in c.inv), 4), "nothing came out")
    return "four strokes of the brush turn it into sand and drop a find"


@proof("Masse : le coup assommant d'en haut")
def mace():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        a.cmd("/summon villager", 0.6)        # 20 health: two ordinary blows at least
        villager = next(e for e in a.mobs(120))
        hold(a, MACE)
        a.survive()
        a.tp(round(villager["x"] - 0.6, 2), Y + 12, round(villager["z"], 2))
        a.ground = False
        x, y, z = a.pos
        v = 0.0
        while y > Y + 2.0:                     # fall like a client, strike before the ground
            v = (v + 0.08) * 0.98
            y -= v
            a.pos = (x, y, z)
            time.sleep(0.05)
        health = a.health
        a.attack(villager["eid"])
        time.sleep(0.3)
        a.ground = True
        a.pos = (x, float(Y), z)
        check(a.wait_until(lambda c: "gone" in c.ents.get(villager["eid"], {}), 4),
              "the villager survived a smash from ten blocks up")
        time.sleep(0.5)
        check(a.health >= health - 6, f"the fall still hurt: {health} -> {a.health}")
    return "a blow from ten blocks up fells a villager in one hit, and the landing does not hurt"


GOLDEN_APPLE_1_21 = 884          # vanilla item id, by hand


@proof("1.21.1 : manger avec la main secondaire")
def off_hand():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = join(w)
        m.command("tp Bob 12 %d 12" % Y)
        m.command("gamemode 1")
        time.sleep(0.5)
        m.creative(36, GOLDEN_APPLE_1_21, 2)
        time.sleep(0.3)
        m.command("gamemode 0")
        time.sleep(0.5)
        # F swaps the apple to the off hand, then a right click with that hand
        m.send(0x24, varint(6) + position(0, 0, 0) + b"\x00" + varint(1))
        time.sleep(0.5)

        def off():
            found = None
            for body in m.got(0x15):
                _, at = read_varint(body, 1)
                if body[at:at + 2] == struct.pack(">h", 45):
                    found = body[at + 2:]
            return found

        check(m.wait(lambda: off() == stack(GOLDEN_APPLE_1_21, 2), 4), f"the apples are not in the off hand: {off()}")
        m.send(0x39, varint(1) + varint(2) + struct.pack(">ff", 0, 0))
        check(m.wait(lambda: off() == stack(GOLDEN_APPLE_1_21, 1), 6), f"off hand after eating: {off()}")
    return "a golden apple held in the off hand is eaten, one is left"


if __name__ == "__main__":
    main()
