#!/usr/bin/env python3
"""Advancements (1.21.1) and achievements (1.8.9) are granted by what you do."""

from __future__ import annotations

import time

import prooflib
from prooflib import FLOOR, Arena, check, main, proof
from test_proof_modern import join

# only this file's proofs are run here, not the ones the import brought along
prooflib.PROOFS.clear()

Y = FLOOR + 1
LOG, TABLE, COBBLE = 17, 58, 4
# vanilla 1.21.1 item ids, by hand
CRAFTING_TABLE_1_21, COBBLE_1_21 = 300, 35


def progress(m):
    """The advancements a 1.21 client has been told are done."""
    done = set()
    for body in m.got(0x74):
        for name in ("story/root", "story/mine_stone", "story/enter_the_nether", "adventure/kill_a_mob",
                     "adventure/root"):
            # a done criterion: identifier, one criterion "done", achieved
            if b"minecraft:" + name.encode() + b"\x01\x04done\x01" in body:
                done.add(name)
    return done


@proof("Progrès 1.21.1 : l'arbre arrive, les objets et les gestes les donnent")
def advancements():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = join(w)
        m.command("tp Bob 12 %d 12" % Y)
        m.command("gamemode 1")
        check(m.wait(lambda: any(b[0] == 1 and b"minecraft:husbandry/root" in b for b in m.got(0x74)), 5),
              "the tree did not arrive")
        check(not progress(m), f"done before doing anything: {progress(m)}")
        m.creative(36, CRAFTING_TABLE_1_21, 1)
        check(m.wait(lambda: "story/root" in progress(m), 5), "a crafting table gives nothing")
        m.creative(37, COBBLE_1_21, 1)
        check(m.wait(lambda: "story/mine_stone" in progress(m), 5), "cobblestone gives nothing")
        check(any(b"chat.type.advancement.task" in body for _, body in m.packets), "not announced")

        a.cmd("/gamemode 1", 0.3)
        a.cmd("/summon pig", 0.5)
        pig = next(e for e in a.mobs(90))
        for _ in range(8):
            a.attack(pig["eid"])
            time.sleep(0.6)
        check("adventure/root" not in progress(m), "Bob got Anna's kill")

        w.restart()
        m = join(w)
        check(m.wait(lambda: {"story/root", "story/mine_stone"} <= progress(m), 5),
              f"forgotten after a restart: {progress(m)}")
    return "the tree is sent, a table and a cobblestone complete their nodes, announced and kept after restart"


@proof("Succès 1.8.9 : ils tombent tout seuls")
def achievements():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        # the announcement is a translation key: the helper keeps only plain text,
        # so listen to the raw packets
        heard = []
        take = a._dispatch

        def handle(pid, body):
            if pid in (0x02, 0x37):
                heard.append((pid, bytes(body)))
            return take(pid, body)

        a._dispatch = handle
        said = lambda name: any(pid == 0x02 and name.encode() in b for pid, b in heard)
        a.cmd("/gamemode 1", 0.3)
        a.give(36, LOG, 1)
        check(a.wait_until(lambda c: said("achievement.mineWood"), 6), "no mineWood")
        check(any(pid == 0x37 and b"achievement.mineWood" in b for pid, b in heard), "no toast for the client")
        a.give(37, TABLE, 1)
        check(a.wait_until(lambda c: said("achievement.buildWorkBench"), 6), "no buildWorkBench")
    return "a log then a crafting table grant Getting Wood and Benchmarking"


if __name__ == "__main__":
    main()
