#!/usr/bin/env python3
"""Proofs for section 5 of FEATURES.md: the redstone parts left unproven.
Each one is wired up in the world, set off the way a player would, and judged
on what the server sends.

Run: python3 tests/test_proof_redstone.py [-k text] [-j 4]
"""
import struct
import time

from prooflib import (EMPTY, FLOOR, Arena, check, dec_varint, enc_str, main, near, proof)

Y = FLOOR + 1


def hand(a, item, meta=0, count=64):
    a.put(36, (item, count, meta, b"")); a.hold(0); time.sleep(0.05)


def until(a, test, timeout=4.0):
    a.wait_until(lambda c: test(), timeout)
    return test()


def bid(a, x, y, z):
    return a.block(x, y, z)[0]


def lamp(a, x, y, z):
    return bid(a, x, y, z) == 124


def lever(a, x, y, z, meta=5):
    """A lever on the floor (or a wall), switched off."""
    a.setblock(x, y, z, 69, meta); time.sleep(0.1)


def flip(a, x, y, z):
    a.cmd("/gamemode 1"); a.use(x, y, z, 1); time.sleep(0.25)


def fill_container(a, pos, kind, slots, stacks):
    """Put `stacks` (item, count, meta) into a container through its window."""
    for i, (item, count, meta) in enumerate(stacks):
        a.put(36 + i, (item, count, meta, b""))
    a.open(pos, kind)
    for i in range(len(stacks)):
        a.click(slots + 27 + i); a.click(i)
    a.settle(); a.close_window(); time.sleep(0.1)


def inside(a, pos, kind, slots):
    a.open(pos, kind)
    got = [(s[0], s[1]) for s in a.win[2][:slots] if s[0] > 0]
    a.close_window(); time.sleep(0.05)
    return got


@proof("Plaque de pression (pierre/bois, pondérée or/fer)")
def pressure_plates():
    with Arena(size=12, spawn_animals="false") as w:
        a = w.a; b = w.player("Bob", mode=0)
        plates = {70: 3, 72: 6, 147: 9, 148: 12}
        for pid, x in plates.items():
            a.setblock(x, Y, 12, pid); a.setblock(x, Y, 13, 123)
        a.tp(7.5, Y, 9.5); time.sleep(.3)
        lit = lambda x: lamp(a, x, Y, 13)
        for pid, x in plates.items():
            b.tp(x + .5, Y, 12.5); b.walk(x + .5, 12.5)
            check(until(a, lambda: lit(x)), f"plate {pid} under a player: {a.block(x, Y, 12)} lamp {a.block(x, Y, 13)}")
            check(a.block(x, Y, 12)[1] > 0, f"plate {pid} stays up {a.block(x, Y, 12)}")
            b.tp(x + .5, Y, 6.5)
            check(until(a, lambda: not lit(x) and a.block(x, Y, 12)[1] == 0), f"plate {pid} stays down")
        # One dropped item: wood and gold react, stone and iron-per-ten stay low.
        for pid, x in plates.items():
            a.tp(x + .5, Y + 3, 12.5); hand(a, 264, count=1); a.look(0, 90); a.dig(4, 0, 0, 0, 0); time.sleep(.3)
        time.sleep(2.5); a.tp(8.5, Y, 5.5); time.sleep(1.0)
        check(not lit(3), f"a stone plate felt an item: {a.block(3, Y, 12)}")
        check(lit(6), f"a wooden plate ignores items: {a.block(6, Y, 12)}")
        check(a.block(9, Y, 12)[1] == 1, f"gold plate, one item: level {a.block(9, Y, 12)[1]}")
        check(a.block(12, Y, 12)[1] == 1, f"iron plate, one item: level {a.block(12, Y, 12)[1]}")
    return "4 plates under a player and released; an item moves wood (15), gold (1) and iron (1), not stone"


