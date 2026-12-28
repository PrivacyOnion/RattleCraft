#!/usr/bin/env python3
"""A bad omen brought into a village starts a raid."""

from __future__ import annotations

import time

import prooflib
from prooflib import FLOOR, Arena, check, main, proof
from test_proof_modern import join

# only this file's proofs are run here, not the ones the import brought along
prooflib.PROOFS.clear()

Y = FLOOR + 1
OMINOUS_BOTTLE, SWORD, EMERALD = 1708, 276, 388
SHARPNESS = 16


@proof("Raid : la fiole, les vagues, la victoire")
def raid():
    with Arena(size=30, at=(8, 8)) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = join(w)
        m.command("tp Bob 8 %d 14" % Y)
        m.command("gamemode 1")
        a.cmd("/difficulty 1", 0.3)          # three waves
        a.cmd("/summon villager", 0.5)
        a.cmd("/summon villager", 0.5)
        a.cmd("/gamemode 1", 0.2)
        a.give(36, OMINOUS_BOTTLE)
        a.survive()
        a.use()
        check(a.wait_until(lambda c: c.inv[36][0] <= 0, 6), f"the bottle was not drunk: {a.inv[36][:3]}")
        a.cmd("/gamemode 1", 0.3)
        a.give(36, SWORD, 1, 0, ench=[(SHARPNESS, 100)])
        before = {e["eid"] for e in a.mobs()}
        start = time.time()
        check(m.wait(lambda: m.got(0x0A), 8), "no boss bar for the 1.21 player")

        def raiders():
            # a 1.8 player sees vindicators as villagers: only the eid tells them apart
            return [e for e in a.mobs() if e["eid"] not in before]

        waves = 0
        while time.time() < start + 90 and not any("Victoire" in str(c) for c in a.chats):
            found = raiders()
            if found:
                time.sleep(1.2)
                waves += 1
                if waves == 1:
                    check(m.wait(lambda: any(k == 80 for _, k in [(0, t) for t, _ in m.ents.values()]), 4),
                          "no pillager on the 1.21 side")
                for _ in range(8):
                    left = raiders()
                    if not left:
                        break
                    for e in left:
                        at = a.ents[e["eid"]]        # stand next to it: the server checks reach
                        a.tp(round(at["x"] + 1.2, 2), round(at["y"], 2), round(at["z"], 2), 0.05)
                        a.attack(e["eid"])
                    time.sleep(0.7)
            time.sleep(0.5)
        check(any("Victoire" in str(c) for c in a.chats), f"no victory after {waves} waves: {a.chats[-6:]}")
        check(waves == 3, f"{waves} waves seen")
        check(a.wait_until(lambda c: any(s[0] == EMERALD for s in c.inv) or c.items(EMERALD), 5), "no gift")
    return "drinking the bottle among villagers brings three waves, then victory and gifts"


if __name__ == "__main__":
    main()
