#!/usr/bin/env python3
"""No item can be made out of nothing.

Each proof plays a trick a modified client can play, then counts what exists.
"""

from __future__ import annotations

import socket
import struct
import threading
import time

from prooflib import FLOOR, Arena, EMPTY, Player, check, main, proof, read_slot

Y = FLOOR + 1
PLANKS, LOG, DIAMOND, SWORD = 5, 17, 264, 276
CHEST, ANVIL, SMITHING, HOPPER = 54, 145, 361, 154


def total(player, item):
    """What the player holds of an item, as the server last told it."""
    return sum(s[1] for s in player.inv if s[0] == item)


def resync(a):
    """Closing the player's own window makes the server send the whole inventory."""
    a.send(0x0D, bytes([0]))
    time.sleep(0.4)


def give(a, item, count, slot=36):
    """In survival only /give puts something in a hand: it ends up in `slot`."""
    before = total(a, item)
    a.cmd(f"/give Anna {item} {count}", 0.3)
    check(a.wait_until(lambda c: total(c, item) == before + count, 5.0), f"/give {item}: {total(a, item)} held")
    at = next(i for i, s in enumerate(a.inv) if s[0] == item)
    if at != slot:
        a.click(at); a.click(slot); a.settle()
    check(a.inv[slot][:2] == (item, before + count), f"slot {slot} holds {a.inv[slot]}")


def first_offer(body):
    """(buy, sell) of the first offer of a 1.8 MC|TrList payload."""
    p = body.index(b"MC|TrList") + 9 if b"MC|TrList" in body else 0
    p += 5                                    # window id, offer count
    buy, p = read_slot(body, p)
    sell, p = read_slot(body, p)
    return buy, sell


def block_near(a, block, x=10, z=8):
    a.tp(x - 1.5, Y, z + 0.5)
    a.setblock(x, Y, z, block)
    time.sleep(0.3)
    return (x, Y, z)


@proof("Dupe : double-clic sur le résultat d'un craft")
def double_click_result():
    with Arena() as w:
        a = w.a
        a.cmd("/clear", 0.3)
        a.put(36, (LOG, 1, 0, b"")); a.click(36); a.click(1); a.settle()   # one log in the 2x2 grid
        a.click(0, 0, 6)                                                   # double-click, empty hand
        a.click(10); a.settle()                                            # put down whatever came
        a.click(1); a.click(11); a.settle()                                # take the log back
        resync(a)
        logs, planks = total(a, LOG), total(a, PLANKS)
        check(not (logs and planks), f"one log gave {planks} planks and is still there ({logs})")
    return f"one log, {planks} planks, {logs} log: nothing made for free"


@proof("Dupe : glisser au clic milieu en survie")
def middle_drag():
    with Arena(mode=0) as w:
        a = w.a
        # a modified client starts the drag on a real slot
        a.cmd("/clear", 0.3); a.cmd("/give Anna 264 32", 0.6)
        a.wait_until(lambda c: total(c, DIAMOND) == 32, 5.0)
        slot = next(i for i, s in enumerate(a.inv) if s[0] == DIAMOND)
        a.click(slot); a.settle()
        a.click(10, 8, 5); a.click(10, 9, 5); a.click(11, 9, 5); a.click(10, 10, 5)
        a.click(12); a.settle()
        resync(a)
        check(total(a, DIAMOND) == 32, f"32 diamonds became {total(a, DIAMOND)}")
    return "32 diamonds stay 32 after a middle drag in survival"


@proof("Dupe : un glisser normal partage la pile, sans rien jeter")
def left_drag():
    with Arena(mode=0) as w:
        a = w.a
        a.cmd("/clear", 0.3); a.cmd("/give Anna 264 32", 0.6)
        a.wait_until(lambda c: total(c, DIAMOND) == 32, 5.0)
        slot = next(i for i, s in enumerate(a.inv) if s[0] == DIAMOND)
        a.click(slot); a.settle()
        a.click(-999, 0, 5); a.click(10, 1, 5); a.click(11, 1, 5); a.click(-999, 2, 5); a.settle()
        resync(a)
        check((a.inv[10][:2], a.inv[11][:2]) == ((DIAMOND, 16), (DIAMOND, 16)) and total(a, DIAMOND) == 32,
              f"slots 10 and 11 hold {a.inv[10][:2]} {a.inv[11][:2]}, {total(a, DIAMOND)} diamonds in all")
    return "a stack of 32 dragged over two slots gives 16 and 16"


