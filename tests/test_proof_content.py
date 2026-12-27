#!/usr/bin/env python3
"""Blocks and items newer than 1.8.9 (1.9 to 1.12).

A 1.21.1 client sees the real block or item; a 1.8.9 client sees a near one,
and using it still does the real thing. The 1.21.1 numbers are the vanilla
ones, written here by hand."""
import struct
import time

import prooflib
from test_proof_modern import Modern, show
from test_proof_craft import craft_here
prooflib.PROOFS.clear()  # that module's proofs are run by its own suite
from prooflib import *

Y = 101
PURPUR, END_ROD, STAIRS, SLAB, MAGMA = 201, 198, 203, 205, 213
M_PURPUR, M_END_ROD_UP, M_STAIRS_EAST, M_MAGMA, M_OBSERVER_NORTH = 12410, 12338, 12485, 12543, 12551
M_RED_CONCRETE = 12742
I_PURPUR, I_ELYTRA = 295, 773


def bob(w, at=(10, 10)):
    m = Modern(w.srv.port, "Bob")
    check(m.wait(lambda: m.pos and m.blocks, 10), "the 1.21.1 player never spawned")
    show(m, w.a, *at)
    return m


@proof("contenu 1.9+ : chaque client voit les nouveaux blocs à sa façon")
def seen():
    with Arena(size=24) as w:
        a = w.a
        a.setblock(4, Y, 6, PURPUR)
        a.setblock(6, Y, 6, END_ROD, 1)
        a.setblock(8, Y, 6, STAIRS, 0)
        a.setblock(10, Y, 6, MAGMA)
        a.setblock(12, Y, 6, 218, 2)
        a.cmd(f"/setblock 14 {Y} 6 concrete 14", 0.4)
        # before the 1.21.1 player joins: these come with the chunk
        m = bob(w)
        real = [M_PURPUR, M_END_ROD_UP, M_STAIRS_EAST, M_MAGMA, M_OBSERVER_NORTH, M_RED_CONCRETE]
        got = [m.block(x, Y, 6) for x in (4, 6, 8, 10, 12, 14)]
        check(got == real, f"1.21.1 sees {got}, expected {real}")
        near = [(159, 2), (50, 5), (156, 0), (87, 0), (23, 2), (35, 14)]
        old = [a.block(x, Y, 6) for x in (4, 6, 8, 10, 12, 14)]
        check(old == near, f"1.8.9 sees {old}, expected {near}")
        # and after, as block changes
        a.setblock(4, Y, 8, PURPUR)
        check(m.wait(lambda: m.block(4, Y, 8) == M_PURPUR), f"change seen as {m.block(4, Y, 8)}")
        check(a.wait_block((4, Y, 8), 159, meta=2), f"1.8.9 sees {a.block(4, Y, 8)}")
        # a 1.8.9 player who joins now gets them in its chunks
        late = w.player("Carol")
        time.sleep(1.0)
        check(late.block(4, Y, 6) == (159, 2) and late.block(10, Y, 6) == (87, 0),
              f"late joiner sees {late.block(4, Y, 6)} {late.block(10, Y, 6)}")
        m.close()
    return "purpur, end rod, stairs, magma, observer, concrete: real on 1.21.1, nearest look-alike on 1.8.9"


@proof("contenu 1.9+ : un joueur 1.8.9 tient, déplace et pose un nouveau bloc")
def old_player():
    with Arena(size=24) as w:
        a = w.a
        m = bob(w, (16, 16))  # far enough not to pick up what Anna digs
        a.cmd("/gamemode 0 Anna", 0.3)
        a.tp(8.5, Y, 8.5)
        a.cmd("/give Anna purpur_block 3", 0.2)
        a.cmd("/give Anna elytra", 0.2)
        def slot_of(shown, meta):
            for i, s in enumerate(a.inv):
                if s[0] == shown and s[2] == meta:
                    return i
            return None
        check(a.wait_until(lambda c: slot_of(159, 2) is not None and slot_of(299, 0) is not None, 8),
              f"1.8.9 holds {[s[:3] for s in a.inv if s[0] >= 0]}")
        i = slot_of(159, 2)
        check(a.inv[i][1] == 3 and b"RCid" in a.inv[i][3], f"stack {a.inv[i]}")
        # the client moves the stack by itself (creative), with the tags it was given
        a.cmd("/gamemode 1 Anna", 0.3)
        stack = a.inv[i]
        a.put(i, None)
        a.put(36, stack)
        a.cmd("/gamemode 0 Anna", 0.3)
        a.hold(0)
        a.use_on((8, Y - 1, 10), face=1)
        check(a.wait_block((8, Y, 10), 159, meta=2), f"placed {a.block(8, Y, 10)}")
        check(m.wait(lambda: m.block(8, Y, 10) == M_PURPUR), f"the server placed {m.block(8, Y, 10)}")
        # digging it gives the purpur block back, not the look-alike
        a.cmd("/clear Anna", 0.3)
        a.cmd("/gamemode 1 Anna", 0.3)
        a.give(36, 278)
        a.cmd("/gamemode 0 Anna", 0.3)
        a.hold(0)
        a.mine((8, Y, 10), 2.0)
        check(m.wait(lambda: m.block(8, Y, 10) == 0), f"not dug: {m.block(8, Y, 10)}")
        a.walk(8.5, 10.5)
        check(a.wait_until(lambda c: slot_of(159, 2) is not None, 8),
              f"nothing picked up: {[s[:3] for s in a.inv if s[0] >= 0]}, player {a.pos}, on the ground "
              f"{[(e.get('x'), e.get('y'), e.get('z'), e['meta'].get(10)) for e in a.items()]}")
        check(b"RCid" in a.inv[slot_of(159, 2)][3], "a plain clay block was dropped")
        m.close()
    return "purpur and elytra reach a 1.8.9 player as clay and a chestplate; moved, placed and dug they stay real"


