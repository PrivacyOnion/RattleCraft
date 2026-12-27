#!/usr/bin/env python3
"""1.9 combat for 1.21.1 players, next to 1.8.9 players who keep their own.

Bob plays 1.21.1, Anna 1.8.9. The expected numbers are the vanilla formulas,
worked out by hand."""
import struct
import time

import prooflib
from test_proof_modern import Modern, show, varint
prooflib.PROOFS.clear()  # that module's proofs are run by its own suite
from prooflib import *

Y = 101
SWORD_19, SHIELD_19, TOTEM_19 = 838, 1162, 1163
DIAMOND_ARMOR_19 = (868, 869, 870, 871)
ATTACK, SWING, USE, LOOK = 0x16, 0x36, 0x39, 0x1C


def arena():
    """Anna south of Bob, face to face, both in survival without natural healing."""
    w = Arena(size=16, difficulty="normal").__enter__()
    m = Modern(w.srv.port, "Bob")
    check(m.wait(lambda: m.pos and m.blocks, 10), "the 1.21.1 player never spawned")
    w.a.cmd("/gamerule naturalRegeneration false", 0.2)
    show(m, w.a, 10, 10)          # Anna at z 10.5, Bob at z 8.5
    w.a.tp(10.5, Y, 10.5)
    return w, m


def survive(w, m):
    for name in ("Anna", "Bob"):
        w.a.cmd(f"/gamemode 0 {name}", 0.3)


def heal(w, m):
    for name in ("Anna", "Bob"):
        w.a.cmd(f"/effect {name} instant_health 1 9", 0.3)
    check(m.wait(lambda: m.health == 20.0) and w.a.wait_until(lambda c: c.health == 20.0), "not healed")


def give_modern(m, slot, item, count=1):
    m.command("gamemode 1")
    time.sleep(0.3)
    m.creative(slot, item, count)
    time.sleep(0.2)


def look(m, yaw):
    m.send(LOOK, struct.pack(">ff?", yaw, 0.0, True))
    time.sleep(0.3)


def bob_eid(w, m):
    check(m.wait(lambda: m.eid is not None), "no id")
    return m.eid


def bob_hits(m, target):
    m.send(ATTACK, varint(target) + varint(1) + b"\0")
    m.send(SWING, varint(0))


def lost(who, before, expected, what):
    end = time.monotonic() + 3
    while time.monotonic() < end and (who.health is None or who.health >= before - 0.01):
        time.sleep(0.05)
    time.sleep(0.3)
    got = before - who.health
    check(abs(got - expected) < 0.06, f"{what}: lost {got:.2f}, expected {expected:.2f}")


@proof("combat 1.9 : la recharge du coup compte pour un joueur 1.21.1")
def cooldown():
    w, m = arena()
    with m_closed(w, m):
        a = w.a
        give_modern(m, 36, SWORD_19)
        survive(w, m)
        heal(w, m)
        time.sleep(1.2)                     # a diamond sword takes 0.625 s
        bob_hits(m, a.eid)
        lost(a, 20.0, 7.0, "a charged diamond sword")
        heal(w, m)
        time.sleep(1.2)
        m.send(SWING, varint(0))            # the arm was just swung: no charge left
        bob_hits(m, a.eid)
        check(a.wait_until(lambda c: c.health < 20, 3), "the second swing did nothing")
        check(18.4 <= a.health <= 18.65, f"a sword swung twice in a row took {20 - a.health:.2f}")
        # the 1.8.9 player keeps 1.8 combat: 8 damage however fast
        heal(w, m)
        time.sleep(0.8)
        a.cmd("/gamemode 1 Anna", 0.3)
        a.give(36, 276); a.hold(0)
        a.cmd("/gamemode 0 Anna", 0.3)
        a.swing()
        a.attack(bob_eid(w, m))
        lost(m, 20.0, 8.0, "a 1.8.9 diamond sword")
    return "1.21.1: 7 damage charged, 1.4 when spammed; 1.8.9: its own 8"


