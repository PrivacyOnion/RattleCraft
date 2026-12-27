#!/usr/bin/env python3
"""No item can be made out of nothing.

Each proof plays a trick a modified client can play, then counts what exists.
"""

from __future__ import annotations

import socket
import struct
import threading
import time

from prooflib import FLOOR, Arena, EMPTY, Player, check, main, proof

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
            line = next((c for c in reversed(a.chats) if c.startswith("Joueurs")), "")
            for p in twins: p.close()
            time.sleep(0.4)
            check("Anna" in line, f"no player list: {a.chats}")
            check(line.count("Bob") <= 1, f"turn {turn + 1}: {line}")
    return f"{turns} pairs of logins: never two Bobs in the world"


if __name__ == "__main__":
    main()