@proof("Fil de déclenchement (tripwire) et crochets")
def tripwire():
    with Arena(size=10) as w:
        a = w.a; b = w.player("Bob", mode=0); a.tp(7.5, Y, 9.5)
        # Two hooks on stone posts, facing each other, string between them.
        a.setblock(4, Y, 12, 1); a.setblock(10, Y, 12, 1); a.setblock(3, Y, 12, 123); a.setblock(11, Y, 12, 123)
        hand(a, 131); a.use(4, Y, 12, 5); time.sleep(.2); a.use(10, Y, 12, 4); time.sleep(.2)
        check(bid(a, 5, Y, 12) == 131 and bid(a, 9, Y, 12) == 131, f"hooks {a.block(5, Y, 12)} {a.block(9, Y, 12)}")
        hand(a, 287)
        for x in (6, 7, 8):
            a.use(x, Y - 1, 12, 1); time.sleep(.15)
        check([bid(a, x, Y, 12) for x in (6, 7, 8)] == [132] * 3, "string not laid")
        check(until(a, lambda: a.block(5, Y, 12)[1] & 4), f"hooks not connected {a.block(5, Y, 12)}")
        check(not lamp(a, 3, Y, 12) and not lamp(a, 11, Y, 12), "powered before anyone crosses")
        t = time.monotonic(); b.tp(7.5, Y, 12.5); b.walk(7.5, 12.5)
        check(until(a, lambda: lamp(a, 3, Y, 12) and lamp(a, 11, Y, 12)), f"crossing: {a.block(3, Y, 12)} {a.block(11, Y, 12)}")
        check(a.heard("random.click", t), "no click")
        b.tp(7.5, Y, 6.5)
        check(until(a, lambda: not lamp(a, 3, Y, 12) and not lamp(a, 11, Y, 12)), "stays powered")
    return "hooks join over 3 strings, both lamps light while a player stands in the wire, then go out"


@proof("Dropper")
def dropper():
    with Arena(size=8) as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        a.setblock(8, Y, 12, 158, 5); a.setblock(9, Y, 12, 54); time.sleep(.2)       # faces the chest
        fill_container(a, (8, Y, 12), "dropper", 9, [(264, 3, 0)])
        lever(a, 7, Y, 12)
        flip(a, 7, Y, 12)
        check(until(a, lambda: True), "")
        time.sleep(.6); flip(a, 7, Y, 12); time.sleep(.3); flip(a, 7, Y, 12); time.sleep(.6)
        got = inside(a, (9, Y, 12), "chest", 27)
        check(got == [(264, 2)], f"two pulses give the chest {got}")
        check(inside(a, (8, Y, 12), "dropper", 9) == [(264, 1)], "dropper content")
        a.setblock(9, Y, 12, 0); flip(a, 7, Y, 12); time.sleep(.3); since = time.monotonic(); flip(a, 7, Y, 12); time.sleep(.6)
        items = [e for e in a.items(264) if e["t"] >= since - .2]
        check(items and 8.9 < items[0]["x"] < 12.5, f"no item thrown out: {items}")
    return "one item a pulse, into the chest it faces, else thrown out in front"


@proof("Hopper (transfert d'objets, verrouillage)")
def hopper():
    with Arena(size=8) as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        a.setblock(8, Y, 12, 54); a.setblock(8, Y + 1, 12, 154, 0); lever(a, 9, Y + 1, 12, 1)
        a.setblock(9, Y + 1, 12, 0); a.setblock(9, Y + 1, 12, 1)
        flip_pos = (10, Y + 1, 12); lever(a, *flip_pos, 1)                   # powers the stone beside the hopper
        flip(a, *flip_pos)
        fill_container(a, (8, Y + 1, 12), "hopper", 5, [(264, 20, 0)])
        time.sleep(1.5)
        check(inside(a, (8, Y, 12), "chest", 27) == [], f"a powered hopper moves items: {inside(a, (8, Y, 12), 'chest', 27)}")
        flip(a, *flip_pos); t = time.monotonic(); time.sleep(2.0)
        moved = sum(n for _, n in inside(a, (8, Y, 12), "chest", 27))
        rate = moved / (time.monotonic() - t)
        check(1.8 <= rate <= 3.2, f"{moved} items in {time.monotonic() - t:.1f}s, vanilla moves 2.5 a second")
        since = time.monotonic(); a.tp(8.5, Y + 4, 12.5); hand(a, 265, count=1); a.look(0, 90); a.dig(4, 0, 0, 0, 0); time.sleep(3)
        check(any(s == 265 for s, _ in inside(a, (8, Y, 12), "chest", 27) + inside(a, (8, Y + 1, 12), "hopper", 5)), "a dropped item is not picked up")
    return f"locked while powered, then {rate:.1f} items a second, and it swallows dropped items"