@proof("Dupe : un entonnoir vide le coffre pendant qu'on clique dedans")
def hopper_under_chest():
    with Arena() as w:
        a = w.a
        a.tp(8.5, Y, 8.5)
        a.setblock(10, Y, 8, HOPPER); a.setblock(10, Y + 1, 8, CHEST); time.sleep(0.3)
        chest, hopper = (10, Y + 1, 8), (10, Y, 8)
        a.put(36, (DIAMOND, 64, 0, b""))
        a.open(chest, "minecraft:chest")
        a.click(54); a.click(0); a.settle()
        end = time.monotonic() + 20
        while time.monotonic() < end:            # pick the stack up and put it back, without pause
            a.click(0, wait=0.004); a.click(0, wait=0.004)
        a.settle(10)
        a.close_window()
        # count once the hopper has drawn everything, or the two counts straddle a move
        time.sleep(64 * 0.4 + 2)
        held = total(a, DIAMOND)
        a.open(chest, "minecraft:chest"); in_chest = sum(s[1] for s in a.win[2][:27] if s[0] == DIAMOND); a.close_window()
        a.open(hopper, "minecraft:hopper"); in_hopper = sum(s[1] for s in a.win[2][:5] if s[0] == DIAMOND); a.close_window()
        whole = held + in_chest + in_hopper
        check(in_chest == 0, f"the hopper has not finished: {in_chest} still in the chest")
        check(whole == 64, f"64 diamonds became {whole}: {in_hopper} in the hopper, {held} held")
    return f"64 diamonds clicked while a hopper drew them: {whole} at the end"


@proof("Dupe : double-clic sur le résultat de l'enclume ou de la forge")
def double_click_anvil():
    with Arena() as w:
        a = w.a
        anvil = block_near(a, ANVIL)
        a.put(36, (SWORD, 1, 1000, b"")); a.put(37, (SWORD, 1, 1200, b""))
        a.cmd("/gamemode 0", 0.3)
        a.open(anvil, "minecraft:anvil")
        base = a.win[4]
        a.click(base + 27); a.click(0); a.click(base + 28); a.click(1); a.settle()
        a.click(2, 0, 6); a.click(base + 5); a.settle()     # no XP, double-click the result
        a.close_window(); resync(a)
        check(total(a, SWORD) <= 2, f"two swords became {total(a, SWORD)} without paying")
    return f"two swords stay {total(a, SWORD)}: a double-click does not take the anvil's result"


@proof("Dupe : shift-clic sur un échange en tenant déjà le produit")
def shift_trade():
    with Arena(mode=0) as w:
        a = w.a
        a.cmd("/clear", 0.3); a.tp(7.5, Y, 8.5)
        a.cmd("/summon Villager 9 %d 8" % Y, 0.6)
        a.wait_until(lambda c: c.mobs(120), 5.0); v = a.mobs(120)[0]
        a.win = None; a.interact(v["eid"])
        a.wait_until(lambda c: c.win is not None and any(e[0] == 0x3F for e in c.events), 6.0)
        body = [e[1] for e in a.events if e[0] == 0x3F][-1]
        buy, sell = first_offer(body)
        a.close_window()
        a.cmd(f"/give Anna {buy[0]} 64 {buy[2]}", 0.4); a.cmd(f"/give Anna {sell[0]} 10 {sell[2]}", 0.6)
        a.win = None; a.interact(v["eid"]); a.wait_until(lambda c: c.win is not None, 6.0); time.sleep(0.3)
        a.click(0); a.settle()                            # an empty click makes the server list the window
        slots = a.win[2]
        payment = next(i for i in range(3, len(slots)) if slots[i][0] == buy[0])
        a.click(payment); a.click(0); a.settle()
        product = next(i for i in range(3, len(a.win[2])) if a.win[2][i][0] == sell[0])
        a.click(product); a.settle()                      # hold the 10 already owned
        a.click(2, 0, 1); a.settle()                      # shift-click the result
        a.close_window(); resync(a)
        have = total(a, sell[0])
        check(have == 10 + sell[1], f"10 held + {sell[1]} bought became {have}")
    return f"10 held and {sell[1]} bought: {10 + sell[1]} in the bag"


