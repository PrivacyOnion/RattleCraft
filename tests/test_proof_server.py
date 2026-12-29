#!/usr/bin/env python3
"""Live proofs of weather, skins, movement checks, ambient sounds and load."""
import math
import os
import socket
import struct
import threading
import time

from prooflib import FLOOR, Arena, check, dec_varint, enc_str, enc_varint, main, proof

Y = FLOOR + 1
SNOWY = (-35 * 16 + 8, 166 * 16 + 8)          # ice plains of the proof seed


def moves(a, *to, ground=True):
    a.send(0x04, struct.pack(">ddd?", *to, ground))


def corrections(a, since):
    return len(a.pos_corrections) - since


@proof("Neige qui tombe et se dépose")
def snowfall():
    x, z = SNOWY
    with Arena(size=5, at=(x, z), view_distance=3) as w:
        a = w.a
        deck = [(x + dx, Y, z + dz) for dx in range(-5, 6) for dz in range(-5, 6)]
        check(a.wait_until(lambda c: (x // 16, z // 16) in c.chunks, 8), "no chunk")
        check(set(a.chunks[(x // 16, z // 16)]["biomes"]) <= {11, 12}, "not a snowy biome")
        a.fill((x - 2, Y + 3, z - 2), (x + 2, Y + 3, z + 2), 1)          # a roof over the middle
        a.cmd("/gamerule randomTickSpeed 600")
        time.sleep(1.5)
        check(not any(a.block(*p)[0] == 78 for p in deck), "it snows under a clear sky")
        a.cmd("/weather rain 600")
        a.wait_until(lambda c: sum(c.block(*p)[0] == 78 for p in deck) >= 30, 60)
        snow = [p for p in deck if a.block(*p)[0] == 78]
        check(len(snow) >= 30, f"only {len(snow)} cells turned white")
        check(all(a.block(*p)[1] == 0 for p in snow), "1.8.9 snowfall lays a single layer")
        under = [p for p in snow if abs(p[0] - x) <= 2 and abs(p[2] - z) <= 2]
        check(not under, f"it snows under the roof: {under[:3]}")
        a.tp(8.5, 110, 8.5, 1.5)
        a.fill((3, FLOOR, 3), (13, FLOOR, 13), 1); time.sleep(3.0)
        check(not any(a.block(x2, Y, z2)[0] == 78 for x2 in range(3, 14) for z2 in range(3, 14)), "it snows on the plains")
    return f"{len(snow)} of {len(deck)} cells covered by one layer in the ice plains, none under a roof or on warm plains"


@proof("Positions des mobs : aux joueurs à portée, sans répétition")
def mob_positions():
    with Arena(size=12) as w:
        a = w.a
        bob = w.player("Bob")
        sent = lambda c, eid: c.ents.get(eid, {}).get("tps", 0)
        still = a.summon("Squid 8.5 %d 8.5" % Y, 94)["eid"]          # a squid out of water stays put
        time.sleep(1.5); seen = sent(a, still); time.sleep(3.0)
        repeats = sent(a, still) - seen
        check(1 <= repeats <= 5, f"a mob that does not move was sent {repeats} times in 3 s (30 expected before)")
        bob.tp(408.5, Y + 20, 8.5, 1.0)
        fell = a.summon("Cow 4.5 %d 4.5" % (Y + 14), 92)["eid"]
        check(a.wait_until(lambda c: c.ents[fell]["y"] < Y + 0.1, 8), "Anna does not see the cow land")
        time.sleep(1.2)
        check(sent(bob, fell) == 0, f"400 blocks away, Bob is still sent the cow {sent(bob, fell)} times")
        bob.tp(4.5, Y, 8.5)
        at = lambda c: [c.ents[fell][k] for k in "xyz"]
        check(bob.wait_until(lambda c: fell in c.ents and math.dist(at(c), at(a)) < 0.6, 3),
              f"back in range, Bob sees the cow at {at(bob)}, Anna at {at(a)}")
    return f"a still squid is sent {repeats} times in 3 s; a far player gets nothing, and the right place on coming back"


@proof("Changement de bloc : envoyé à ceux qui ont le chunk")
def block_reach():
    with Arena(size=4) as w:
        a = w.a
        bob = w.player("Bob")
        at = (3, Y, 3)
        bob.tp(408.5, Y + 20, 8.5, 1.5)
        seen = len(bob.block_log)
        a.cmd("/setblock %d %d %d 41" % at)
        check(a.wait_until(lambda c: c.block(*at)[0] == 41, 4), "Anna does not see the block")
        time.sleep(0.5)
        check(not any(p == at for _, p, _ in bob.block_log[seen:]), "400 blocks away, Bob is told of the change")
        bob.tp(4.5, Y, 8.5, 0.5)
        check(bob.wait_until(lambda c: c.block(*at)[0] == 41, 6), f"back in range, Bob sees {bob.block(*at)}")
    return "a far player is not sent the change, and finds the block with the chunk on coming back"


@proof("Réseau : un client qui ne lit plus ne fige personne")
def stalled_reader():
    with Arena(size=4) as w:
        a = w.a
        # Bob logs in with a small receive buffer and never reads anything.
        bob = socket.socket()
        bob.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        bob.connect((a.host, a.port))
        frame = lambda body: enc_varint(len(body)) + body
        bob.sendall(frame(enc_varint(0) + enc_varint(47) + enc_str(a.host) + struct.pack(">H", a.port) + enc_varint(2)))
        bob.sendall(frame(enc_varint(0) + enc_str("Bob")))
        stop = threading.Event()
        def alive():              # "on ground" packets, so Bob is not timed out
            while not stop.wait(1):
                try:
                    bob.sendall(frame(enc_varint(0) + enc_varint(3) + b"\x01"))
                except OSError:
                    return
        threading.Thread(target=alive, daemon=True).start()
        try:
            time.sleep(2)
            a.cmd("/tp Bob 8 %d 8" % (Y + 40), 0.5)
            # Far more block changes than the sockets can hold for him
            # (about 10 MB: a /fill sends one packet of 4 bytes a block).
            for i in range(120):
                a.chat("/fill 0 %d 0 31 %d 31 %d" % (Y + 10, Y + 29, 1 if i % 2 == 0 else 20))
                time.sleep(0.1)
            mark = "fin du flot"
            a.chat(mark)
            check(a.wait_until(lambda c: any(mark in m for m in c.chats[-20:]), 60),
                  "the server stops answering Anna while Bob does not read")
            times = lambda c: sum(1 for e in c.events[since:] if e[0] == 0x03)
            since = len(a.events)      # time updates come from the tick
            check(a.wait_until(lambda c: times(c) >= 2, 6), "the tick stops while Bob does not read")
        finally:
            stop.set(); bob.close()
    return "2.4 million block changes queued for a client that reads nothing: the others are still served"


@proof("/fill : rapide, groupé, et le monde réagit toujours")
def grouped_fill():
    with Arena(size=20) as w:
        a = w.a
        def filled(command, most=5.0):
            n = len(a.chats); start = time.monotonic()
            a.chat(command)
            check(a.wait_until(lambda c: any("Fill" in m for m in c.chats[n:]), 60), "no answer to " + command)
            took = time.monotonic() - start
            check(took < most, f"{command} took {took:.1f} s")
            return took
        since = len(a.events); log = len(a.block_log)
        filled(f"/fill 0 {Y + 20} 0 31 {Y + 49} 31 1")
        air = filled(f"/fill 0 {Y + 20} 0 31 {Y + 49} 31 0")
        check(a.wait_until(lambda c: len(c.block_log) - log >= 2 * 32 * 30 * 32, 10),
              f"{len(a.block_log) - log} blocks announced")
        singles = sum(1 for e in a.events[since:] if e[0] == 0x23)
        check(singles < 3000, f"{singles} single block packets for two fills")
        # Sand above nothing falls, a torch whose floor goes drops, redstone follows.
        filled(f"/fill 2 {Y + 3} 2 3 {Y + 3} 3 12")
        check(a.wait_block((2, Y, 2), 12, 8), f"the sand did not fall: {a.block(2, Y, 2)}")
        a.cmd(f"/fill 6 {Y} 6 8 {Y} 6 1"); a.cmd(f"/fill 6 {Y + 1} 6 8 {Y + 1} 6 50 5")
        check(a.wait_block((7, Y + 1, 6), 50, 5), "no torch")
        filled(f"/fill 6 {Y} 6 8 {Y} 6 0")
        check(a.wait_block((7, Y + 1, 6), 0, 5), "the torch stays in the air")
        a.cmd(f"/fill 10 {Y} 10 14 {Y} 10 55"); a.cmd(f"/fill 10 {Y} 11 14 {Y} 11 123")
        filled(f"/fill 9 {Y} 10 9 {Y} 10 152")
        check(a.wait_block((12, Y, 11), 124, 5), f"the lamp stays off: {a.block(12, Y, 11)}")
        filled(f"/fill 9 {Y} 10 9 {Y} 10 0")
        check(a.wait_block((12, Y, 11), 123, 8), f"the lamp stays on: {a.block(12, Y, 11)}")
    return f"30,720 blocks cleared in {air:.2f} s, in grouped packets; sand, torches and redstone still react"


@proof("/loopspawn, /tpsbar et /profiler")
def monitoring():
    with Arena(size=12) as w:
        a = w.a
        since = time.monotonic()
        a.chat("/loopspawn pig 60")
        pigs = lambda c: len(c.mobs(90, since=since))
        check(a.wait_until(lambda c: pigs(c) == 60, 10), f"{pigs(a)} pigs of 60")
        a.cmd("/loopspawn dodo 3", 0.3)
        check(any("Usage: /loopspawn" in m for m in a.chats[-3:]), a.chats[-3:])
        a.cmd("/tpsbar", 0.2)
        check(a.wait_until(lambda c: any("MSPT" in m for m in c.chats[-5:]), 5), "no TPS bar")
        a.cmd("/profiler start 5", 0.3)
        a.cmd("/fill 2 %d 2 4 %d 4 46" % (Y + 8, Y + 10), 0.2)
        a.cmd("/fill 1 %d 2 1 %d 2 152" % (Y + 8, Y + 8), 0.2)
        time.sleep(1); a.tp(900.5, Y + 40, 900.5)  # new terrain to generate
        check(a.wait_until(lambda c: any("Profiling complete" in m for m in c.chats[-60:]), 15), "no report")
        folder = os.path.join(w.srv.tmpdir, "profils")
        report = open(os.path.join(folder, os.listdir(folder)[0])).read()
        for part in ("TPS", "TNT explosions", "Mob AI", "Terrain generation", "Slowest ticks"):
            check(part in report, f"'{part}' missing from the report")
    return "60 pigs spawned over several ticks, the TPS bar shows, and the profile names where the time went"


@proof("English server messages and legacy command aliases")
def english_messages():
    with Arena(size=4) as w:
        a = w.a
        def expect(player, command, phrase):
            start = len(player.chats)
            player.chat(command)
            check(player.wait_until(lambda c: any(phrase in m for m in c.chats[start:]), 6),
                  f"{command}: expected {phrase!r}, got {player.chats[start:]}")

        guest = w.player("Guest")
        check(a.wait_until(lambda c: "Guest joined the game" in c.chats, 6), a.chats[-5:])
        for command in ("/inventory", "/inventaire"):
            expect(a, command, "Inventory:")
        for command in ("/help", "/aide"):
            expect(a, command, "Commands: /help /tp /give /inventory")
        expect(a, "/moon", "Moon phase:")
        expect(a, "/ignore Guest", "You are now ignoring Guest")
        expect(a, "/ignore Guest", "You are no longer ignoring Guest")
        expect(guest, "/save-all", "Permission denied")
        expect(guest, "/tell Anna salut", "You whisper to Anna: salut")
        check(a.wait_until(lambda c: "Guest whispers to you: salut" in c.chats, 6), a.chats[-5:])
        expect(a, "/save-all", "World saved")
    return "English feedback, original player text, English help and compatible aliases"


@proof("Édition façon WorldEdit (//set, //copy, //paste, //undo, hache)")
def worldedit():
    with Arena(size=20) as w:
        a = w.a
        def say(command, expect):
            n = len(a.chats); a.chat(command)
            check(a.wait_until(lambda c: any(expect in m for m in c.chats[n:]), 15),
                  f"{command}: {a.chats[n:]}")
        h = Y + 8
        is_block = lambda pos, bid, meta=None: check(a.wait_block(pos, bid, 6, meta=meta),
                                                      f"{pos}: {a.block(*pos)}, not {bid}")
        say(f"//pos1 2 {h} 2", "Corner 1")
        say(f"//pos2 5 {h + 2} 4", "36 blocks")
        say("//size", "4 x 3 x 3")
        say("//set stone", "Changed 36 block(s)")
        is_block((5, h + 2, 4), 1)
        say("//replace stone wool:14", "Replaced 36 block(s)")
        is_block((2, h, 2), 35, 14)
        say("//walls glass", "Changed")
        is_block((3, h + 1, 3), 35)
        is_block((2, h + 1, 3), 20)
        say("//undo", "Restored"); is_block((2, h + 1, 3), 35)
        say("//redo", "Restored"); is_block((2, h + 1, 3), 20)
        # A stair copied and turned a quarter still faces the right way.
        say(f"//pos1 10 {h} 10", "Corner 1"); say(f"//pos2 10 {h} 10", "Corner 2")
        say("//set 53", "1 block(s)")          # ascends east
        a.tp(10.5, h, 8.5)
        say("//copy", "1 block(s) copied")     # two blocks south of the player
        say("//rotate 90", "Rotated")
        say("//paste", "Pasted 1 block(s)")
        is_block((8, h, 8), 53, 2)            # two blocks west, ascends south
        say(f"//pos1 14 {h} 2", "Corner 1"); say(f"//pos2 14 {h} 2", "Corner 2")
        say("//set sand", "1 block(s)")
        time.sleep(1)
        is_block((14, h, 2), 12)              # edits do not fall
        say("//sphere 41 3", "Placed")
        # The wooden axe: left click marks a corner and breaks nothing.
        a.tp(4.5, Y, 8.5); a.give(36, 271); a.hold(0)
        n = len(a.chats); a.dig(0, 4, FLOOR, 9, 1)
        check(a.wait_until(lambda c: any("Corner 1: 4" in m for m in c.chats[n:]), 5), a.chats[n:])
        is_block((4, FLOOR, 9), 1)
        n = len(a.chats); a.use_on((6, FLOOR, 9))
        check(a.wait_until(lambda c: any("Corner 2: 6" in m for m in c.chats[n:]), 5), a.chats[n:])
    return "selection by command and axe, set, replace, walls, undo, redo, copy, turned paste, sphere"


@proof("Commandes piégées : message géant, division qui débordait")
def hostile_commands():
    with Arena(size=8) as w:
        a = w.a
        n = len(a.chats)
        a.chat("/me " + "\u00a70a" * 4000)
        a.chat("/me fin")
        check(a.wait_until(lambda c: any("fin" in m for m in c.chats[n:]), 8), "no answer")
        longest = max(len(m) for m in a.chats[n:])
        check(longest < 1000, f"a message of {longest} characters was sent to everyone")
        a.cmd("/scoreboard objectives add o dummy")
        a.cmd("/scoreboard players set x o -2147483648"); a.cmd("/scoreboard players set y o -1")
        a.cmd("/scoreboard players operation x o /= y o")
        a.cmd("/scoreboard players operation x o %= y o")
        n = len(a.chats); a.chat("/me toujours")
        check(a.wait_until(lambda c: any("toujours" in m for m in c.chats[n:]), 8), "the server is gone")
    return "a huge /me is cut short and MIN / -1 does not stop the server"


@proof("Portée : ni minage ni coup à l'autre bout du monde, bedrock intacte")
def reach():
    with Arena(size=30) as w:
        a = w.a
        a.tp(2.5, Y, 2.5); a.setblock(25, Y, 25, 1); time.sleep(0.3)
        a.dig(0, 25, Y, 25); time.sleep(0.5)
        check(a.block(25, Y, 25)[0] == 1, "a block 32 away was broken")
        a.cmd("/summon Pig 25 %d 25" % Y, 0.6)
        a.wait_until(lambda c: c.mobs(90), 5.0); pig = a.mobs(90)[0]
        for _ in range(6):
            a.attack(pig["eid"]); time.sleep(0.6)
        check("gone" not in a.ents[pig["eid"]], "a pig 32 away was killed")
        a.setblock(4, Y, 2, 7); a.put(36, (327, 1, 0, b"")); a.hold(0)     # a lava bucket
        a.use_on((4, Y - 1, 2)); time.sleep(0.5)
        check(a.block(4, Y, 2)[0] == 7, f"lava replaced bedrock: {a.block(4, Y, 2)}")
    return "a block, a pig and bedrock are all still there"


@proof("Creeper : cratère sur place, rien avec mobGriefing=false ; la perle reste hors du mur")
def griefing_and_pearl():
    with Arena(size=10, difficulty=2) as w:
        a = w.a; a.cmd("/gamerule mobGriefing false", 0.3); time.sleep(5.5)
        a.tp(2.5, Y, 2.5); a.fill((8, Y, -2), (8, Y + 3, 6), 1)
        a.give(36, 368, 1); a.hold(0); a.survive(); a.cmd("/effect Anna resistance 60 4", 0.3)
        a.look(-90, 0); a.use(); time.sleep(2.0)
        x, y, z = a.pos
        check(x > 4, f"the pearl did not carry the player: {a.pos}")
        for up in (0, 1):
            spot = (int(x // 1), int(y // 1) + up, int(z // 1))
            check(a.block(*spot)[0] == 0, f"the player is inside a block at {spot}: {a.block(*spot)}")
        holes = lambda: [(bx, bz) for bx in range(-2, 7) for bz in range(-2, 7) if a.block(bx, FLOOR, bz)[0] != 1]
        def blown_up():
            a.cmd("/gamemode 1", 0.2); a.tp(2.5, Y, 2.5); creeper = a.summon("Creeper", 50); a.survive()
            a.wait_until(lambda c: "gone" in c.ents[creeper["eid"]], 20)
            check("gone" in a.ents[creeper["eid"]], "the creeper never exploded")
            time.sleep(0.5)
        blown_up()
        check(not holes(), f"mobGriefing=false, yet the creeper broke the floor at {holes()[:6]}")
        a.cmd("/gamemode 1", 0.2); a.cmd("/gamerule mobGriefing true", 0.3)
        blown_up()
        check(holes(), "the creeper left no crater where it stood")
    return "a creeper craters the floor only with mobGriefing, and the pearl stops in front of the wall"


@proof("Skins des joueurs")
def skins():
    with Arena(size=8) as w:
        a = w.a
        bob = w.player("Bob")
        parts = lambda c, who: c.ents.get(who.eid, {}).get("meta", {}).get(10)
        bob.send(0x15, enc_str("fr_FR") + bytes([8, 0, 1, 0x15]))
        check(a.wait_until(lambda c: parts(c, bob) == 0x15, 4), f"Anna sees Bob's skin parts as {parts(a, bob)}")
        cleo = w.player("Cleo")
        check(cleo.wait_until(lambda c: parts(c, bob) == 0x15, 4), f"a newcomer sees {parts(cleo, bob)}")
        bob.send(0x15, enc_str("fr_FR") + bytes([8, 0, 1, 0x7F]))
        check(a.wait_until(lambda c: parts(c, bob) == 0x7F, 4), "a change is not passed on")
        check(a.ents[bob.eid]["type"] == "player", "no player entity")
    return "the shown skin parts (hat, sleeves, cape) reach those online, newcomers and later changes"


@proof("Anti-triche / validation des mouvements")
def anticheat():
    with Arena(size=24) as w:
        a = w.a; a.tp(8.5, Y, 8.5); a.survive(); time.sleep(0.5)
        n = len(a.pos_corrections)
        a.walk(9.75, 8.5)
        time.sleep(0.4)
        check(corrections(a, n) == 0, "an ordinary walk is rejected")
        a.ticking = False        # from here the test writes the movement packets
        moves(a, 28.5, Y, 8.5); time.sleep(0.6)
        check(corrections(a, n) >= 1, "a 18-block leap in one packet is accepted")
        check(math.dist(a.pos, (9.75, Y, 8.5)) < 1, f"put back at {a.pos}")
        bob = w.player("Bob")
        a.cmd(f"/tp Anna 9.75 {Y} 8.5", 0.6)
        seen = lambda c: c.ents.get(a.eid)
        check(bob.wait_until(seen, 3), "Bob does not see Anna")
        check(math.dist((bob.ents[a.eid]["x"], bob.ents[a.eid]["z"]), (9.75, 8.5)) < 2, "others saw the cheated position")
        kicked = False
        since = time.monotonic()
        for _ in range(130):
            try:
                moves(a, 9.75, Y + 8, 8.5, ground=False)
            except OSError:
                kicked = True
                break
            if any(pid == 0x40 for pid, _ in a.events):
                kicked = True
                break
            time.sleep(0.05)
        check(kicked or a.wait_until(lambda c: any(pid == 0x40 for pid, _ in c.events), 2), "hovering in survival is tolerated")
        reason = next((data for pid, data in a.events if pid == 0x40), b"")
        check(b"Flying" in reason, f"kicked for {reason[:60]}")
    return "walking passes, an 18-block leap is undone, hovering 4 s in survival gets the player kicked for flying"


@proof("Sons d'ambiance, grottes, Nether")
def ambience():
    with Arena(size=6, spawn_monsters="true", difficulty=2) as w:
        a = w.a
        bob = w.player("Bob")
        a.tp(8.5, 30, 8.5, 0.5)
        a.fill((5, 28, 5), (11, 34, 11), 1); a.fill((6, 29, 6), (10, 33, 10), 0)       # a sealed dark room
        a.tp(8.5, 29, 8.5, 0.5)
        bob.tp(72.5, 30, 72.5, 0.5)
        bob.fill((69, 28, 69), (75, 34, 75), 89); bob.fill((70, 29, 70), (74, 33, 74), 0)  # the same, lit
        bob.tp(72.5, 29, 72.5, 1.0)
        since = time.monotonic()
        a.wait_until(lambda c: c.heard("ambient.cave.cave", since), 40)
        check(a.heard("ambient.cave.cave", since), "no cave sound in the dark")
        time.sleep(1.0)
        check(not bob.heard("ambient.cave.cave", since), "a lit room sounds like a dark cave")
        a.cmd("/nether", 1.5)
        since = time.monotonic()
        a.wait_until(lambda c: c.heard("ambient.cave.cave", since) or c.heard("mob.ghast", since) or c.heard("mob.zombiepig", since), 40)
        nether = sorted({s[1] for s in a.sound_log if s[0] >= since and ("mob." in s[1] or "ambient." in s[1])})
        check(nether, "the Nether is silent")
    return f"cave ambience in a dark room and not in a lit one; in the Nether: {', '.join(nether)}"


@proof("Performance : tick 20 TPS, IA mobs parallèle, ECS")
def load():
    with Arena(size=28, spawn_monsters="true", difficulty=2) as w:
        a = w.a
        others = [w.player("Bob"), w.player("Cleo")]
        for i, p in enumerate(others):
            p.tp(-10.5 + 30 * i, Y, -8.5)
        for i in range(300):
            kind = ("Cow", "Pig", "Sheep", "Chicken", "Zombie", "Skeleton")[i % 6]
            a.chat(f"/summon {kind} {-16 + i % 25 * 2} {Y} {-14 + i // 25 * 4}")
            if i % 20 == 19:
                time.sleep(0.1)
        a.wait_until(lambda c: len(c.mobs()) >= 250, 30)
        alive = len(a.mobs())
        check(alive >= 250, f"only {alive} mobs")
        time.sleep(8)
        mark = len(a.chats)
        a.cmd("/tps", 1.0)
        report = next(c for c in a.chats[mark:] if "TPS" in c)
        tps = float(report.split("TPS:")[1].split("|")[0])
        mspt = float(report.split("MSPT:")[1].split("ms")[0])
        check(tps >= 19.5 and mspt < 50, report)
    return f"{alive} live mobs and 3 players: {report}"


if __name__ == "__main__":
    main()
