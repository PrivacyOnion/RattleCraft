#!/usr/bin/env python3
"""Proofs for items, tools and mob loot (FEATURES.md sections 7, 13, 15, 18,
21 and 22): every item is obtained or used the way a player would.

Run: python3 tests/test_proof_items.py [-k text] [-j 3]
"""
import math
import struct
import time

from prooflib import (EMPTY, FLOOR, Arena, check, main, proof)

Y = FLOOR + 1


def spawned(a, since=0.0):
    """Item ids of every item entity that appeared, picked up or not."""
    with a.lock:
        return [(e["meta"].get(10, EMPTY), e) for e in list(a.ents.values())
                if e.get("type") == "object" and e.get("kind") == 2 and e.get("t", 0) >= since]


def arena(size=7, **props):
    w = Arena(size=size, difficulty=props.pop("difficulty", 2), **props)
    return w


def ready(a):
    """Night, a killing sword, and enough armour to ignore the mobs."""
    a.cmd("/time set 18000", 0.2)
    time.sleep(5.5)                       # the mob engine takes over after 100 ticks
    a.give(36, 276, 1, 0, [(16, 30)]); a.hold(0); a.survive()
    a.cmd("/effect Anna resistance 600 4", 0.2)


def slay(a, ent, tries=12):
    eid = ent["eid"]
    for _ in range(tries):
        e = a.ents.get(eid)
        if e is None or "gone" in e: return True
        a.tp(round(e["x"] + 1.2, 2), Y, round(e["z"], 2), 0.05)
        a.look_at(e["x"], e["y"] + 0.6, e["z"]); a.attack(eid); time.sleep(0.55)
    e = a.ents.get(eid)
    return e is None or "gone" in e


def hunt(a, name, kind, wanted, limit=14):
    """Summon and kill until every wanted item has dropped."""
    since = time.monotonic(); got = set()
    for n in range(1, limit + 1):
        a.cmd("/gamemode 1", 0.1); a.tp(8.5, Y, 8.5, 0.1)
        z = a.summon(name, kind); a.cmd("/gamemode 0", 0.1)
        check(slay(a, z), f"{name} survives")
        time.sleep(0.4)
        for child in a.mobs(kind):                  # a big slime splits
            if child.get("t", 0) >= since: slay(a, child)
        time.sleep(0.3)
        got = {item[0] for item, _ in spawned(a, since)}
        got |= {s[0] for s in a.inv if s[0] > 0}
        if set(wanted) <= got: return n
    check(False, f"{name}: after {limit} kills, missing {sorted(set(wanted) - got)}")


@proof("Items de loot mob simplifiés (os, ficelle, poudre à canon, plume, laine, chair putréfiée, bâton de blaze, pépite d'or)")
def mob_loot():
    with arena() as w:
        a = w.a; ready(a); out = []
        for name, kind, items in (("Skeleton", 51, [352]), ("Spider", 52, [287]), ("Creeper", 50, [289]), ("Chicken", 93, [288]),
                                  ("Sheep", 91, [35]), ("Zombie", 54, [367]), ("Blaze", 61, [369]), ("PigZombie", 57, [371])):
            a.cmd("/kill @e[type=Item]", 0.1); a.cmd("/clear Anna 287", 0.05)
            out.append(f"{name} {hunt(a, name, kind, items)}")
        return "drops obtained by killing (kills needed): " + ", ".join(out)


@proof("Bâtons, ficelle, cuir, plumes, œufs, encre, slimeball…")
def materials():
    with arena() as w:
        a = w.a
        a.put(36, (5, 2, 0, b"")); a.click(36); a.click(1, button=1); a.click(3, button=1); a.click(0); a.click(37); a.settle()
        check(a.inv[37][:2] == (280, 4), f"two planks give {a.inv[37][:3]}")
        a.cmd("/clear Anna", 0.3); ready(a)
        for name, kind, items in (("Spider", 52, [287]), ("Cow", 92, [334]), ("Chicken", 93, [288]), ("Squid", 94, [351]), ("Slime", 55, [341])):
            hunt(a, name, kind, items)
        a.cmd("/gamemode 1", 0.1); a.give(36, 344, 16); a.hold(0); a.tp(8.5, Y, 8.5); a.look(0, -10); t = time.monotonic()
        a.use(item=(344, 16, 0, b"")); time.sleep(0.4)
        eggs = [e for e in a.ents.values() if e.get("type") == "object" and e.get("kind") == 62 and e.get("t", 0) >= t]
        check(eggs, "a thrown egg shows no projectile")
        return "sticks from planks; string, leather, feathers, ink and slimeball from kills; eggs can be thrown"


