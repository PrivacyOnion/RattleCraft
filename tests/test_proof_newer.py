#!/usr/bin/env python3
"""Blocks of 1.13 to 1.21 (deepslate, cherry, crimson, copper...).

A 1.21.1 client sees the real block; a 1.8.9 client sees a near one, and
using it still does the real thing. The 1.21.1 numbers are the vanilla ones,
written here by hand."""
import struct
import time
from pathlib import Path

import prooflib
from test_proof_modern import Modern, container, read_varint, show, varint
from test_proof_craft import craft_here
prooflib.PROOFS.clear()  # that module's proofs are run by its own suite
import shutil
from prooflib import *
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _savefile import read_save

Y = 101
ROOT = Path(__file__).resolve().parent.parent
# 1.21.1 item ids and block states
I_DEEPSLATE_BRICKS, I_BRICK_STAIRS, I_CHERRY_SLAB, I_NETHERITE_PICK = 346, 637, 257, 856
S_DEEPSLATE_BRICKS, S_STAIRS_SOUTH, S_CHERRY_SLAB, S_CHERRY_DOUBLE = 26140, 26172, 11195, 11197


def bob(w, at=(10, 10)):
    m = Modern(w.srv.port, "Bob")
    check(m.wait(lambda: m.pos and m.blocks, 10), "the 1.21.1 player never spawned")
    show(m, w.a, *at)
    return m


def held(m, item):
    m.command("gamemode 1")
    time.sleep(0.2)
    m.creative(36, item)
    time.sleep(0.3)


@proof("blocs 1.13+ : posés par un joueur 1.21.1, vus par les deux versions")
def placed():
    with Arena(size=24) as w:
        a = w.a
        m = bob(w)
        m.send(0x2F, struct.pack(">h", 0))
        held(m, I_DEEPSLATE_BRICKS)
        m.place(12, Y - 1, 10)
        check(a.wait_block((12, Y, 10), 159, meta=9), f"1.8.9 sees {a.block(12, Y, 10)}")
        check(m.wait(lambda: m.block(12, Y, 10) == S_DEEPSLATE_BRICKS), f"1.21.1 sees {m.block(12, Y, 10)}")
        held(m, I_BRICK_STAIRS)                  # facing where the player looks: south
        m.place(12, Y - 1, 12)
        check(a.wait_block((12, Y, 12), 109, meta=2), f"1.8.9 sees the stairs as {a.block(12, Y, 12)}")
        check(m.wait(lambda: m.block(12, Y, 12) == S_STAIRS_SOUTH), f"stairs: {m.block(12, Y, 12)}")
        held(m, I_CHERRY_SLAB)
        m.place(8, Y - 1, 10)
        check(m.wait(lambda: m.block(8, Y, 10) == S_CHERRY_SLAB), f"slab: {m.block(8, Y, 10)}")
        m.place(8, Y, 10)
        check(m.wait(lambda: m.block(8, Y, 10) == S_CHERRY_DOUBLE), f"double slab: {m.block(8, Y, 10)}")
        check(a.wait_block((8, Y, 10), 125, meta=2), f"1.8.9 sees the double slab as {a.block(8, Y, 10)}")
        # a player who arrives later gets them with the chunk
        m.close()
        time.sleep(0.5)
        m = bob(w)
        got = [m.block(12, Y, 10), m.block(12, Y, 12), m.block(8, Y, 10)]
        check(got == [S_DEEPSLATE_BRICKS, S_STAIRS_SOUTH, S_CHERRY_DOUBLE], f"after joining again: {got}")
        m.close()
    return "deepslate bricks, their stairs and a double cherry slab, in place and in the chunk"


def slot_of(a, shown, meta):
    for i, s in enumerate(a.inv):
        if s[0] == shown and s[2] == meta:
            return i
    return None