@proof("contenu 1.9+ : un joueur 1.21.1 les pose et les tient")
def new_player():
    with Arena(size=24) as w:
        a = w.a
        m = bob(w)
        m.command("gamemode 1")
        m.creative(36, I_PURPUR)
        m.send(0x2F, struct.pack(">h", 0))
        time.sleep(0.4)
        m.place(12, Y - 1, 10)
        check(a.wait_block((12, Y, 10), 159, meta=2), f"1.8.9 sees {a.block(12, Y, 10)}")
        check(m.wait(lambda: m.block(12, Y, 10) == M_PURPUR), f"placed {m.block(12, Y, 10)}")
        m.command("give Bob elytra")
        check(m.wait(lambda: any(s and s[0] == I_ELYTRA for s in m.slots.values()), 8),
              f"no elytra: {[s for s in m.slots.values() if s]}")
        # two purpur slabs make a double one, and it drops two
        a.setblock(6, Y, 10, SLAB)
        m.creative(36, 277)
        time.sleep(0.4)
        m.place(6, Y, 10)
        check(a.wait_block((6, Y, 10), 43, meta=7), f"double slab seen as {a.block(6, Y, 10)}")
        m.close()
    return "a 1.21.1 player places purpur and slabs and receives an elytra"


@proof("contenu 1.9+ : recettes, poudre de béton, magma, betterave, chemin")
def behaviour():
    with Arena(size=10) as w:
        a = w.a
        # recipes: popped chorus fruit -> purpur, sand + gravel + red dye -> red powder, spruce planks -> spruce boat
        for s in range(1, 45):
            a.put(s, EMPTY)
        a.setblock(8, Y, 11, 58)
        a.open((8, Y, 11), "crafting_table")
        fruit, sand, gravel, red, plank = (433, 0), (12, 0), (13, 0), (351, 1), (5, 1)
        grids = [([fruit, fruit, None, fruit, fruit, None, None, None, None], (159, 4, 2), 201),
                 ([red, sand, sand, sand, sand, gravel, gravel, gravel, gravel], (35, 8, 14), 252),
                 ([plank, None, plank, plank, plank, plank, None, None, None], (333, 1, 0), 444)]
        for grid, shown, real in grids:
            got, _ = craft_here(a, grid)
            check(got[:3] == shown, f"crafting gave {got[:3]}, expected {shown}")
            check(b"RCid" + struct.pack(">h", real) in got[3], f"item {real} expected, tags {got[3]}")
            for s in range(1, 45):
                a.put(s, EMPTY)
        a.close_window()
        # concrete powder falls, and hardens next to water
        a.setblock(4, Y + 3, 4, 252, 14)
        check(a.wait_block((4, Y, 4), 35, meta=14), f"the powder did not fall: {a.block(4, Y, 4)}")
        m = bob(w)
        real_powder, real_hard = 12758, M_RED_CONCRETE
        a.setblock(4, Y, 4, 252, 14)
        check(m.wait(lambda: m.block(4, Y, 4) == real_powder), f"powder seen as {m.block(4, Y, 4)}")
        a.setblock(5, Y, 4, 9)
        check(m.wait(lambda: m.block(4, Y, 4) == real_hard), f"water did not harden it: {m.block(4, Y, 4)}")
        # magma burns a standing player
        a.setblock(12, Y - 1, 12, 213)
        a.cmd("/gamemode 0 Anna", 0.3)
        before = a.health
        a.tp(12.5, Y, 12.5)
        check(a.wait_until(lambda c: c.health is not None and c.health < before - 0.5, 5), f"health {a.health}")
        a.tp(8.5, Y, 8.5)
        a.cmd("/gamemode 1 Anna", 0.3)
        # beetroot seeds grow only on farmland; a shovel makes a path
        a.setblock(10, Y - 1, 6, 60, 7)
        a.give(36, 435, 4); a.hold(0)
        a.use_on((10, Y - 1, 6), face=1)
        check(m.wait(lambda: m.block(10, Y, 6) != 0), "beetroot not planted")
        check(a.block(10, Y, 6) == (59, 0), f"1.8.9 sees the young beetroot as {a.block(10, Y, 6)}")
        a.setblock(6, Y - 1, 12, 2)
        a.give(36, 277); a.use_on((6, Y - 1, 12), face=1)
        check(a.wait_block((6, Y - 1, 12), 3), f"path seen as {a.block(6, Y - 1, 12)}")
        check(m.wait(lambda: m.block(6, Y - 1, 12) == 12513), f"the server made {m.block(6, Y - 1, 12)}")
        m.close()
    return "new recipes craft, powder falls and hardens, magma burns, beetroot plants, a shovel makes a path"