@proof("Dupe : coffre posé dans le Nether, sans butin")
def nether_chest():
    with Arena(mode=0) as w:
        a = w.a
        a.cmd("/nether", 1.5)
        a.wait_until(lambda c: c.dim == -1, 8.0)
        x, y, z = (int(v) for v in a.pos)
        chest = (x + 2, y, z)
        a.setblock(*chest, CHEST); time.sleep(0.4)
        a.open(chest, "minecraft:chest")
        found = [s for s in a.win[2][:27] if s[0] > 0]
        a.close_window()
        check(not found, f"a chest just placed holds {found}")
    return "a chest placed in the Nether is empty"


@proof("Dupe : bateau et wagonnet retirés de la main")
def vehicles_used_up():
    with Arena(mode=0) as w:
        a = w.a
        a.cmd("/clear", 0.3); a.tp(8.5, Y, 8.5)
        a.setblock(10, Y, 8, 66); time.sleep(0.2)
        a.hold(0); give(a, 328, 1)
        a.use_on((10, Y, 8)); time.sleep(0.4); resync(a)
        check(a.mobs(10, "object"), "no minecart was placed")
        check(total(a, 328) == 0, "the minecart is placed and still in the hand")
        give(a, 333, 1)
        a.use_on((12, FLOOR, 8)); time.sleep(0.4); resync(a)
        check(a.mobs(1, "object"), "no boat was placed")
        check(total(a, 333) == 0, "the boat is placed and still in the hand")
    return "placing a minecart or a boat uses it up"


@proof("Dupe : le contenu d'un wagonnet coffre reste dans le wagonnet")
def chest_cart():
    with Arena(mode=0) as w:
        a = w.a
        a.cmd("/clear", 0.3); a.tp(8.5, Y, 8.5)
        a.setblock(10, Y, 8, 66); time.sleep(0.2)
        a.hold(0); give(a, 342, 1); a.use_on((10, Y, 8))
        a.wait_until(lambda c: c.mobs(10, "object"), 5.0); cart = a.mobs(10, "object")[0]
        give(a, DIAMOND, 20)
        def visit():
            a.win = None; a.interact(cart["eid"]); a.wait_until(lambda c: c.win is not None, 6.0); time.sleep(0.3)
        visit(); a.click(54); a.click(0); a.settle(); a.close_window()
        visit(); inside = sum(s[1] for s in a.win[2][:27] if s[0] == DIAMOND)
        a.click(1, 0, 0); a.settle(); inside = sum(s[1] for s in a.win[2][:27] if s[0] == DIAMOND)
        a.close_window(); resync(a)
        check((inside, total(a, DIAMOND)) == (20, 0), f"{inside} in the cart, {total(a, DIAMOND)} held, of 20")
    return "20 diamonds put in a chest minecart are still there"


@proof("Dupe : un coffre cassé ferme la fenêtre ouverte")
def broken_chest_window():
    with Arena(mode=0) as w:
        a = w.a
        a.cmd("/clear", 0.3)
        chest = block_near(a, CHEST)
        give(a, DIAMOND, 30)
        a.open(chest, "minecraft:chest"); a.click(54); a.click(0); a.settle()
        check(a.win[2][0][:2] == (DIAMOND, 30), f"the chest holds {a.win[2][0]}")
        a.cmd("/setblock %d %d %d air" % chest, 0.5)
        a.click(0, 0, 1); time.sleep(0.5)
        resync(a)
        check(total(a, DIAMOND) == 0, f"items came out of a chest that is gone: {total(a, DIAMOND)}")
    return "clicking in the window of a removed chest gives nothing"