@proof("blocs 1.13+ : donnés, fabriqués, posés et minés par un joueur 1.8.9")
def old_player():
    with Arena(size=24) as w:
        a = w.a
        a.cmd("/gamemode 0 Anna", 0.3)
        a.cmd("/give Anna crimson_stem 1", 0.3)
        # the look-alike is a dark oak log
        check(a.wait_until(lambda c: slot_of(c, 162, 1) is not None, 8), f"{[s[:3] for s in a.inv if s[0] >= 0]}")
        stem = a.inv[slot_of(a, 162, 1)]
        a.cmd("/clear Anna", 0.3)
        a.cmd("/gamemode 1 Anna", 0.3)
        got, after = craft_here(a, [(stem[0], stem[2], stem[3]), None, None, None, None, None, None, None, None], small=True)
        check(got[:3] == (5, 4, 5) and b"RCid" in got[3], f"four crimson planks expected, got {got[:4]}")
        a.cmd("/clear Anna", 0.3)
        # a diamond pickaxe mines deepslate diamond ore for a diamond
        a.tp(8.5, Y, 8.5)
        a.setblock(8, Y, 10, 292)
        check(a.wait_block((8, Y, 10), 56), f"deepslate diamond ore seen as {a.block(8, Y, 10)}")
        a.give(36, 278)
        a.cmd("/gamemode 0 Anna", 0.3)
        a.hold(0)
        a.mine((8, Y, 10), 3.0)
        a.wait_block((8, Y, 10), 0)
        a.walk(8.5, 10.5)
        check(a.wait_until(lambda c: c.count(264) == 1, 8), f"no diamond: {[s[:3] for s in a.inv if s[0] >= 0]}")
    return "a crimson stem makes four crimson planks; deepslate diamond ore gives a diamond"


def hand(m, slot):
    m.send(0x2F, struct.pack(">h", slot))
    time.sleep(0.2)


@proof("blocs 1.13+ : portes, portillons, trappes, barrières et murets")
def openings():
    with Arena(size=24) as w:
        a = w.a
        m = bob(w)
        hand(m, 0)
        held(m, 720)                              # crimson door
        m.place(12, Y - 1, 10)
        check(m.wait(lambda: (m.block(12, Y, 10), m.block(12, Y + 1, 10)) == (19175, 19167)),
              f"door: {(m.block(12, Y, 10), m.block(12, Y + 1, 10))}")
        check(a.wait_block((12, Y, 10), 197), f"1.8.9 sees {a.block(12, Y, 10)}")
        hand(m, 8)                                # empty hand: a click opens
        m.place(12, Y, 10, face=2)
        check(m.wait(lambda: (m.block(12, Y, 10), m.block(12, Y + 1, 10)) == (19173, 19165)),
              f"open door: {(m.block(12, Y, 10), m.block(12, Y + 1, 10))}")
        hand(m, 0)
        held(m, 760)                              # warped fence gate
        m.place(12, Y - 1, 12)
        check(m.wait(lambda: m.block(12, Y, 12) == 18923), f"gate: {m.block(12, Y, 12)}")
        hand(m, 8)
        m.place(12, Y, 12, face=2)
        check(m.wait(lambda: m.block(12, Y, 12) == 18921), f"open gate: {m.block(12, Y, 12)}")
        # a redstone block beside a cherry trapdoor opens it
        hand(m, 0)
        held(m, 736)
        m.place(8, Y - 1, 12)
        check(m.wait(lambda: m.block(8, Y, 12) in (6296, 6312, 6328, 6344)), f"trapdoor: {m.block(8, Y, 12)}")
        closed = m.block(8, Y, 12)
        a.setblock(7, Y, 12, 152)
        check(m.wait(lambda: m.block(8, Y, 12) == closed - 4), f"powered trapdoor: {m.block(8, Y, 12)}")
        # fences and walls link to their neighbours
        held(m, 316)                              # cherry fence
        m.place(6, Y - 1, 10)
        m.place(7, Y - 1, 10)
        check(m.wait(lambda: (m.block(6, Y, 10), m.block(7, Y, 10)) == (11709, 11724)),
              f"fences: {(m.block(6, Y, 10), m.block(7, Y, 10))}")
        held(m, 417)                              # deepslate brick wall
        m.place(6, Y - 1, 14)
        check(m.wait(lambda: m.block(6, Y, 14) == 26230), f"wall: {m.block(6, Y, 14)}")
        a.setblock(7, Y, 14, 1)
        check(m.wait(lambda: m.block(6, Y, 14) == 26338), f"wall by stone: {m.block(6, Y, 14)}")
        m.close()
    return "crimson door, warped gate, cherry trapdoor and fence, deepslate wall behave as such"