@proof("contenu 1.9+ : une boîte de shulker garde son contenu quand on la casse")
def shulker_box():
    with Arena(size=24) as w:
        a = w.a
        a.cmd("/gamemode 1 Anna", 0.3)
        a.give(36, 229); a.give(37, 264, 10); a.give(38, 229); a.hold(0)
        a.tp(8.5, Y, 8.5)
        a.use_on((8, Y - 1, 6), face=1)
        a.wait_block((8, Y, 6), 159, meta=10)     # its look-alike on 1.8.9
        a.hold(8)
        a.open((8, Y, 6), "chest")
        a.click(55); a.click(0)                   # the diamonds go in
        a.click(56); a.click(1); a.settle()       # a box does not go in a box
        check(a.win[2][0][:2] == (264, 10), f"slot 0 holds {a.win[2][0][:2]}")
        check(a.win[2][1][0] not in (159, 229), f"a shulker box went into a shulker box: {a.win[2][1][:2]}")
        a.close_window()
        # reopening shows the same
        a.open((8, Y, 6), "chest")
        check(a.win[2][0][:2] == (264, 10), f"after reopening: {a.win[2][0][:2]}")
        a.close_window()
        a.cmd("/clear", 0.3)
        a.mine((8, Y, 6), 0)
        a.wait_block((8, Y, 6), 0)
        check(a.wait_until(lambda c: c.items(159), 3), "the box did not drop")
        check(not a.items(264), "the diamonds spilled out")
        a.cmd("/gamemode 0 Anna", 0.3)
        a.walk(8.5, 6.5)
        check(a.wait_until(lambda c: c.count(159) == 1, 5), f"the box was not picked up: {a.count(159)}")
        a.cmd("/gamemode 1 Anna", 0.3)
        slot = next(i for i, v in enumerate(a.inv) if v[0] == 159)
        check(slot >= 36, f"picked up in slot {slot}")
        a.hold(slot - 36)
        a.tp(8.5, Y, 8.5)
        a.use_on((12, Y - 1, 6), face=1)
        a.wait_block((12, Y, 6), 159, meta=10)
        a.hold(8)
        a.open((12, Y, 6), "chest")
        check(a.win[2][0][:2] == (264, 10), f"placed again, it holds {a.win[2][0][:2]}")
        a.close_window()
    return "diamonds stay in the box through breaking, picking up and placing; no box in a box"


@proof("contenu 1.9+ : l'observateur donne une impulsion quand ce qu'il regarde change")
def observer():
    with Arena(size=24) as w:
        a = w.a
        a.setblock(7, Y, 6, 123)                 # a lamp behind the observer
        a.setblock(8, Y, 6, 218, 5)              # which looks east, at x = 9
        time.sleep(0.6)
        check(a.block(7, Y, 6)[0] == 123, f"lit before anything changed: {a.block(7, Y, 6)}")
        a.setblock(9, Y, 6, 1)
        a.wait_block((7, Y, 6), 124, 3)
        a.wait_block((7, Y, 6), 123, 3)          # a pulse, not a switch
        # an unrelated change, not in front, does nothing
        a.setblock(8, Y, 7, 1)
        time.sleep(0.6)
        check(a.block(7, Y, 6)[0] == 123, "it saw a block it does not look at")
        # redstone dust in front changing is seen too
        a.setblock(8, Y, 7, 0)
        a.setblock(9, Y, 6, 55)
        a.wait_block((7, Y, 6), 123, 3)
        time.sleep(0.8)
        a.setblock(10, Y, 6, 152)
        a.wait_block((9, Y, 6), 55, 3, meta=15)
        a.wait_block((7, Y, 6), 124, 3)
        a.wait_block((7, Y, 6), 123, 3)
    return "a lamp blinks once when the watched block changes, dust included"


if __name__ == "__main__":
    main()
