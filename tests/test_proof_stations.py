#!/usr/bin/env python3
"""The function blocks of 1.14 to 1.21 do their job when clicked."""

from __future__ import annotations

import os
import time

import prooflib
from prooflib import FLOOR, Arena, EMPTY, check, main, proof
from test_proof_modern import join

# only this file's proofs are run here, not the ones the import brought along
prooflib.PROOFS.clear()

NEWER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "newer.txt")


def state(block, meta=0):
    """The 1.21.1 state of one of the newer blocks: a 1.8.9 player only sees a look-alike."""
    with open(NEWER) as table:
        for line in table:
            f = line.split(" ")
            if f[0] == str(block):
                return dict(pair.split("=") for pair in f[12].split(","))[str(meta)]


def sees(m, pos, block, meta=0, seconds=6.0):
    want = int(state(block, meta))
    check(m.wait(lambda: m.block(*pos) == want, seconds), f"block at {pos} is state {m.block(*pos)}, expected {want}")

Y = FLOOR + 1
COMPOSTER, CAMPFIRE, ANCHOR, BUSH = 764, 743, 769, 745
GRINDSTONE, STONECUTTER = 737, 739
STRIPPED_OAK_LOG, WEATHERED_COPPER, OXIDIZED_COPPER, WAXED_WEATHERED_COPPER = 274, 419, 420, 444
PUMPKIN_PIE, RAW_PORK, COOKED_PORK, BONE_MEAL, FLINT_AND_STEEL = 400, 319, 320, 351, 259
IRON_AXE, IRON_SHOVEL, GLOWSTONE, DIAMOND_SWORD, STONE = 258, 256, 89, 276, 1
APPLE, HONEYCOMB = 260, 1660


def held(a):
    return a.inv[36]


def fetch(a, pos):
    """Walk over what a block just dropped."""
    time.sleep(0.3)
    a.tp(pos[0] + 0.5, pos[1] + 1, pos[2] + 0.5)


def station(w, block, meta=0, x=10, z=8):
    """Place a block for Anna and a 1.21.1 player who watches its state."""
    a = w.a
    a.tp(x - 1.5, Y, z + 0.5)
    m = join(w)
    a.setblock(x, Y, z, block, meta)
    sees(m, (x, Y, z), block, meta)
    return (x, Y, z), m


def total(a, item, meta=None):
    return a.count(item, meta)


@proof("Composteur : sept tartes font de la poudre d'os")
def composter():
    with Arena() as w:
        a = w.a
        pos, m = station(w, COMPOSTER)
        a.cmd("/clear", 0.3)
        a.give(36, PUMPKIN_PIE, 10)
        a.survive()
        for _ in range(7):
            a.use_on(pos)
        sees(m, pos, COMPOSTER, 8)                           # ready a second after the seventh level
        check(held(a)[:2] == (PUMPKIN_PIE, 3), f"10 pies, 7 composted, holding {held(a)[:2]}")
        a.use_on(pos)
        sees(m, pos, COMPOSTER, 0)
        fetch(a, pos)
        a.wait_until(lambda c: total(c, BONE_MEAL, 15) == 1, 6.0)
        check(total(a, BONE_MEAL, 15) == 1, "no bone meal picked up")
    return "seven pies fill it, a click gives one bone meal and empties it"


@proof("Feu de camp : la viande crue cuit, éteint par la pelle et rallumé")
def campfire():
    with Arena() as w:
        a = w.a
        pos, m = station(w, CAMPFIRE)
        a.cmd("/clear", 0.3)
        a.give(36, IRON_SHOVEL)
        a.use_on(pos)
        sees(m, pos, CAMPFIRE, 4)
        a.give(36, RAW_PORK, 6)
        a.survive()
        a.use_on(pos)
        check(held(a)[:2] == (RAW_PORK, 6), "an unlit campfire took the meat")
        a.cmd("/gamemode 1", 0.3); a.give(36, FLINT_AND_STEEL); a.use_on(pos)
        sees(m, pos, CAMPFIRE, 0)
        a.give(36, RAW_PORK, 6); a.survive()
        for _ in range(5):
            a.use_on(pos)
        check(held(a)[:2] == (RAW_PORK, 2), f"a campfire holds four, holding {held(a)[:2]}")
        start = time.monotonic()
        check(a.wait_until(lambda c: c.items(COOKED_PORK), 40.0) or a.items(COOKED_PORK), "nothing came off the fire in 40 s")
        took = time.monotonic() - start
        time.sleep(0.5)
        fetch(a, pos)
        a.wait_until(lambda c: total(c, COOKED_PORK) == 4, 6.0)
        check(total(a, COOKED_PORK) == 4, f"{total(a, COOKED_PORK)} cooked after {took:.0f} s")
        check(took > 25, f"cooked in {took:.0f} s, vanilla takes 30")
    return f"four porkchops cooked in {took:.0f} s; shovel and flint turn it off and on"