@proof("portes et portillons : un joueur 1.8.9 les tient, les pose et les ouvre")
def old_doors():
    with Arena(size=24) as w:
        a = w.a
        a.cmd("/gamemode 0 Anna", 0.3)
        a.tp(8.5, Y, 8.5)
        a.cmd("/give Anna cherry_door 1", 0.3)
        # held as the look-alike item, a birch door
        check(a.wait_until(lambda c: slot_of(c, 428, 0) is not None, 8), f"{[s[:3] for s in a.inv if s[0] >= 0]}")
        i = slot_of(a, 428, 0)
        stack = a.inv[i]
        a.cmd("/gamemode 1 Anna", 0.3)
        a.put(i, None)
        a.put(36, stack)
        a.hold(0)
        a.use_on((8, Y - 1, 10), face=1)
        check(a.wait_block((8, Y, 10), 194) and a.wait_block((8, Y + 1, 10), 194),
              f"door: {a.block(8, Y, 10)} {a.block(8, Y + 1, 10)}")
        # the oak fence gate of 1.8 opens by hand too
        a.setblock(9, Y, 11, 107)
        a.hold(1)
        a.use_on((9, Y, 11), face=2)
        check(a.wait_block((9, Y, 11), 107, meta=4), f"oak gate: {a.block(9, Y, 11)}")
    return "a cherry door placed by 1.8.9 is a door on the server; fence gates open"


def real_item(stack):
    """The item behind a look-alike, from the tag the server gave it."""
    at = stack[3].find(b"RCid")
    return struct.unpack(">h", stack[3][at + 4:at + 6])[0] if at >= 0 else stack[0]


def holding(a, real):
    return next((i for i, s in enumerate(a.inv) if s[0] >= 0 and real_item(s) == real), None)


# 1.8.9 ids of the new items (src/newer_items.txt)
RAW_IRON, NETHERITE_INGOT, NETHERITE_SCRAP = 1518, 1522, 1523
DEEPSLATE_IRON_ORE = 261
SMITHING_TABLE = 361


@proof("objets 1.13+ : le fer brut cuit, la netherite se fabrique, avec un client 1.8.9")
def metals():
    with Arena(size=24) as w:
        a = w.a
        a.cmd("/gamemode 0 Anna", 0.3)
        a.tp(8.5, Y, 8.5)
        # deepslate iron ore gives raw iron to a stone pickaxe
        a.setblock(8, Y, 10, DEEPSLATE_IRON_ORE)
        a.cmd("/gamemode 1 Anna", 0.3)
        a.give(36, 274)
        a.cmd("/gamemode 0 Anna", 0.3)
        a.hold(0)
        a.mine((8, Y, 10), 3.0)
        a.wait_block((8, Y, 10), 0)
        a.walk(8.5, 10.5)
        check(a.wait_until(lambda c: holding(c, RAW_IRON) is not None, 8),
              f"no raw iron: {[s[:3] for s in a.inv if s[0] >= 0]}")
        raw = a.inv[holding(a, RAW_IRON)]
        check(raw[0] == 265 and b"Raw Iron" in raw[3], f"seen as {raw}")
        # a furnace turns it into a real iron ingot
        a.cmd("/clear Anna", 0.3)
        a.setblock(8, Y, 11, 61)
        a.cmd("/give Anna raw_iron 1", 0.3)
        a.cmd("/give Anna coal 1", 0.3)
        check(a.wait_until(lambda c: holding(c, RAW_IRON) is not None and c.count(263) == 1, 8), "not given")
        # the furnace window has 3 slots of its own, then the inventory from slot 9
        raw_at, coal_at = holding(a, RAW_IRON) - 6, next(i for i, s in enumerate(a.inv) if s[0] == 263) - 6
        a.open((8, Y, 11), "furnace")
        for source, target in ((raw_at, 0), (coal_at, 1)):
            a.click(source)
            a.click(target)
        a.settle()
        check(a.wait_until(lambda c: c.win[2][2][0] == 265 and b"RCid" not in c.win[2][2][3], 15),
              f"furnace holds {[s[:3] for s in a.win[2][:3]]}")
        a.close_window()
        # four netherite scraps and four gold ingots make a netherite ingot
        a.cmd("/clear Anna", 0.3)
        a.cmd("/give Anna netherite_scrap 4", 0.3)
        check(a.wait_until(lambda c: holding(c, NETHERITE_SCRAP) is not None, 8), "no scrap")
        scrap = a.inv[holding(a, NETHERITE_SCRAP)]
        a.cmd("/clear Anna", 0.3)
        a.cmd("/gamemode 1 Anna", 0.3)
        a.setblock(8, Y, 12, 58)
        a.open((8, Y, 12), "crafting_table")
        s, g = (scrap[0], scrap[2], scrap[3]), (266, 0)
        got, _ = craft_here(a, [s, s, s, s, g, g, g, g, None])
        check(real_item(got) == NETHERITE_INGOT, f"expected a netherite ingot, got {got}")
        a.close_window()
    return "raw iron from deepslate ore, smelted; a netherite ingot crafted"