@proof("Dupe : la pile tenue à la souris tombe à la mort")
def death_cursor():
    with Arena(mode=0) as w:
        a = w.a
        a.cmd("/clear", 0.3); a.tp(8.5, Y, 8.5)
        give(a, DIAMOND, 30); a.click(36); a.settle()
        check(a.cursor[:2] == (DIAMOND, 30), f"cursor holds {a.cursor}")
        a.cmd("/kill Anna", 1.0)
        dropped = sum(e["meta"].get(10, EMPTY)[1] for e in a.items(DIAMOND))
        a.respawn(); resync(a)
        kept = total(a, DIAMOND)
        check(kept == 0 and dropped == 30, f"{kept} kept through death, {dropped} on the ground")
    return "the stack on the cursor falls with the rest"


@proof("Dupe : les enchantements ne passent pas à l'objet suivant")
def stale_tags():
    with Arena() as w:
        a = w.a
        a.cmd("/clear", 0.3); a.tp(8.5, Y, 8.5); a.hold(0)
        a.give(36, SWORD, 1, ench=[(16, 5)])
        a.look(0, 0); a.dig(4, 0, 0, 0, 0); time.sleep(0.4)       # Q throws the sword
        a.cmd("/give Anna 280 1", 0.6); resync(a)
        check(a.inv[36][0] == 280 and not a.inv[36][3], f"the stick in that slot is {a.inv[36]}")
    return "a stick landing where an enchanted sword was has no enchantment"


@proof("Dupe : planter n'écrase aucun bloc")
def plant_over_block():
    with Arena(mode=0) as w:
        a = w.a
        a.cmd("/clear", 0.3); a.tp(8.5, Y, 8.5)
        a.setblock(10, Y, 8, 60); a.setblock(10, Y + 1, 8, 7); time.sleep(0.3)   # bedrock above farmland
        a.hold(0); give(a, 295, 4)
        a.use_on((10, Y, 8)); time.sleep(0.5)
        check(a.block(10, Y + 1, 8)[0] == 7, f"seeds replaced bedrock with {a.block(10, Y + 1, 8)}")
    return "seeds under bedrock change nothing"


@proof("Dupe : pas de retour au lit sans être mort")
def respawn_alive():
    with Arena(mode=0) as w:
        a = w.a
        a.tp(30.5, Y, 30.5); time.sleep(0.5)
        a.pos_corrections.clear(); a.respawn()
        far = a.wait_until(lambda c: c.pos_corrections, 2.0)
        check(not far, f"a living player was sent back: {a.pos_corrections[-1:]}")
    return "asking to respawn while alive does nothing"


@proof("Dupe : deux joueurs martèlent la même case d'un coffre")
def two_on_one_chest():
    with Arena() as w:
        a = w.a
        pos = block_near(a, CHEST)
        b = w.player("Bob", mode=0)
        b.tp(8.5, Y, 9.5)
        for turn in range(8):
            a.cmd("/clear", 0.05); b.cmd("/clear", 0.05)
            a.put(36, (DIAMOND, 64, 0, b""))
            a.open(pos, "minecraft:chest")
            a.click(54); a.click(0); a.settle()               # 64 diamonds into the first slot
            b.open(pos, "minecraft:chest")

            def hammer(p):                                     # pick up and put down, without waiting
                for _ in range(1500):
                    p.click(0, item=EMPTY, wait=0)

            both = [threading.Thread(target=hammer, args=(p,)) for p in (a, b)]
            for t in both: t.start()
            for t in both: t.join()
            a.settle(30); b.settle(30)
            a.close_window(); b.close_window()
            resync(a); resync(b)
            a.open(pos, "minecraft:chest"); kept = sum(s[1] for s in a.win[2][:27] if s[0] == DIAMOND)
            for slot in range(27):                             # empty the chest for the next turn
                if a.win[2][slot][0] == DIAMOND:
                    a.click(slot, 0, 1)
            a.settle(); a.close_window(); resync(a)
            mine, theirs = total(a, DIAMOND), total(b, DIAMOND)
            check(mine + theirs <= 64, f"64 diamonds became {mine + theirs} on turn {turn + 1} ({kept} were in the chest)")
    return "24000 clicks by two players on one stack: never more than 64 diamonds"


