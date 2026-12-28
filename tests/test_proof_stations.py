#!/usr/bin/env python3
"""The function blocks of 1.14 to 1.21 do their job when clicked."""

from __future__ import annotations

import os
import struct
import time

import prooflib
from prooflib import FLOOR, Arena, EMPTY, check, main, proof
from test_proof_modern import click, join, open_at, read_varint, stack, varint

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


# vanilla 1.21.1 item ids, written by hand
M_STONE, M_OAK_PLANKS, M_OAK_LOG, M_STONE_BRICKS = 1, 36, 132, 340


def read_recipes(body):
    """Declare Recipes, read to its last byte: (name, serializer, ingredients, result)."""
    def num():
        nonlocal at
        v, at = read_varint(body, at)
        return v

    def text():
        nonlocal at
        n = num()
        at += n
        return body[at - n:at].decode()

    def item():
        count = num()
        if not count:
            return None
        got = num()
        check(num() == 0 and num() == 0, "a recipe item with components")
        return got, count

    def ingredient():
        return [item()[0] for _ in range(num())]

    # numeros de type : rapport "registries" du serveur officiel 1.21.1
    # (19 taille de pierre, 20 forge)
    at, out = 0, []
    for _ in range(num()):
        name, kind = text(), num()
        if kind == 0:
            text(); num()
            w, h = num(), num()
            parts = [ingredient() for _ in range(w * h)]
            made = item()
            at += 1
        elif kind == 1:
            text(); num()
            parts = [ingredient() for _ in range(num())]
            made = item()
        elif kind == 19:
            text()
            parts = [ingredient()]
            made = item()
        else:
            check(kind == 20, f"unknown recipe serializer {kind}")
            parts = [ingredient() for _ in range(3)]
            made = item()
        out.append((name, kind, parts, made))
    check(at == len(body), f"{len(body) - at} bytes left after the recipes")
    return out


@proof("1.21.1 : recettes, livre de recettes et tailleur de pierre")
def recipes():
    with Arena() as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        a.setblock(10, Y, 8, STONECUTTER, 2)
        m = join(w)
        sees(m, (10, Y, 8), STONECUTTER, 2)
        check(m.wait(lambda: m.got(0x77) and m.got(0x41), 8), "no recipes sent")
        known = read_recipes(m.got(0x77)[0])
        names = {r[0] for r in known}
        check(len(names) == len(known), "two recipes share a name")
        kinds = {k: sum(1 for r in known if r[1] == k) for k in (0, 1, 19, 20)}
        check(kinds[0] > 500 and kinds[1] > 100 and kinds[19] > 200 and kinds[20] > 5, f"recipes by kind: {kinds}")
        planks = next(r for r in known if r[3] == (M_OAK_PLANKS, 4) and [M_OAK_LOG] in r[2])
        from_stone = [r[3] for r in known if r[1] == 19 and r[2][0] == [M_STONE]]
        check((M_STONE_BRICKS, 1) in from_stone, f"stone is cut into {from_stone}")

        # the stonecutter's window, choosing by button as the client does
        m.command(f"tp Bob 9 {Y} 8")
        time.sleep(0.6)
        m.creative(36, M_STONE, 5)
        time.sleep(0.3)
        window = open_at(m, 10, Y, 8)
        click(m, window, 29, [(29, varint(0))], stack(M_STONE, 5))
        click(m, window, 0, [(0, stack(M_STONE, 5))], varint(0))
        time.sleep(0.4)
        # 1.21 sorts the offered cuts by name; the button is the place in that list
        check(len(from_stone) == 7, f"stone offers {len(from_stone)} cuts")
        before = len(m.got(0x15))
        m.send(0x0D, bytes([window, 4]))       # chiseled, slab, stairs, wall, then stone_bricks
        made = lambda: [p for p in m.got(0x15)[before:] if p[0] == window]
        check(m.wait(made, 5), "no result after choosing a cut")
        _, at = read_varint(made()[-1], 1)
        check(made()[-1][at:] == struct.pack(">h", 1) + stack(M_STONE_BRICKS, 1), f"button 4 gives {made()[-1].hex()}")
        click(m, window, 1, [(1, varint(0))], stack(M_STONE_BRICKS, 1))
        m.send(0x0F, bytes([window]))
        time.sleep(0.4)

        # the recipe book fills the 2x2 grid from the inventory
        m.command("clear Bob")
        time.sleep(0.3)
        m.creative(36, M_OAK_LOG, 3)
        time.sleep(0.3)
        m.send(0x22, bytes([0]) + varint(len(planks[0])) + planks[0].encode() + b"\x01")
        check(m.wait(lambda: m.slots.get(0) == (M_OAK_PLANKS, 4), 6), f"crafting result slot: {m.slots.get(0)}")
        check([m.slots.get(i) for i in (1, 36)] == [(M_OAK_LOG, 3), None], f"grid and hand: {m.slots.get(1)} {m.slots.get(36)}")
    return f"{len(known)} recipes read by a 1.21.1 client; one click in the book put 3 logs in the grid"


if __name__ == "__main__":
    main()