@proof("objets 1.13+ : l'épée en netherite d'un joueur 1.21.1 frappe à 8")
def netherite_sword():
    with Arena(size=16, difficulty="normal") as w:
        a = w.a
        m = bob(w)
        a.tp(10.5, Y, 10.5)
        held(m, 843)
        m.send(0x2F, struct.pack(">h", 0))
        for name in ("Anna", "Bob"):
            a.cmd(f"/gamemode 0 {name}", 0.3)
        a.cmd("/gamerule naturalRegeneration false", 0.2)
        a.cmd("/effect Anna instant_health 1 9", 0.3)
        check(a.wait_until(lambda c: c.health == 20.0), "not healed")
        check(m.wait(lambda: a.eid in m.ents) if hasattr(m, "ents") else True, "Anna unseen")
        time.sleep(1.2)                                   # the swing recharges
        m.send(0x16, varint(a.eid) + varint(1) + b"\0")
        m.send(0x36, varint(0))
        check(a.wait_until(lambda c: c.health < 20.0, 3), "no damage")
        time.sleep(0.3)
        check(abs(a.health - 12.0) < 0.06, f"Anna has {a.health}, expected 12")
        m.close()
    return "a full swing of a netherite sword takes 8 from an unarmoured player"


class Screens(Modern):
    """A 1.21.1 client that notes the screens it is shown."""
    screens = ()

    def _play(self, pid, body):
        if pid == 0x33:
            self.screens = (*self.screens, (body[0], body[1]))
        super()._play(pid, body)


SMITHING_TEMPLATE, NETHERITE_PICKAXE = 1664, 1526


@proof("objets 1.13+ : la table de forge passe le diamant en netherite")
def smithing():
    with Arena(size=24) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        a.setblock(8, Y, 10, SMITHING_TABLE)
        a.cmd("/give Anna netherite_upgrade_smithing_template 1", 0.3)
        a.cmd("/give Anna netherite_ingot 1", 0.3)
        check(a.wait_until(lambda c: holding(c, SMITHING_TEMPLATE) is not None
                           and holding(c, NETHERITE_INGOT) is not None, 8), "not given")
        a.give(40, 278, ench=[(32, 3)])            # a diamond pickaxe with Efficiency III
        sources = (holding(a, SMITHING_TEMPLATE), 40, holding(a, NETHERITE_INGOT))
        a.cmd("/gamemode 0 Anna", 0.3)
        a.open((8, Y, 10), "hopper")              # 1.8.9 has no smithing screen
        for target, source in enumerate(sources):
            a.click(source - 4)                   # 5 slots of its own, then the inventory from slot 9
            a.click(target)
        a.settle()
        check(a.wait_until(lambda c: c.win[2][3][0] == 278, 5), f"no result: {[s[:3] for s in a.win[2][:5]]}")
        a.click(3, mode=1)
        a.settle()
        check(a.wait_until(lambda c: all(s[0] < 0 for s in c.win[2][:4]), 5), f"left over: {a.win[2][:4]}")
        a.close_window()
        check(a.wait_until(lambda c: holding(c, NETHERITE_PICKAXE) is not None, 5),
              f"no netherite pickaxe: {[s[:3] for s in a.inv if s[0] >= 0]}")
        pick = a.inv[holding(a, NETHERITE_PICKAXE)]
        check(pick[0] == 278 and b"ench" in pick[3], f"enchantment lost: {pick}")
        # a 1.21.1 player gets the real smithing screen
        m = Screens(w.srv.port, "Bob")
        check(m.wait(lambda: m.pos and m.blocks, 10), "the 1.21.1 player never spawned")
        show(m, a, 8, 9)
        m.send(0x2F, struct.pack(">h", 8))
        time.sleep(0.3)
        m.place(8, Y, 10, face=2)
        check(m.wait(lambda: any(kind == 21 for _, kind in m.screens)), f"screens {m.screens}")
        m.close()
    return "template + enchanted diamond pickaxe + ingot give a netherite pickaxe that keeps its enchantment"