@proof("Dupe : ouvrir une fenêtre par-dessus une autre")
def window_over_window():
    with Arena() as w:
        a = w.a
        anvil = block_near(a, ANVIL, 10, 8)
        a.setblock(10, Y, 9, SMITHING)
        time.sleep(0.3)
        a.put(36, (SWORD, 1, 1000, b"")); a.put(37, (SWORD, 1, 1200, b""))
        a.cmd("/xp 30L", 0.3)
        a.open(anvil, "minecraft:anvil")
        base = a.win[4]
        a.click(base + 27); a.click(0); a.click(base + 28); a.click(1); a.settle()
        a.open((10, Y, 9), "minecraft:")                       # no close in between
        a.click(2, 0, 0); a.click(a.win[4] + 5); a.settle()    # what is in the third slot?
        a.close_window(); resync(a)
        check(total(a, SWORD) <= 2, f"two swords became {total(a, SWORD)}")
    return f"two swords, {total(a, SWORD)} left after opening a second window: none made"


class Deaf:
    """A connection that still sends but never reads."""

    def __init__(self, sock):
        self.sock = sock

    def recv(self, n):
        time.sleep(0.2)
        raise socket.timeout()

    def __getattr__(self, name):
        return getattr(self.sock, name)


@proof("Dupe : se reconnecter pendant que l'ancienne session ne lit plus")
def stalled_session():
    with Arena() as w:
        a = w.a
        pos = block_near(a, CHEST)
        b = w.player("Bob", mode=0)
        b.cmd("/clear", 0.3); b.cmd("/give Bob 264 64", 0.5)
        b.wait_until(lambda c: total(c, DIAMOND) == 64, 5.0)    # dropped at their feet, then picked up
        time.sleep(0.3)
        b.close(); time.sleep(1.0)                  # the server remembers 64 diamonds
        b = w.player("Bob", mode=0)
        check(total(b, DIAMOND) == 64, f"Bob came back with {total(b, DIAMOND)} diamonds")
        b.tp(8.5, Y, 9.5)
        b.open(pos, "minecraft:chest")
        # stop reading, and make the server owe more than the connection holds
        b.ticking = False
        b.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        b.sock = Deaf(b.sock)
        for _ in range(30000):
            b.click(10, item=EMPTY, wait=0)         # an empty slot: a full window in reply
        time.sleep(2.0)
        again = None
        try:
            again = w.player("Bob", mode=0)
        except (RuntimeError, OSError, EOFError):
            pass                                    # refused until the old session is gone
        try:
            b.click(54, 0, 1, item=EMPTY)           # the old session, if still alive, stores its stack
        except OSError:
            pass
        time.sleep(1.0)
        held = total(again, DIAMOND) if again else 0
        a.open(pos, "minecraft:chest")
        kept = sum(s[1] for s in a.win[2][:27] if s[0] == DIAMOND)
        check(kept + held <= 64, f"64 diamonds became {kept + held}: {kept} in the chest, {held} on the new session")
    return f"{kept} diamonds in the chest, {held} on the new session: nothing doubled"


@proof("Dupe : deux connexions au même pseudo au même instant")
def twin_logins():
    with Arena() as w:
        a = w.a
        turns = 20
        for turn in range(turns):
            twins = [Player(w.srv.port, "Bob") for _ in range(2)]
            start = threading.Barrier(2)

            def enter(p):
                start.wait()
                try:
                    p.login()
                except (RuntimeError, OSError, EOFError):
                    pass

            both = [threading.Thread(target=enter, args=(p,)) for p in twins]
            for t in both: t.start()
            for t in both: t.join()
            time.sleep(0.4)
            a.chats.clear(); a.cmd("/list", 0.4)
            line = next((c for c in reversed(a.chats) if c.startswith("Players")), "")
            for p in twins: p.close()
            time.sleep(0.4)
            check("Anna" in line, f"no player list: {a.chats}")
            check(line.count("Bob") <= 1, f"turn {turn + 1}: {line}")
    return f"{turns} pairs of logins: never two Bobs in the world"


if __name__ == "__main__":
    main()
