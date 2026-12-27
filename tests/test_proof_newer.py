#!/usr/bin/env python3
"""Blocks of 1.13 to 1.21 (deepslate, cherry, crimson, copper...).

A 1.21.1 client sees the real block; a 1.8.9 client sees a near one, and
using it still does the real thing. The 1.21.1 numbers are the vanilla ones,
written here by hand."""
import struct
import time

import prooflib
from test_proof_modern import Modern, show
from test_proof_craft import craft_here
prooflib.PROOFS.clear()  # that module's proofs are run by its own suite
from prooflib import *

Y = 101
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


if __name__ == "__main__":
    main()