# ids from src/newer.txt
ORANGE_BED, SPRUCE_WALL_SIGN, CHERRY_BUTTON, BARREL, SMOKER = 566, 596, 657, 734, 735
I_SPRUCE_SIGN, I_CHERRY_BUTTON, I_ORANGE_BED, I_CANDLE, I_LANTERN = 887, 689, 965, 1241, 1214


@proof("blocs 1.13+ : panneaux, boutons, lits, bougies, lanternes et pots")
def furniture():
    with Arena(size=24) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        m = bob(w)
        hand(m, 0)
        held(m, I_SPRUCE_SIGN)                     # on the floor, then against a wall
        m.place(12, Y - 1, 10)
        check(a.wait_block((12, Y, 10), 63), f"sign seen as {a.block(12, Y, 10)}")
        check(m.wait(lambda: m.block(12, Y, 10) in range(4334, 4366)), f"sign: {m.block(12, Y, 10)}")
        a.setblock(13, Y, 12, 1)
        held(m, I_SPRUCE_SIGN)
        m.place(13, Y, 12, face=2)
        check(m.wait(lambda: m.block(13, Y, 11) == 4771), f"wall sign: {m.block(13, Y, 11)}")
        held(m, I_ORANGE_BED)
        m.place(6, Y - 1, 10)
        check(m.wait(lambda: m.block(6, Y, 10) in range(1704, 1720) and m.block(6, Y, 11) in range(1704, 1720)),
              f"bed: {(m.block(6, Y, 10), m.block(6, Y, 11))}")
        check(a.wait_block((6, Y, 10), 26), f"bed seen as {a.block(6, Y, 10)}")
        held(m, I_CANDLE)                          # two in the same space
        m.place(10, Y - 1, 14)
        check(m.wait(lambda: m.block(10, Y, 14) == 20728), f"candle: {m.block(10, Y, 14)}")
        m.place(10, Y, 14, face=2)
        check(m.wait(lambda: m.block(10, Y, 14) == 20732), f"two candles: {m.block(10, Y, 14)}")
        a.setblock(12, Y + 2, 14, 1)
        held(m, I_LANTERN)                         # hangs under a block
        m.place(12, Y + 2, 14, face=0)
        check(m.wait(lambda: m.block(12, Y + 1, 14) == 18504), f"lantern: {m.block(12, Y + 1, 14)}")
        # a wooden button powers the lamp behind it, then lets go
        a.setblock(8, Y, 6, 123)
        a.setblock(8, Y, 7, CHERRY_BUTTON, 4)
        check(a.wait_block((8, Y, 7), 143), f"button seen as {a.block(8, Y, 7)}")
        a.cmd("/gamemode 0 Anna", 0.3)
        a.use_on((8, Y, 7), face=3)
        check(a.wait_block((8, Y, 6), 124), f"lamp stayed off: {a.block(8, Y, 6)}")
        check(a.wait_block((8, Y, 6), 123, timeout=8), "lamp stayed on")
        # a cornflower goes into a flower pot
        a.setblock(10, Y, 7, 140)
        a.cmd("/gamemode 1 Anna", 0.3)
        a.cmd("/give Anna cornflower 1", 0.3)
        check(a.wait_until(lambda c: any(real_item(s) >= 1000 for s in c.inv if s[0] >= 0), 8), "no flower")
        i = next(i for i, s in enumerate(a.inv) if s[0] >= 0 and real_item(s) >= 1000)
        stack = a.inv[i]
        a.put(i, None)
        a.put(36, stack)
        a.hold(0)
        a.use_on((10, Y, 7), face=1)
        check(m.wait(lambda: m.block(10, Y, 7) == 8588), f"potted: {m.block(10, Y, 7)}")
        m.close()
    return "signs, a coloured bed, stacked candles, a hanging lantern, a button and a flower pot"