@proof("Perle de l'Ender, œil de l'Ender, poudre de blaze")
def ender_items():
    with arena(size=20) as w:
        a = w.a
        # Blaze rod -> powder -> eye of ender, in the 2x2 grid.
        a.put(36, (369, 1, 0, b"")); a.click(36); a.click(1); a.click(0); a.click(37); a.settle()
        check(a.inv[37][:2] == (377, 2), f"a blaze rod gives {a.inv[37][:3]}")
        a.put(38, (368, 1, 0, b"")); a.click(37); a.click(1); a.click(38); a.click(2); a.click(0); a.click(39); a.settle()
        check(a.inv[39][0] == 381, f"powder and pearl give {a.inv[39][:3]}")
        a.cmd("/clear Anna", 0.3)
        # Throwing a pearl teleports the thrower and hurts.
        a.tp(8.5, Y, 2.5); a.give(36, 368, 1); a.hold(0); a.survive(); a.cmd("/heal Anna", 0.3)
        h = a.health; n = len(a.pos_corrections); a.look(0, -20); a.use(item=(368, 1, 0, b""))
        a.wait_until(lambda c: len(c.pos_corrections) > n, 4); time.sleep(0.6)
        check(a.pos[2] > 8, f"the pearl did not move the player: {a.pos}")
        carried = a.pos[2] - 2.5
        check(0 < h - a.health <= 5.5, f"pearl damage {h - a.health}")
        # An eye of ender flies towards the stronghold.
        a.cmd("/gamemode 1", 0.2); a.give(36, 381, 8); a.hold(0); a.tp(8.5, Y, 2.5); t = time.monotonic()
        a.use(item=(381, 8, 0, b"")); time.sleep(1.0)
        eye = [e for e in a.ents.values() if e.get("type") == "object" and e.get("kind") == 72 and e.get("t", 0) >= t]
        check(eye, "no flying eye")
        flown = math.hypot(eye[0]["x"] - eye[0].get("x0", eye[0]["x"]), eye[0]["z"] - eye[0].get("z0", eye[0]["z"]))
        check(flown > 1.0, f"the eye stays put: {eye[0]}")
        return f"rod -> powder -> eye; a pearl carries the player {carried:.0f} blocks; the eye flies off {flown:.0f} blocks"


@proof("Lingots/gemmes (fer, or, diamant, émeraude, lapis, quartz, redstone)")
def gems():
    with arena() as w:
        a = w.a; a.tp(8.5, Y, 8.5); out = []
        for ore, gem, meta, low, high in ((56, 264, 0, 1, 1), (129, 388, 0, 1, 1), (21, 351, 4, 4, 8), (73, 331, 0, 4, 5), (153, 406, 0, 1, 1)):
            a.cmd("/gamemode 1", 0.1); a.cmd("/clear Anna", 0.2); a.setblock(8, Y, 10, ore); a.give(36, 278); a.hold(0); a.survive()
            since = time.monotonic(); a.look_at(8.5, Y + 0.5, 10.5); a.mine((8, Y, 10), 0.75); time.sleep(1.2)
            have = sum(s[1] for s in a.inv if s[0] == gem and s[2] == meta)
            lying = sum(item[1] for item, e in spawned(a, since) if item[0] == gem and "gone" not in e)
            total = have or lying
            check(low <= total <= high, f"ore {ore} gives {total} of {gem}:{meta}")
            out.append(f"{total}x{gem}")
        # Iron and gold ore give ingots in a furnace.
        a.cmd("/gamemode 1", 0.1); a.cmd("/clear Anna", 0.2)
        for i, (ore, ingot) in enumerate(((15, 265), (14, 266))):
            pos = (6 + 2 * i, Y, 10); a.setblock(*pos, 61, 2); time.sleep(0.2)
            a.put(36, (ore, 1, 0, b"")); a.put(37, (263, 1, 0, b""))
            a.open(pos, "furnace"); a.click(3 + 27); a.click(0); a.click(3 + 28); a.click(1); a.settle()
            check(a.wait_until(lambda c: c.win and c.win[2][2][0] == ingot, 14), f"ore {ore}: furnace holds {a.win[2][:3]}")
            a.close_window(); out.append(f"ore {ore}->{ingot}")
        return ", ".join(out)