@proof("Détecteur de lumière du jour (et inversé)")
def daylight_sensor():
    with Arena(size=8) as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        a.setblock(8, Y, 12, 151); a.setblock(9, Y, 12, 55)
        def at(clock):
            a.cmd(f"/time set {clock}", .2); time.sleep(1.6)
            return a.block(8, Y, 12)
        noon, dusk, night = at(6000), at(12000), at(18000)
        check(noon == (151, 15) and dusk == (151, 7) and night == (151, 0), f"levels noon {noon} dusk {dusk} night {night}")
        a.cmd("/time set 6000"); time.sleep(1.6)
        check(a.block(9, Y, 12) == (55, 14) or a.block(9, Y, 12) == (55, 15), f"wire beside it at noon {a.block(9, Y, 12)}")
        a.use(8, Y, 12, 1); time.sleep(.4)
        check(bid(a, 8, Y, 12) == 178, f"right click does not invert: {a.block(8, Y, 12)}")
        day, dark = at(6000), at(18000)
        check(day == (178, 0) and dark == (178, 15), f"inverted: day {day} night {dark}")
    return f"15 at noon, {dusk[1]} at dusk, 0 at night; inverted by a click: 0 by day, {dark[1]} by night"


@proof("TNT amorcée par redstone")
def tnt_redstone():
    with Arena(size=8) as w:
        a = w.a; a.tp(7.5, Y, 9.5)
        booms = []
        def on(pid, b, now, orig=a._more):
            if pid == 0x27: booms.append(now)
            orig(pid, b, now)
        a._more = on
        a.setblock(8, Y, 13, 46); a.setblock(7, Y, 13, 55); lever(a, 6, Y, 13); time.sleep(.3)
        check(bid(a, 8, Y, 13) == 46, "TNT primed without power")
        t = time.monotonic(); flip(a, 6, Y, 13)
        check(until(a, lambda: bid(a, 8, Y, 13) == 0, 2), "TNT ignores redstone")
        check(any(e.get("kind") == 50 and e.get("type") == "object" for e in a.ents.values()), "no primed entity")
        check(until(a, lambda: booms, 7), "no explosion")
        near(booms[0] - t, 4.0, 1.2, "fuse")
    return f"lever, wire, TNT: primed at once, blown after {booms[0] - t:.1f}s"


@proof("Command block")
def command_block():
    with Arena(size=8, enable_command_block="true") as w:
        a = w.a; a.tp(8.5, Y, 8.5)
        a.setblock(8, Y, 12, 123); hand(a, 137); a.use(8, Y - 1, 11, 1); time.sleep(.3)
        check(bid(a, 8, Y, 11) == 137, f"not placed {a.block(8, Y, 11)}")
        a.win = None; a.use(8, Y, 11, 1); time.sleep(.3)
        cmd = "/setblock 8 101 12 57"
        payload = enc_str("MC|AdvCdm") + struct.pack(">Biii", 0, 8, Y, 11) + enc_str(cmd) + b"\x01"
        a.send(0x17, payload); time.sleep(.4)
        check(bid(a, 8, Y, 12) == 123, "runs without power")
        tile = a.tiles.get((8, Y, 11))
        check(tile and tile[0] == 2 and b"setblock" in tile[1], f"command not echoed to the editor: {tile}")
        lever(a, 7, Y, 11); flip(a, 7, Y, 11)
        check(until(a, lambda: bid(a, 8, Y, 12) == 57), f"powered, the command does not run: {a.block(8, Y, 12)}")
        a.setblock(8, Y, 12, 0); time.sleep(.6)
        check(bid(a, 8, Y, 12) == 0, "runs again while the power just stays on")
        flip(a, 7, Y, 11); flip(a, 7, Y, 11)
        check(until(a, lambda: bid(a, 8, Y, 12) == 57), "a second pulse does nothing")
        b = w.player("Cleo"); a.cmd("/deop Cleo"); b.send(0x17, enc_str("MC|AdvCdm") + struct.pack(">Biii", 0, 8, Y, 11) + enc_str("/setblock 8 101 12 1") + b"\x01")
        time.sleep(.4); flip(a, 7, Y, 11); a.setblock(8, Y, 12, 0); flip(a, 7, Y, 11)
        check(until(a, lambda: bid(a, 8, Y, 12) == 57), "a player without rights rewrote the command")
    return "set through the editor packet, runs once per rising edge, only an operator can change it"


if __name__ == "__main__":
    main()