@proof("blocs 1.13+ : tonneau et fumoir")
def containers():
    with Arena(size=24) as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        a.setblock(8, Y, 10, BARREL, 1)
        a.give(36, 264, count=5)
        a.cmd("/gamemode 0 Anna", 0.3)
        a.open((8, Y, 10), "chest")
        a.click(54)                                # 27 slots, then the inventory: hotbar 0
        a.click(3)
        a.settle()
        a.close_window()
        a.open((8, Y, 10), "chest")
        check(a.win[2][3][:2] == (264, 5), f"barrel holds {a.win[2][3][:3]}")
        a.close_window()
        # a smoker cooks a porkchop, and lights up while it does
        a.setblock(10, Y, 10, SMOKER, 2)
        a.cmd("/gamemode 1 Anna", 0.3)
        a.give(36, 319)
        a.give(37, 263)
        a.cmd("/gamemode 0 Anna", 0.3)
        a.open((10, Y, 10), "furnace")
        for source, target in ((30, 0), (31, 1)):
            a.click(source)
            a.click(target)
        a.settle()
        began = time.time()
        check(a.wait_until(lambda c: c.win[2][2][0] == 320, 14), f"not cooked: {[s[:3] for s in a.win[2][:3]]}")
        check(time.time() - began < 8, f"a smoker took {time.time() - began:.1f} s, a furnace takes 10")
        a.close_window()
    return "a barrel keeps its five diamonds; a smoker cooks twice as fast as a furnace"


