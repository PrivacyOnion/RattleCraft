#!/usr/bin/env python3
"""Rattlestone v22: modes vanilla construction/affichage.

Instance fraiche dediee uniquement:
    python3 test_v22.py <port != 25566>
"""
import os
import sys
import time

if len(sys.argv) < 2 or not sys.argv[1].isdigit() \
        or int(sys.argv[1]) == 25566:
    print("usage: python3 test_v22.py <port != 25566>")
    sys.exit(2)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t
from test_v21 import RESULTS, command, run


def main():
    name = "V22" + (os.environ.get("RATTLESTONE_TEST_SUFFIX") or str(int(time.time()) % 100000))
    a = t.Client(name).login(timeout=10)
    ok = a.wait_until(
        lambda c: c.eid is not None and len(c.chunks) >= 9
        and c.position_look is not None, 10)
    run("login+chunks", lambda: (ok, f"chunks={len(a.chunks)}"))
    if not ok:
        return 1
    px, py, pz = a.position_look
    x, y, z = int(px) + 5, int(py) + 2, int(pz) + 5

    run("setblock nom+keep pose",
        lambda: command(a, f"/setblock {x} {y} {z} stone 0 keep",
                        "Placed block 1"))
    run("setblock keep refuse remplace",
        lambda: command(a, f"/setblock {x} {y} {z} dirt 0 keep",
                        "Setblock keep"))
    run("setblock destroy remplace",
        lambda: command(a, f"/setblock {x} {y} {z} dirt 0 destroy",
                        "Placed block 3"))
    run("fill hollow 3x3x3",
        lambda: command(
            a,
            f"/fill {x+2} {y} {z} {x+4} {y+2} {z+2} "
            "minecraft:glass 0 hollow",
            "Fill: 27 block(s)"))
    run("fill replace filtre dirt",
        lambda: command(
            a,
            f"/fill {x} {y} {z} {x} {y} {z} stone 0 replace dirt",
            "Fill: 1 block(s)"))
    run("clone masked",
        lambda: command(
            a,
            f"/clone {x} {y} {z} {x+4} {y+2} {z+2} "
            f"{x+8} {y} {z} masked normal",
            "mode masked/normal"))
    run("clone chevauchement refuse sans force",
        lambda: command(
            a,
            f"/clone {x} {y} {z} {x+2} {y+2} {z+2} "
            f"{x+1} {y} {z} replace normal",
            "force required"))
    run("fill volume >32768 refuse",
        lambda: command(
            a, "/fill 0 0 0 40 40 40 stone 0 replace",
            "volume 68921 > 32768"))
    run("achievement give cible",
        lambda: command(
            a, f"/achievement give achievement.mineWood {name}",
            "Achievement give: 1"))
    run("achievement take cible",
        lambda: command(
            a, f"/achievement take achievement.mineWood {name}",
            "Achievement take: 1"))
    run("title times cible",
        lambda: command(a, "/title @s times 10 70 20",
                        "Title command times sent"))
    run("title JSON cible",
        lambda: command(
            a, '/title @s title {"text":"V22"}',
            "Title command title sent"))
    run("title times action protocole 2",
        lambda: (any(pid == 0x45 and payload[:1] == b"\x02"
                     for pid, payload in a.events),
                 "0x45 action=2"))
    run("title actionbar chat type 2",
        lambda: command(
            a, '/title @s actionbar {"text":"V22BAR"}',
            "Title command actionbar sent"))
    run("tellraw JSON cible",
        lambda: command(
            a, '/tellraw @s {"text":"V22RAW"}',
            "Sent raw message"))
    run("particle nom vanilla",
        lambda: command(
            a,
            f"/particle flame {x} {y+1} {z} 0 0 0 0.1 25",
            "Particle 26 x25"))
    run("playsound cible+volume+pitch",
        lambda: command(
            a,
            f"/playsound random.levelup @s {x} {y} {z} 1.0 1.5",
            "Played sound random.levelup"))
    a.close()
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} PASS")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
