#!/usr/bin/env python3
"""Live proofs of the vehicles: boat, minecarts and rails, horse, pig."""
import math
import time

from prooflib import (EMPTY, FLOOR, Arena, check, main, pen, proof)

Y = FLOOR + 1


def arena(**props):
    return Arena(size=24, view_distance=4, **props)


def at(a, eid):
    e = a.ents[eid]
    return (e["x"], e["y"], e["z"])


def alive(a, eid):
    return "gone" not in a.ents[eid]


def new_object(a, kind, since, seconds=3):
    a.wait_until(lambda c: c.mobs(kind, "object", since), seconds)
    found = a.mobs(kind, "object", since)
    check(found, f"no object {kind} appears")
    return found[-1]["eid"]


def drive(a, seconds, forward=1.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        a.steer(0, forward); time.sleep(0.05)


def dismount(a):
    a.steer(0, 0, 2); time.sleep(0.4)


def got(a, item, seconds=4):
    """The item lies on the ground or is already in the bag."""
    a.wait_until(lambda c: c.items(item) or any(s and s[0] == item for s in c.inv), seconds)
    return bool(a.items(item)) or any(s and s[0] == item for s in a.inv)


@proof("Bateau (pose, navigation, casse)")
def boat():
    with arena() as w:
        a = w.a
        a.fill((0, FLOOR, 0), (30, FLOOR, 16), 9)
        a.tp(2.5, Y, 8.5); a.survive(); a.tp(2.5, Y, 8.5, 0.2)
        a.cmd("/gamemode 1", 0.2); a.give(36, 333); a.hold(0); a.survive()
        a.fill((0, FLOOR, 7), (4, FLOOR, 9), 1); a.look(-90, 25); time.sleep(0.2)
        since = time.monotonic(); a.use(item=(333, 1, 0, b""))
        eid = new_object(a, 1, since)
        time.sleep(1); x, y, z = at(a, eid)
        check(x > 4 and FLOOR + 0.6 < y < FLOOR + 1.2, f"the boat is not floating on the water: {(x, y, z)}")
        a.tp(round(x - 1, 2), Y, round(z, 2), 0.3); a.interact(eid); time.sleep(0.4)
        check(a.attached.get((a.eid, 0)) == eid, f"cannot board: {a.attached}")
        a.look(-90, 0); start = at(a, eid); drive(a, 2.0); time.sleep(0.3); moved = at(a, eid)
        check(moved[0] - start[0] > 4 and abs(moved[2] - start[2]) < 1, f"does not sail east: {start} {moved}")
        time.sleep(2); a.look(0, 0); start = at(a, eid); drive(a, 1.0); moved = at(a, eid)
        check(moved[2] - start[2] > 1, f"does not steer south: {start} {moved}")
        time.sleep(2); dismount(a); check(a.attached.get((a.eid, 0)) == -1, "cannot leave the boat")
        x, y, z = at(a, eid); a.tp(round(x + 1, 2), Y + 1, round(z, 2), 0.2)
        for _ in range(12):
            a.attack(eid); time.sleep(0.15)
            if not alive(a, eid):
                break
        check(not alive(a, eid), "punching never breaks the boat")
        check(got(a, 333), "a broken boat gives no boat")
        # A crash at full speed leaves planks and sticks.
        a.cmd("/gamemode 1", 0.2); a.cmd("/kill @e[type=Item]", 0.2)
        a.fill((20, Y, 0), (20, Y + 1, 16), 1)
        a.tp(6.5, Y, 4.5); a.look(-90, 40); since = time.monotonic(); a.give(36, 333); a.hold(0)
        a.use(item=(333, 1, 0, b"")); eid = new_object(a, 1, since); time.sleep(0.5)
        x, y, z = at(a, eid); a.tp(round(x - 1, 2), Y, round(z, 2), 0.2); a.interact(eid); time.sleep(0.3)
        a.look(-90, 0)
        end = time.monotonic() + 6
        while alive(a, eid) and time.monotonic() < end:
            a.steer(0, 1.0); time.sleep(0.05)
        check(not alive(a, eid), f"the boat survives the wall: {at(a, eid)}")
        a.tp(18.5, Y + 1, round(z, 2), 0.5)
        check(got(a, 5) and got(a, 280), f"no wreckage: {sorted({o['meta'].get(10, (0,))[0] for o in a.items()})}")
        return "placed on water, boarded, sailed east then south, broke into a boat by hand and into planks on a wall"


def track(a, x0, x1, z=8, rail=66):
    for x in range(x0, x1 + 1):
        a.setblock(x, Y, z, rail, 1)


def place_cart(a, item, x, z=8):
    """Right-click the rail with the cart."""
    since = time.monotonic()
    a.give(36, item); a.hold(0); a.use(x, Y, z, 1)
    return new_object(a, 10, since)


@proof("Wagonnet et rails (normaux, propulsés, détecteurs, activateurs)")
def rails():
    with arena() as w:
        a = w.a; a.tp(2.5, Y, 10.5)
        track(a, 2, 22)
        eid = place_cart(a, 328, 3)
        x = at(a, eid)[0]; a.tp(round(x, 2), Y, 9.5, 0.2); a.interact(eid); time.sleep(0.3)
        check(a.attached.get((a.eid, 0)) == eid, "cannot sit in the cart")
        a.look(-90, 0); start = at(a, eid); drive(a, 2.0); time.sleep(0.5); rolled = at(a, eid)[0] - start[0]
        check(rolled > 0.5 and abs(at(a, eid)[2] - 8.5) < 0.2, f"does not roll along the rail: {start} {at(a, eid)}")
        dismount(a)
        # Powered rails push when lit and brake when dark.
        for x in range(5, 9):
            a.setblock(x, FLOOR, 8, 152); a.setblock(x, Y, 8, 27, 1)
        a.cmd("/kill @e[type=!Player]", 0.3); a.attack(eid)
        a.tp(2.5, Y, 10.5); eid = place_cart(a, 328, 5); a.tp(5.5, Y, 9.5, 0.2); a.interact(eid); time.sleep(0.3)
        a.look(-90, 0); start = at(a, eid)[0]; drive(a, 0.4); time.sleep(2.0); boosted = at(a, eid)[0] - start
        check(boosted > max(6, rolled), f"the powered rail gives only {boosted:.1f} blocks")
        dismount(a); a.attack(eid)
        # A detector rail lights the lamp next to it.
        a.setblock(14, Y, 8, 28, 1); a.setblock(14, Y, 7, 123)
        a.tp(2.5, Y, 10.5); eid = place_cart(a, 328, 5); a.tp(5.5, Y, 9.5, 0.2); a.interact(eid); time.sleep(0.3)
        since = time.monotonic(); a.look(-90, 0); drive(a, 0.4)
        a.wait_until(lambda c: any(t >= since and pos == (14, Y, 7) and state >> 4 == 124
                                   for t, pos, state in c.block_log), 6)
        check(any(t >= since and pos == (14, Y, 7) and state >> 4 == 124 for t, pos, state in a.block_log),
              "the detector rail lights nothing")
        dismount(a); a.attack(eid)
        # A lit activator rail throws the rider out.
        a.setblock(12, FLOOR, 8, 152); a.setblock(12, Y, 8, 157, 1)
        a.tp(2.5, Y, 10.5); eid = place_cart(a, 328, 5); a.tp(5.5, Y, 9.5, 0.2); a.interact(eid); time.sleep(0.3)
        a.look(-90, 0); drive(a, 0.4)
        a.wait_until(lambda c: c.attached.get((c.eid, 0)) == -1, 8)
        check(a.attached.get((a.eid, 0)) == -1, f"still seated past the activator rail, cart at {at(a, eid)}")
        a.cmd("/gamemode 1", 0.1); x = at(a, eid)[0]; a.tp(round(x, 2), Y, 9.5, 0.2); a.attack(eid)
        a.wait_until(lambda c: not alive(c, eid), 3); check(not alive(a, eid), "the cart cannot be broken")
        return f"rolls {rolled:.1f} blocks when pushed, {boosted:.1f} from powered rails, detector lights a lamp, activator ejects"


@proof("Wagonnet coffre/four/TNT/hopper")
def special_carts():
    with arena() as w:
        a = w.a; a.tp(2.5, Y, 10.5); track(a, 2, 22)
        chest = place_cart(a, 342, 4)
        a.put(36, EMPTY); a.hold(0); a.win = None; a.interact(chest)
        a.wait_until(lambda c: c.win and c.win[4] == 27, 3)
        check(a.win and a.win[4] == 27, f"chest cart window: {a.win}")
        a.close_window()
        a.cmd("/gamemode 0", 0.2); x = at(a, chest)[0]; a.tp(round(x, 2), Y, 9.5, 0.2)
        for _ in range(12):
            a.attack(chest); time.sleep(0.15)
            if not alive(a, chest):
                break
        check(not alive(a, chest) and got(a, 328) and got(a, 54), "a chest cart gives cart and chest")
        a.cmd("/gamemode 1", 0.2); a.cmd("/kill @e[type=Item]", 0.2)
        # The furnace cart drives itself once fed.
        furnace = place_cart(a, 343, 4); start = at(a, furnace)[0]; time.sleep(1.5)
        check(abs(at(a, furnace)[0] - start) < 0.3, "an empty furnace cart moves")
        a.give(36, 263, 4); a.hold(0); a.tp(round(start - 1.5, 2), Y, 9.5, 0.2); a.look(-90, 0); a.interact(furnace)
        time.sleep(3); run = at(a, furnace)[0] - start
        check(run > 3, f"coal moves it only {run:.1f}")
        a.attack(furnace); time.sleep(0.3)
        # The hopper cart swallows what lies on the track.
        hopper = place_cart(a, 408, 4)
        a.give(36, 264, 1); a.hold(0); a.tp(4.5, Y, 7.2, 0.2); a.survive()
        a.look(0, 60); a.dig(3, 0, 0, 0, 0); time.sleep(2.0); a.cmd("/gamemode 1", 0.2)
        a.put(36, EMPTY); a.tp(4.5, Y, 9.5, 0.2); a.win = None; a.interact(hopper)
        a.wait_until(lambda c: c.win and c.win[4] == 5, 3)
        check(a.win and any(s and s[0] == 264 for s in a.win[2][:5]), f"the hopper cart holds {a.win and a.win[2][:5]}")
        a.close_window(); a.attack(hopper); time.sleep(0.3)
        # TNT cart: a lit activator rail sets it off.
        a.cmd("/kill @e[type=Item]", 0.2); a.setblock(10, FLOOR, 8, 152); a.setblock(10, Y, 8, 157, 1)
        a.setblock(10, Y, 11, 1); a.tp(2.5, Y, 10.5)
        tnt = place_cart(a, 407, 6); since = time.monotonic()
        x = at(a, tnt)[0]; a.tp(round(x - 1.5, 2), Y, 8.5, 0.2)
        a.interact(tnt); time.sleep(0.3); a.look(-90, 0); drive(a, 0.4); dismount(a)
        a.tp(2.5, Y, 14.5)
        a.wait_until(lambda c: not alive(c, tnt), 12)
        check(not alive(a, tnt), f"the TNT cart never goes off, at {at(a, tnt)}")
        return f"chest cart 27 slots and drops, furnace cart runs {run:.1f} blocks, hopper cart collects, TNT cart explodes"


@proof("Cheval monté, selle, armure de cheval")
def horse():
    with arena(difficulty=2) as w:
        a = w.a; a.cmd("/time set 1000", 0.2); pen(a, -6, -6, 22, 22)
        a.tp(8.5, Y, 8.5); h = a.summon("EntityHorse", 100)["eid"]; time.sleep(5.5)
        flags = lambda: a.ents[h]["meta"].get(16, 0)

        def use(item=None):
            if item is None:
                a.put(36, EMPTY)
            else:
                a.give(36, item, 1)
            a.hold(0); x, _, z = at(a, h); a.tp(round(x + 1.2, 2), Y, round(z, 2), 0.15)
            a.interact(h); time.sleep(0.25)

        mounts = 0
        while not flags() & 2 and mounts < 25:
            if a.attached.get((a.eid, 0)) != h:
                use(); mounts += 1
            time.sleep(1)
        check(flags() & 2, f"not tamed after {mounts} mounts")
        dismount(a); use(); drive(a, 1.0); start = at(a, h)
        drive(a, 1.0); still = math.hypot(at(a, h)[0] - start[0], at(a, h)[2] - start[2])
        check(still < 0.5, f"an unsaddled horse obeys: {still:.1f}")
        dismount(a); use(329); check(flags() & 4, "no saddle")
        use(419); check(a.ents[h]["meta"].get(22) == 3, f"no diamond armour: {a.ents[h]['meta'].get(22)}")
        x, _, z = at(a, h); a.tp(round(x, 2), Y, round(z, 2), 0.2); use(); check(a.attached.get((a.eid, 0)) == h, "cannot mount")
        a.look(0, 0); start = at(a, h); drive(a, 1.5); walked = at(a, h)[2] - start[2]
        check(walked > 3, f"the horse does not obey the saddle: {walked:.1f}")
        base = at(a, h)[1]; top = base
        for i in range(20):
            a.steer(0, 0.0, 1 if i < 3 else 0); time.sleep(0.05); top = max(top, at(a, h)[1])
        check(top - base > 1.0, f"jumps only {top - base:.2f}")
        dismount(a); check(a.attached.get((a.eid, 0)) == -1, "cannot dismount")
        return f"tamed in {mounts} mounts, saddle and diamond armour, walks {walked:.1f} blocks, jumps {top - base:.1f}"


@proof("Cochon monté (carotte sur bâton)")
def pig():
    with arena(difficulty=2) as w:
        a = w.a; pen(a, -6, -6, 22, 22)
        a.tp(8.5, Y, 8.5); p = a.summon("Pig", 90)["eid"]; time.sleep(5.5)
        a.give(36, 329); a.hold(0); x, _, z = at(a, p); a.tp(round(x + 1.2, 2), Y, round(z, 2), 0.15)
        a.interact(p); time.sleep(0.3); check(a.ents[p]["meta"].get(16) == 1, "no saddle on the pig")
        a.put(36, EMPTY); a.hold(0); a.interact(p); time.sleep(0.4)
        check(a.attached.get((a.eid, 0)) == p, "cannot ride the pig")
        a.give(36, 398); a.hold(0); time.sleep(0.3); a.look(0, 0); start = at(a, p); drive(a, 2.0)
        south = at(a, p)[2] - start[2]
        check(south > 5, f"with the carrot it goes only {south:.1f}")
        a.look(90, 0); time.sleep(0.2); start = at(a, p); drive(a, 1.5); west = start[0] - at(a, p)[0]
        check(west > 2.5, f"does not turn west: {west:.1f}")
        dismount(a); check(a.attached.get((a.eid, 0)) == -1, "cannot get off")
        return f"saddled pig follows the carrot {south:.1f} blocks south then {west:.1f} west"


if __name__ == "__main__":
    main()
