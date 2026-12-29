#!/usr/bin/env python3
"""Rattlestone v21: commandes branchees + restauration joueur.

Instance fraiche dediee uniquement:
    python3 test_v21.py <port != 25566>
"""
import os
import struct
import sys
import time

if len(sys.argv) < 2 or not sys.argv[1].isdigit():
    print("usage: python3 test_v21.py <port != 25566>")
    sys.exit(2)
if int(sys.argv[1]) == 25566:
    print("refus: 25566 = serveur partage")
    sys.exit(2)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t

RESULTS = []
SUFFIX = os.environ.get("RATTLESTONE_TEST_SUFFIX") or str(int(time.time()) % 100000)
NAME = "V21" + SUFFIX
NAME2 = "W21" + SUFFIX


def run(name, fn):
    try:
        ok, detail = fn()
    except Exception as exc:
        ok, detail = False, repr(exc)
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} — {detail}")


def chats(client, mark):
    out = []
    for pid, payload in client.events_since(mark):
        if pid == 0x02:
            try:
                raw, _ = t.parse_string(payload, 0)
                out.append(t.chat_text(raw))
            except Exception:
                pass
    return out


def command(client, text, needle, timeout=4.0):
    mark = client.snapshot()
    client.send_chat(text)
    ok = client.wait_until(
        lambda c: any(needle in x for x in chats(c, mark)), timeout)
    return ok, str(chats(client, mark)[-4:])


def join_gamemode(client):
    for pid, payload in client.events:
        if pid == 0x01 and len(payload) > 4:
            return payload[4]
    return None


def main():
    a = t.Client(NAME).login(timeout=10)
    ok = a.wait_until(
        lambda c: c.eid is not None and len(c.chunks) >= 9
        and c.position_look is not None, 10)
    run("login+chunks", lambda: (ok, f"eid={a.eid} chunks={len(a.chunks)}"))
    if not ok:
        print("0/1")
        return 1
    px, py, pz = a.position_look
    bx, by, bz = int(px) + 3, int(py), int(pz) + 3

    run("defaultgamemode survival",
        lambda: command(a, "/defaultgamemode survival",
                        "Default game mode: 0"))
    run("scoreboard objectif trigger",
        lambda: command(
            a, "/scoreboard objectives add v21trig trigger V21",
            "Created objective v21trig"))
    run("trigger refuse avant enable",
        lambda: command(a, "/trigger v21trig add 5", "not enabled"))
    run("scoreboard players enable",
        lambda: command(
            a, f"/scoreboard players enable {NAME} v21trig",
            "Enabled trigger v21trig"))
    run("trigger add applique",
        lambda: command(a, "/trigger v21trig add 5",
                        "Trigger v21trig = 5"))
    run("trigger desactive apres usage",
        lambda: command(a, "/trigger v21trig add 1", "not enabled"))

    a.send_chat(f"/setblock {bx} {by} {bz} 1")
    time.sleep(0.4)
    run("testforblock nom vanilla",
        lambda: command(
            a, f"/testforblock {bx} {by} {bz} minecraft:stone",
            "Testforblock passed"))
    run("testforblocks all",
        lambda: command(
            a,
            f"/testforblocks {bx} {by} {bz} {bx} {by} {bz} "
            f"{bx} {by} {bz} all",
            "1/1 matching blocks"))
    run("execute detect vrai",
        lambda: command(
            a,
            f"/execute @s ~ ~ ~ detect {bx} {by} {bz} stone 0 "
            "say V21DETECTOK",
            "V21DETECTOK"))
    run("execute detect faux bloque",
        lambda: command(
            a,
            f"/execute @s ~ ~ ~ detect {bx} {by} {bz} dirt 0 "
            "say V21DETECTBAD",
            "condition not met"))
    run("blockdata NBT merge",
        lambda: command(
            a, f'/blockdata {bx} {by} {bz} {{CustomName:"V21",Count:3}}',
            "2 NBT key(s)"))
    run("entitydata NBT merge",
        lambda: command(
            a, f'/entitydata @s {{CustomName:"V21",Silent:1b}}',
            "1 target(s)"))
    run("debug start",
        lambda: command(a, "/debug start", "Debug profiling started"))
    run("debug stop rapport",
        lambda: command(a, "/debug stop", "Debug profile:"))
    run("publish port explicite",
        lambda: command(a, "/publish 25621", "World published on port"))

    b = t.Client(NAME2).login(timeout=10)
    okb = b.wait_until(lambda c: c.eid is not None and len(c.chunks) >= 9, 10)
    run("nouveau joueur defaultgamemode survival",
        lambda: (okb and join_gamemode(b) == 0,
                 f"gamemode={join_gamemode(b)} chunks={len(b.chunks)}"))
    run("spreadplayers deux joueurs",
        lambda: command(
            a,
            f"/spreadplayers {int(px)} {int(pz)} 4 16 false "
            f"{NAME} {NAME2}",
            "spread 2 player(s)"))

    # Restauration: position + gamemode apres deconnexion/reconnexion.
    a.send_chat("/gamemode 0")
    time.sleep(0.3)
    a.send_chat("/tp 123.5 90 234.5")
    a.wait_until(
        lambda c: c.position_look is not None
        and abs(c.position_look[0] - 123.5) < 0.01, 4)
    a.send_chat("/save-all")
    time.sleep(0.5)
    a.close()
    b.close()
    time.sleep(1.0)
    a2 = t.Client(NAME).login(timeout=10)
    ok2 = a2.wait_until(
        lambda c: c.position_look is not None and len(c.chunks) >= 9, 10)
    pos = a2.position_look or (0, 0, 0)
    run("restauration position+gamemode reconnexion",
        lambda: (ok2 and abs(pos[0] - 123.5) < 0.01
                 and abs(pos[2] - 234.5) < 0.01
                 and join_gamemode(a2) == 0,
                 f"pos={pos} gamemode={join_gamemode(a2)} "
                 f"chunks={len(a2.chunks)}"))
    a2.close()

    print(f"\n{sum(RESULTS)}/{len(RESULTS)} PASS")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