@proof("Hache et rayon de miel : écorcer, gratter et cirer")
def axe():
    with Arena() as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = join(w)
        a.setblock(10, Y, 8, 17, 4); a.setblock(10, Y, 10, OXIDIZED_COPPER)
        sees(m, (10, Y, 10), OXIDIZED_COPPER)
        a.give(36, IRON_AXE)
        a.use_on((10, Y, 8))
        sees(m, (10, Y, 8), STRIPPED_OAK_LOG, 4)               # keeps lying along x
        a.use_on((10, Y, 10))
        sees(m, (10, Y, 10), WEATHERED_COPPER)
        a.give(36, HONEYCOMB, 3); a.survive(); a.use_on((10, Y, 10))
        sees(m, (10, Y, 10), WAXED_WEATHERED_COPPER)
        check(held(a)[1] == 2, f"the wax was not used up: {held(a)[:2]}")     # seen as paper by 1.8
        a.cmd("/gamemode 1", 0.3); a.give(36, IRON_AXE); a.use_on((10, Y, 10))
        sees(m, (10, Y, 10), WEATHERED_COPPER)
    return "a log loses its bark, copper is scraped, waxed and unwaxed"


@proof("Buisson de baies : on cueille, il repousse depuis le début")
def berries():
    with Arena() as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = join(w)
        a.setblock(10, Y - 1, 8, 3); a.setblock(10, Y, 8, BUSH, 3)
        sees(m, (10, Y, 8), BUSH, 3)
        a.cmd("/clear", 0.3)
        a.use_on((10, Y, 8))
        sees(m, (10, Y, 8), BUSH, 1)
        fetch(a, (10, Y - 1, 8))
        a.wait_until(lambda c: total(c, APPLE) >= 2, 6.0)     # a 1.8 player sees a berry as an apple
        check(total(a, APPLE) in (2, 3), f"{total(a, APPLE)} berries")
    return f"{total(a, APPLE)} berries picked, the bush stays"


@proof("Ancre de réapparition : elle explose hors du Nether")
def anchor():
    with Arena() as w:
        a = w.a
        pos, m = station(w, ANCHOR)
        a.give(36, GLOWSTONE, 8)
        a.survive(); a.use_on(pos)
        sees(m, pos, ANCHOR, 1)
        check(held(a)[:2] == (GLOWSTONE, 7), f"glowstone not used: {held(a)[:2]}")
        a.cmd("/gamemode 1", 0.3); a.cmd("/clear", 0.3)
        a.use_on(pos)
        check(m.wait(lambda: m.block(*pos) == 0, 6), "the anchor did not explode")
    return "glowstone charges it, and using it in the Overworld blows it up"


@proof("Meule : deux épées usées en une réparée, sans enchantement")
def grindstone():
    with Arena() as w:
        a = w.a
        pos, m = station(w, GRINDSTONE)
        a.cmd("/clear", 0.3)
        a.give(36, DIAMOND_SWORD, 1, 1000, ench=[(16, 3)]); a.give(37, DIAMOND_SWORD, 1, 1200)
        a.survive()
        a.open(pos, "minecraft:anvil")
        a.click(30); a.click(0); a.settle()
        lone = a.win[2][2]
        check(lone[0] == DIAMOND_SWORD and b"ench" not in lone[3], f"one enchanted sword gives {lone[:3]} {lone[3]!r}")
        a.click(31); a.click(1); a.settle()
        out = a.win[2][2]
        # 561 + 361 uses left, plus 5 % of 1561, is 1000 left: 561 worn
        check(out[:3] == (DIAMOND_SWORD, 1, 561) and b"ench" not in out[3], f"two swords give {out[:3]}")
        a.click(2); a.click(30); a.settle()
        check(a.win[2][0][0] <= 0 and a.win[2][1][0] <= 0, f"the inputs are still there: {a.win[2][:2]}")
        a.close_window(); time.sleep(0.3)
        check(total(a, DIAMOND_SWORD) == 1, f"{total(a, DIAMOND_SWORD)} swords after grinding two into one")
    return "Sharpness III comes off, two worn swords become one with 1000 uses left"


@proof("Tailleur de pierre : un joueur 1.8.9 choisit sa coupe")
def stonecutter_old():
    with Arena() as w:
        a = w.a
        pos, m = station(w, STONECUTTER, 2)
        a.cmd("/clear", 0.3)
        a.give(36, STONE, 20)
        a.survive()
        a.open(pos, "minecraft:chest")
        a.click(54); a.click(0); a.settle()
        offered = [s for s in a.win[2][9:27] if s[0] > 0]
        check(len(offered) == 7, f"stone offers {len(offered)} cuts: {[s[:3] for s in offered]}")
        bricks = next(i for i, s in enumerate(a.win[2]) if i >= 9 and s[:3:2] == (98, 0))
        a.click(bricks); a.click(31); a.settle()
        check(a.win[2][0][:2] == (STONE, 19), f"input after one cut: {a.win[2][0][:2]}")
        a.click(bricks, 0, 1); a.settle()                     # shift: every stone left
        check(a.win[2][0][0] <= 0, f"input after shift: {a.win[2][0][:2]}")
        a.click(9, 0, 6); a.settle()                          # nothing left to take for free
        a.close_window(); time.sleep(0.3)
        check(total(a, 98, 0) == 20 and total(a, STONE, 0) == 0,
              f"20 stone became {total(a, 98, 0)} bricks and {total(a, STONE, 0)} stone")
    return "20 stone cut into 20 stone bricks, one by one then all at once"


if __name__ == "__main__":
    main()
