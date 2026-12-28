#!/usr/bin/env python3
"""What a player sees and types: plants rest on something, mobs face where they
walk, commands are listed and completed."""
import math
import struct
import sys

from prooflib import Arena, check, dec_str, dec_varint, enc_str, main, proof

PLANTS = {31, 32, 37, 38, 39, 40, 81, 83, 175}


def soil_ok(plant, meta, below):
    if plant == 175 and meta >= 8:
        return below == 175
    if plant == 32 or (plant == 31 and meta == 0):
        return below in (2, 3, 12, 159, 172)
    if plant == 81:
        return below in (2, 3, 12, 81, 159, 172)
    if plant == 83:
        return below in (2, 3, 12, 60, 83, 110)
    if plant in (39, 40):
        return below not in (0, 8, 9, 10, 11)
    return below in (2, 3, 60, 110)


@proof("aucune plante ne flotte au-dessus des grottes ni ne pousse sur le sable")
def plants():
    with Arena(floor=0) as w:
        a = w.a
        seen, bad, done = 0, [], set()
        for x, z in ((300, 300), (-500, 200), (900, -700), (-1200, -900), (2000, 1500), (-2500, 2400)):
            a.tp(x + .5, 120, z + .5, 1.5)
            for (cx, cz), column in list(a.chunks.items()):
                if (cx, cz) in done or abs(cx - x // 16) > 4 or abs(cz - z // 16) > 4:
                    continue
                done.add((cx, cz))
                for bx in range(16):
                    for bz in range(16):
                        for y in range(1, 100):
                            here = (cx * 16 + bx, y, cz * 16 + bz)
                            bid, meta = a.block(*here)
                            if bid not in PLANTS:
                                continue
                            seen += 1
                            below = a.block(here[0], y - 1, here[2])[0]
                            if not soil_ok(bid, meta, below):
                                bad.append((here, (bid, meta), below))
        check(seen > 100, f"only {seen} plants in {len(done)} chunks")
        check(not bad, f"{len(bad)} plants on nothing, for example {bad[:5]}")
    return f"{seen} plants in {len(done)} chunks, all resting on their soil"


@proof("les mobs regardent dans le sens de la marche (1.8)")
def facing():
    with Arena(size=14, spawn_monsters="false") as w:
        a = w.a
        a.tp(-4.5, 51, 8.5)
        zombie = a.summon("Zombie", 54)
        moves, heads = [], []
        take = a._dispatch

        def handle(pid, body):
            if pid in (0x18, 0x19):
                eid, p = dec_varint(body, 0)
                if eid == zombie["eid"]:
                    if pid == 0x18:
                        x, _, z = struct.unpack_from(">iii", body, p)
                        moves.append((x / 32, z / 32, body[p + 12] * 360 / 256))
                    else:
                        heads.append(body[p] * 360 / 256)
            return take(pid, body)

        a._dispatch = handle
        a.tp(20.5, 51, 8.5)
        a.cmd("/gamemode 0", 0.3)
        a.wait_until(lambda c: len(moves) > 40, 12)
        check(len(moves) > 40, f"only {len(moves)} moves from the zombie")
        x0, z0 = moves[5][0], moves[5][1]
        x1, z1, yaw = moves[-1]
        went = math.hypot(x1 - x0, z1 - z0)
        check(went > 2, f"the zombie walked only {went:.1f} blocks")
        # where it was heading over its last steps: a path may bend
        x2, z2 = next((x, z) for x, z, _ in reversed(moves) if math.hypot(x1 - x, z1 - z) > 0.6)
        heading = math.degrees(math.atan2(-(x1 - x2), z1 - z2))
        off = abs((yaw - heading + 180) % 360 - 180)
        check(off < 30, f"body turned to {yaw:.0f}, walking towards {heading:.0f}")
        check(heads and abs((heads[-1] - yaw + 180) % 360 - 180) < 3, f"head {heads[-3:]}, body {yaw:.0f}")
    return f"walked {went:.1f} blocks facing {yaw:.0f} degrees, head with the body"

def listen(a, wanted):
    """The raw packets of these ids, as they arrive."""
    heard = []
    take = a._dispatch

    def handle(pid, body):
        if pid in wanted:
            heard.append((pid, bytes(body)))
        return take(pid, body)

    a._dispatch = handle
    return heard


@proof("Tab complete les commandes et leurs arguments (1.8)")
def completion():
    with Arena() as w:
        a = w.a
        heard = listen(a, (0x3A,))

        def tab(text):
            del heard[:]
            a.send(0x14, enc_str(text) + b"\0")
            check(a.wait_until(lambda c: heard, 6), f"no completion for {text!r}")
            body = heard[0][1]
            count, p = dec_varint(body, 0)
            out = []
            for _ in range(count):
                word, p = dec_str(body, p)
                out.append(word)
            return out

        for text, wanted in (("/ni", []), ("/ne", ["/nether"]), ("/gamemode su", ["survival"]),
                             ("/time set n", ["noon", "night"]), ("/weather ", ["clear", "rain", "thunder"]),
                             ("/tp An", ["Anna"]), ("/summon Cam", ["camel"]),
                             ("/give diamond_pick", ["diamond_pickaxe"])):
            got = tab(text)
            if wanted or text == "/ni":
                check(all(x in got for x in wanted) and (wanted or not got), f"{text!r} gave {got[:8]}")
        check(len(tab("/")) == 107, "not every command is offered")
    return "107 commands, their words, players, mobs and items are completed"


@proof("/gamemode et /time acceptent les noms")
def command_words():
    with Arena() as w:
        a = w.a
        heard = listen(a, (0x2B, 0x03))

        def after(command, pid, read):
            del heard[:]
            a.cmd(command, 0.4)
            values = [read(b) for p, b in heard if p == pid]
            check(values, f"nothing after {command}")
            return values

        mode = lambda b: (b[0], struct.unpack_from(">f", b, 1)[0])
        for word, number in (("survival", 0), ("adventure", 2), ("spectator", 3), ("creative", 1)):
            got = after(f"/gamemode {word}", 0x2B, mode)
            check((3, float(number)) in got, f"/gamemode {word} gave {got}")
        clock = lambda b: struct.unpack_from(">q", b, 8)[0] % 24000
        for command, want in (("/time set night", 13000), ("/time set day", 1000), ("/time set 4000", 4000),
                              ("/time set midnight", 18000)):
            got = after(command, 0x03, clock)
            check(any(abs(t - want) < 100 for t in got), f"{command} gave {got}")
    return "modes and times are understood by name"

@proof("/give, /clear et /xp visent le joueur nomme")
def named_targets():
    with Arena() as w:
        a = w.a
        b = w.player("Bob")
        a.tp(3.5, 51, 3.5)
        b.tp(13.5, 51, 13.5)
        a.cmd("/gamemode 0", 0.3)
        b.cmd("/gamemode 0", 0.3)
        DIRT, holds = 3, lambda p, item: p.count(item)
        a.cmd("/give Bob 264 5", 0.3)
        check(b.wait_until(lambda c: holds(c, 264) == 5, 6), "Bob was given nothing")
        check(holds(a, 264) == 0, "the diamonds went to Anna")
        a.cmd("/give 3 7", 0.3)
        check(a.wait_until(lambda c: holds(c, DIRT) == 7, 6), "a give without a name is for oneself")
        a.cmd("/clear Bob", 0.4)
        check(b.wait_until(lambda c: holds(c, 264) == 0, 6), "Bob kept the diamonds")
        check(holds(a, DIRT) == 7, "clearing Bob emptied Anna")
        a.cmd("/clear Nobody", 0.4)
        check(holds(a, DIRT) == 7, "clearing an unknown name emptied Anna")
        a.give(36, 264, 2)
        a.cmd("/clear Anna 264", 0.4)
        check(a.wait_until(lambda c: holds(c, 264) == 0, 6), "the named item stayed")
        check(holds(a, DIRT) == 7, "naming an item cleared the rest too")
        a.cmd("/clear Anna nosuchthing", 0.4)
        check(holds(a, DIRT) == 7, "an unknown item cleared everything")
        a.cmd("/clear", 0.4)
        check(a.wait_until(lambda c: holds(c, DIRT) == 0, 6), "/clear alone clears oneself")
        mine, his = listen(a, (0x1F,)), listen(b, (0x1F,))
        levels = lambda heard: [dec_varint(body, 4)[0] for _, body in heard]
        a.cmd("/xp 5L Bob", 0.5)
        check(b.wait_until(lambda c: 5 in levels(his), 6), f"Bob has levels {levels(his)}")
        check(5 not in levels(mine), f"Anna has levels {levels(mine)}")
    return "given, cleared and levelled the player named, never the one typing"


if __name__ == "__main__":
    sys.exit(main())