@proof("combat 1.9 : l'armure 1.9 protège le joueur 1.21.1, la 1.8 le joueur 1.8.9")
def armor():
    w, m = arena()
    with m_closed(w, m):
        a = w.a
        give_modern(m, 36, SWORD_19)
        for i, item in enumerate(DIAMOND_ARMOR_19):
            m.creative(5 + i, item, 1)
        a.give(36, 276); a.hold(0)
        for i, item in enumerate((310, 311, 312, 313)):
            a.give(5 + i, item)
        survive(w, m)
        heal(w, m)
        time.sleep(1.2)
        a.attack(bob_eid(w, m))
        # 20 points, toughness 8: 8 * (1 - (20 - 8 / 4) / 25)
        lost(m, 20.0, 2.24, "1.9 armour against 8")
        heal(w, m)
        time.sleep(1.2)
        bob_hits(m, a.eid)
        lost(a, 20.0, 1.4, "1.8 armour against 7")
    return "8 damage does 2.24 through diamond on 1.21.1; 7 does 1.4 on 1.8.9"


@proof("combat 1.9 : le bouclier arrête les coups de face, une hache le désarme")
def shield():
    w, m = arena()
    with m_closed(w, m):
        a = w.a
        give_modern(m, 36, SHIELD_19)
        a.give(36, 276); a.hold(0)
        survive(w, m)
        heal(w, m)
        m.send(0x2F, struct.pack(">h", 0))
        look(m, 0.0)                        # +z, towards Anna
        m.send(USE, varint(0) + varint(1) + struct.pack(">ff", 0.0, 0.0))
        time.sleep(0.8)
        a.attack(bob_eid(w, m))
        time.sleep(1.0)
        check(m.health == 20.0, f"the shield let {20 - m.health} through")
        look(m, 180.0)                      # turned away
        a.attack(bob_eid(w, m))
        lost(m, 20.0, 8.0, "a hit in the back")
        heal(w, m)
        look(m, 0.0)
        time.sleep(0.8)
        a.cmd("/gamemode 1 Anna", 0.3)
        a.give(36, 258)                     # iron axe
        a.cmd("/gamemode 0 Anna", 0.3)
        a.attack(bob_eid(w, m))
        time.sleep(1.0)
        check(m.health == 20.0, f"the axe went through the shield: {m.health}")
        a.attack(bob_eid(w, m))             # disabled for 5 s now
        check(m.wait(lambda: m.health < 19.0, 3), "an axe did not disable the shield")
    return "front hits stopped, back hit lands, an axe disables the shield"


@proof("combat 1.9 : le totem sauve de la mort et se consume")
def totem():
    w, m = arena()
    with m_closed(w, m):
        a = w.a
        give_modern(m, 36, TOTEM_19)
        a.give(36, 449); a.hold(0)
        survive(w, m)
        m.send(0x2F, struct.pack(">h", 0))
        time.sleep(0.3)
        for name, who in (("Anna", a), ("Bob", m)):
            a.cmd(f"/effect {name} instant_damage 1 5", 0.1)
            check(who.health is not None, "no health")
        check(a.wait_until(lambda c: 0 < c.health < 20 and c.inv[36][0] != 449, 5),
              f"1.8.9: health {a.health}, holds {a.inv[36][:3]}")
        check(m.wait(lambda: 0 < m.health < 20 and m.slots.get(36) is None, 5),
              f"1.21.1: health {m.health}, holds {m.slots.get(36)}")
        time.sleep(1.0)                     # past the half second of invulnerability
        a.cmd("/effect Anna instant_damage 1 5", 0.1)
        check(a.wait_until(lambda c: c.health == 0, 5), f"a second blow must kill: {a.health}")
    return "a totem in hand leaves the player alive on both versions, once"


class m_closed:
    """Close the 1.21.1 client and the arena, whatever happens."""

    def __init__(self, w, m):
        self.w, self.m = w, m

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.m.close()
        self.w.__exit__(*exc)


if __name__ == "__main__":
    main()