@proof("Outils : vitesse de minage, récolte requise (pioche pour minerais…)")
def tool_speed():
    with arena() as w:
        a = w.a; a.tp(8.5, Y, 9.5); out = []
        def takes(block, tool, seconds):
            a.cmd("/gamemode 1", 0.1); a.cmd("/clear Anna", 0.05); a.cmd("/kill @e[type=Item]", 0.05); a.setblock(8, Y, 11, block)
            if tool: a.give(36, tool)
            else: a.put(36, EMPTY)
            a.hold(0); a.survive(); a.look_at(8.5, Y + 0.5, 11.5); since = time.monotonic()
            a.mine((8, Y, 11), seconds); time.sleep(0.5)
            return a.block(8, Y, 11)[0] == 0, [item[0] for item, _ in spawned(a, since)] + [s[0] for s in a.inv if s[0] in (4, 265, 15, 49)]
        for tool, name, secs in ((270, "wood", 1.15), (274, "stone", 0.6), (257, "iron", 0.4), (278, "diamond", 0.3)):
            early, _ = takes(1, tool, secs * 0.5); done, got = takes(1, tool, secs + 0.1)
            check(not early and done and 4 in got, f"stone with {name} pickaxe: early {early}, done {done}, drops {got}")
            out.append(f"{name} {secs}s")
        early, _ = takes(1, 0, 3.0); done, got = takes(1, 0, 7.6)
        check(not early and done and not got, f"stone by hand: {early} {done} {got}")
        done, got = takes(15, 270, 7.6); check(done and 15 not in got, f"iron ore with wood: {done} {got}")
        done, got = takes(15, 274, 1.25); check(done and 15 in got, f"iron ore with stone: {done} {got}")
        return "stone: " + ", ".join(out) + ", 7.5s by hand with nothing; iron ore needs a stone pickaxe"


@proof("Horloge et boussole fonctionnelles")
def clock_compass():
    with arena() as w:
        a = w.a; times, spawns = [], []
        def seen(pid, body, now, orig=a._more):
            if pid == 0x03: times.append(struct.unpack(">qq", body[:16])[1])
            if pid == 0x05: spawns.append(struct.unpack(">q", body[:8])[0])
            orig(pid, body, now)
        a._more = seen
        a.give(36, 347); a.give(37, 345)
        for clock in (1000, 13000):
            a.cmd(f"/time set {clock}", 1.3)
            check(times and abs(abs(times[-1]) % 24000 - clock) < 100, f"the clock reads {times[-1:]} after /time set {clock}")
        a.tp(3.5, Y, 4.5); a.cmd("/setworldspawn", 0.6)
        def where(v): return v >> 38, (v >> 26) & 0xfff, v & 0x3ffffff
        check(spawns and where(spawns[-1]) == (3, Y, 4), f"compass target {[where(v) for v in spawns[-1:]]}")
        return "the time the clock shows follows /time, the compass target follows /setworldspawn"


@proof("Command blocks")
def command_blocks():
    with arena(enable_command_block="true") as w:
        a = w.a; b = w.player("Bob")
        def program(x, command):
            a.setblock(x, Y, 11, 137); time.sleep(0.2)
            text = command.encode()
            a.send(0x17, bytes([9]) + b"MC|AdvCdm" + struct.pack(">Biii", 0, x, Y, 11) + bytes([len(text)]) + text + b"\x01")
            time.sleep(0.2)
        program(8, "/say from the block"); program(10, "/setblock ~ ~1 ~ 41")
        since = len(b.chats)
        for x in (8, 10): a.setblock(x, Y, 12, 152)
        check(b.wait_until(lambda c: any("from the block" in str(m) for m in c.chats[since:]), 3), f"no message: {b.chats[since:]}")
        check(a.wait_until(lambda c: c.block(10, Y + 1, 11)[0] == 41, 3), f"relative /setblock: {a.block(10, Y + 1, 11)}")
        return "programmed from the vanilla screen: a redstone block makes one speak, another place a block relative to itself"


if __name__ == "__main__":
    main()