@proof("blocs 1.13+ : chacun est posé et vu par un client 1.21.1")
def every_block():
    table = [line.split() for line in (ROOT / "src" / "newer.txt").read_text().split("\n") if line]
    with Arena(size=64) as w:
        a = w.a
        a.tp(32.5, Y + 4, 32.5)
        wanted = {}
        for n, f in enumerate(table):
            x, z = 2 + 2 * (n % 30), 2 + 2 * (n // 30)
            meta, state = f[12].split(",")[0].split("=")
            wanted[(x, Y, z)] = (f[1], int(state))
            a.setblock(x, Y, z, int(f[0]), int(meta))
        m = bob(w, (32, 32))
        for x in range(0, 64, 16):
            for z in range(0, 64, 16):
                show(m, a, x + 8, z + 8)
        a.tp(32.5, Y + 4, 32.5)

        def wrong():
            # fences and walls pick their state from their neighbours, a door
            # from its other half
            return [(name, at, m.block(*at), state) for at, (name, state) in wanted.items()
                    if m.block(*at) != state and not name.endswith(("_fence", "_wall", "_door"))]
        m.wait(lambda: not wrong(), 10)
        bad = wrong()
        a.setblock(1, Y, 1, 118, 3)                 # a full cauldron is its own block in 1.21
        check(m.wait(lambda: m.block(1, Y, 1) == 7401, 5), f"full cauldron: {m.block(1, Y, 1)}")
        check(not bad, f"{len(bad)} of {len(wanted)} wrong: {bad[:6]}")
        m.close()
    return f"{len(table)} blocks placed, each with its own 1.21.1 state"


# 1.21.1 block states made by the terrain (vanilla numbers)
TERRAIN = {"deepslate": (24904, 24906), "copper_ore": (22942, 22942), "deepslate_copper_ore": (22943, 22943), "cherry_log": (145, 147), "cherry_leaves": (377, 404), "ancient_debris": (19448, 19448), "crimson_nylium": (18608, 18608), "warped_nylium": (18591, 18591), "blackstone": (19460, 19460)}


class Anywhere(Modern):
    """A 1.21.1 client that also reads the Nether's chunks (16 sections from 0)."""

    def _chunk(self, body):
        cx, cz = struct.unpack_from(">ii", body, 0)
        at = 8
        at += 4 + struct.unpack_from(">H", body, at + 2)[0]
        at += 4 + 8 * struct.unpack_from(">i", body, at)[0] + 1
        size, at = read_varint(body, at)
        end, sections = at + size, []
        while at < end:
            states, at = container(body, at + 2, 4096, 9)
            _, at = container(body, at, 64, 4)
            sections.append(states)
        base = -4 if len(sections) == 24 else 0
        for n, states in enumerate(sections):
            for i, state in enumerate(states):
                if state:
                    self.blocks[cx * 16 + (i & 15), (base + n) * 16 + (i >> 8), cz * 16 + (i >> 4 & 15)] = state


def found(m, *names, low=0, high=128):
    """How many blocks of each of these a 1.21.1 client has received."""
    with m.lock:
        seen = [(at[1], state) for at, state in m.blocks.items()]
    return [sum(1 for y, s in seen if low <= y < high and TERRAIN[n][0] <= s <= TERRAIN[n][1]) for n in names]


@proof("terrain 1.21 : deepslate, cuivre, cerisiers et netherite dans les mondes neufs seulement")
def terrain():
    with Arena(size=4) as w:
        a = w.a
        a.tp(56.5, Y, 56.5)
        m = bob(w, (56, 56))
        m.wait(lambda: all(found(m, "cherry_log")), 8)
        deep, copper, deep_copper, logs, leaves = found(m, "deepslate", "copper_ore", "deepslate_copper_ore",
                                                        "cherry_log", "cherry_leaves")
        check(deep > 1000 and copper > 20 and logs > 10 and leaves > 100,
              f"deepslate {deep}, copper {copper}+{deep_copper}, cherry {logs} logs {leaves} leaves")
        # sand put on a cherry tree stays there: falling must see the same
        # terrain as everyone else (it used to fall forever, one tick in two)
        with m.lock:
            low, high = TERRAIN["cherry_leaves"]
            top = next(at for at, state in m.blocks.items()
                       if low <= state <= high and at[1] < 90 and (at[0], at[1] + 1, at[2]) not in m.blocks)
        a.tp(top[0] + 0.5, Y, top[2] + 0.5, 1.0)
        fallen = lambda: sum(1 for e in list(a.ents.values()) if e.get("type") == "object" and e.get("kind") == 70)
        before = fallen()
        a.setblock(top[0], top[1] + 1, top[2], 12)
        time.sleep(2.0)
        check(fallen() == before and a.block(top[0], top[1] + 1, top[2])[0] == 12,
              f"sand on leaves at {top}: {fallen() - before} falls, now {a.block(top[0], top[1] + 1, top[2])}")
        a.tp(56.5, Y, 56.5)
        a.cmd("/nether", 2.0)
        m.close()
        m = Anywhere(w.srv.port, "Bob")
        check(m.wait(lambda: m.pos and m.blocks, 10), "the 1.21.1 player never came back")
        m.command("gamemode 1")
        m.command("nether")
        check(m.wait(lambda: found(m, "ancient_debris")[0] > 0, 12),
              f"no ancient debris: {found(m, 'ancient_debris', 'crimson_nylium', 'warped_nylium', 'blackstone')}")
        debris, crimson, warped, black = found(m, "ancient_debris", "crimson_nylium", "warped_nylium", "blackstone")
        # back up before leaving: the client used after the restart reads the overworld
        m.command("overworld")
        time.sleep(1.0)
        m.close()
        # a world saved before this keeps its old terrain
        a.cmd("/overworld", 1.0)
        a.cmd("/save-all", 1.0)
        home = Path(w.srv.tmpdir)
        for p in w.players:
            p.close()
        w.players = []
        w.srv.stop_keep()
        level = home / "save" / "level.txt"
        text = level.read_text()
        check("GEN 121\n" in text, "a new world does not note its generator")
        # edited by hand: without its manifest the folder is taken as it is
        level.write_text(text.replace("GEN 121\n", ""))
        (home / "save" / "manifest.txt").unlink()
        shutil.rmtree(home / "save.bak", ignore_errors=True)
        w.srv.start()
        w.a = a = w.player("Anna")
        a.tp(56.5, Y, 56.5)
        m = bob(w, (56, 56))
        time.sleep(1.0)
        old = found(m, "deepslate", "cherry_log")
        check(old == [0, 0], f"the old world got {old} deepslate and cherry logs")
        m.close()
    return (f"{deep} deepslate, {copper + deep_copper} copper ore, a cherry grove near spawn, "
            f"{debris} ancient debris; an old world stays as it was")


if __name__ == "__main__":
    main()
