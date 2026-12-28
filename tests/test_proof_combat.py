#!/usr/bin/env python3
"""1.9 combat for 1.21.1 players, next to 1.8.9 players who keep their own.

Bob plays 1.21.1, Anna 1.8.9. The expected numbers are the vanilla formulas,
worked out by hand."""
import struct
import time

import prooflib
from test_proof_modern import Modern, click, show, stack, varint, read_varint, position
prooflib.PROOFS.clear()  # that module's proofs are run by its own suite
from prooflib import *

Y = 101
SWORD_19, SHIELD_19, TOTEM_19 = 838, 1162, 1163
DIAMOND_ARMOR_19 = (868, 869, 870, 871)
TORCH_19 = 291
ELYTRA_19, ROCKET_19 = 773, 1112
ATTACK, SWING, USE, LOOK = 0x16, 0x36, 0x39, 0x1C


class Bob(Modern):
    """Also follows single slot updates, among them the off hand (slot 45)."""

    def _play(self, pid, body):
        super()._play(pid, body)
        if pid == 0x15 and body[0] == 0:
            _, at = read_varint(body, 1)
            slot = struct.unpack_from(">h", body, at)[0]
            self._slot(body, at + 2, slot)

    def swap_hands(self):
        self.sequence += 1
        self.send(0x24, varint(6) + position(0, 0, 0) + b"\0" + varint(self.sequence))

    def use(self, hand=0):
        self.sequence += 1
        self.send(USE, varint(hand) + varint(self.sequence) + struct.pack(">ff", 0.0, 0.0))

    def place_off(self, x, y, z, face=1):
        self.sequence += 1
        self.send(0x38, varint(1) + position(x, y, z) + varint(face)
                  + struct.pack(">fff?", 0.5, 1.0, 0.5, False) + varint(self.sequence))


def arena():
    """Anna south of Bob, face to face, both in survival without natural healing."""
    w = Arena(size=16, difficulty="normal").__enter__()
    m = Bob(w.srv.port, "Bob")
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


@proof("combat 1.9 : la main secondaire avec F, le bouclier et le totem")
def off_hand():
    w, m = arena()
    with m_closed(w, m):
        a = w.a
        give_modern(m, 36, SHIELD_19)
        m.send(0x2F, struct.pack(">h", 0))
        a.give(36, 276); a.hold(0)
        survive(w, m)
        heal(w, m)
        m.swap_hands()
        check(m.wait(lambda: m.slots.get(45) == (SHIELD_19, 1) and m.slots.get(36) is None),
              f"after F: off {m.slots.get(45)}, hand {m.slots.get(36)}")
        look(m, 0.0)
        m.use(hand=1)
        time.sleep(0.8)
        a.attack(bob_eid(w, m))
        time.sleep(1.0)
        check(m.health == 20.0, f"the off hand shield let {20 - m.health} through")
        # a totem in the off hand saves too
        give_modern(m, 45, TOTEM_19)
        a.cmd("/gamemode 0 Bob", 0.3)
        a.cmd("/effect Bob instant_damage 1 5", 0.2)
        check(m.wait(lambda: 0 < m.health < 20 and m.slots.get(45) is None, 5),
              f"health {m.health}, off hand {m.slots.get(45)}")
    return "F moves the shield to the off hand, it blocks from there, and an off hand totem saves"


@proof("combat 1.9 : poser depuis la main secondaire, la remplir au clic, la garder en revenant")
def off_hand_items():
    w, m = arena()
    with m_closed(w, m):
        a = w.a
        give_modern(m, 45, TORCH_19, 3)
        a.cmd("/gamemode 0 Bob", 0.3)
        m.send(0x2F, struct.pack(">h", 8))  # an empty hand
        time.sleep(0.3)
        m.place_off(12, Y - 1, 9)
        check(a.wait_block((12, Y, 9), 50), f"no torch: {a.block(12, Y, 9)}")
        check(m.wait(lambda: m.slots.get(45) == (TORCH_19, 2)), f"off hand {m.slots.get(45)}")
        # click the off hand slot: pick the torches up, put them in the inventory
        click(m, 0, 45, [], stack(TORCH_19, 2))
        check(m.wait(lambda: m.slots.get(45) is None), f"still in the off hand: {m.slots.get(45)}")
        click(m, 0, 20, [(20, stack(TORCH_19, 2))], b"\0")
        check(m.wait(lambda: m.slots.get(20) == (TORCH_19, 2)), f"slot 20: {m.slots.get(20)}")
        # and back, then leave and come back
        click(m, 0, 20, [(20, b"\0")], stack(TORCH_19, 2))
        click(m, 0, 45, [], b"\0")
        check(m.wait(lambda: m.slots.get(45) == (TORCH_19, 2)), f"off hand {m.slots.get(45)}")
        m.close()
        time.sleep(1.0)
        again = Bob(w.srv.port, "Bob")
        w.back = again
        check(again.wait(lambda: again.slots.get(45) == (TORCH_19, 2), 8),
              f"after coming back: off hand {again.slots.get(45)}")
        again.close()
    return "a torch placed from the off hand, the slot filled and emptied by clicks, kept on return"


def flags(m, eid):
    """The last entity flags the client was told for this entity."""
    last = None
    for body in m.got(0x58):
        who, at = read_varint(body, 0)
        if who == eid and body[at] == 0:
            last = body[at + 2]
    return last


def wings(m):
    """Is this client told that it glides?"""
    return (flags(m, m.eid) or 0) & 0x80 != 0


def glide_command(m):
    m.send(0x25, varint(m.eid) + varint(8) + varint(0))


def fly(m, dy, dx=0.0, steps=20):
    x, y, z = m.air
    for _ in range(steps):
        x, y = x + dx, y + dy
        m.send(0x1A, struct.pack(">ddd?", x, y, z, False))
        time.sleep(0.05)
    m.air = (x, y, z)


def take_off(w, m, height=40):
    m.pos = None                         # no more "standing still on the ground"
    w.a.cmd(f"/tp Bob 3 {Y + height} 12", 0.6)
    m.pos = None
    m.air = (3.0, float(Y + height), 12.0)
    fly(m, -0.2, steps=5)
    glide_command(m)
    check(m.wait(lambda: wings(m)), f"not gliding: flags {flags(m, m.eid)}")


@proof("élytre : planer, se poser sans mal, s'user, et la fusée")
def elytra():
    w, m = arena()
    with m_closed(w, m):
        a = w.a
        give_modern(m, 36, ELYTRA_19)
        m.send(0x2F, struct.pack(">h", 0))
        time.sleep(0.2)
        m.use()                          # a right click puts it on
        check(m.wait(lambda: m.slots.get(6) == (ELYTRA_19, 1)), f"chest: {m.slots.get(6)}")
        give_modern(m, 36, ROCKET_19, 3)
        survive(w, m)
        heal(w, m)
        glide_command(m)                 # on the ground: refused
        time.sleep(0.6)
        check(not wings(m), "gliding from the ground")
        take_off(w, m)
        sets = len(m.got(0x13))
        fly(m, 0.0, steps=100)           # five seconds without falling: not a cheat
        check(not m.closed and wings(m), f"kicked or dropped: {m.kicked}")
        check(len(m.got(0x13)) > sets, "the wings did not wear")
        before, removed = set(m.ents), len(m.got(0x42))
        m.use()                          # a rocket
        check(m.wait(lambda: m.slots.get(36) == (ROCKET_19, 2)), f"rockets: {m.slots.get(36)}")
        check(m.wait(lambda: set(m.ents) - before, 3), "no rocket entity")
        # 41 : firework_rocket dans le registre 1.21.1 (0 est un allay)
        kinds = [m.ents[e][0] for e in set(m.ents) - before if e in m.ents]
        check(41 in kinds, f"the rocket is shown as entity type {kinds}")
        fly(m, 0.0, steps=50)            # it burns out after a second or two
        check(len(m.got(0x42)) > removed, "the rocket was never removed")
        fly(m, -0.3, dx=0.0, steps=130)  # down to the ground, gently
        m.send(0x1A, struct.pack(">ddd?", m.air[0], float(Y), m.air[2], True))
        m.pos = (m.air[0], float(Y), m.air[2])
        check(m.wait(lambda: not wings(m), 3), "still gliding on the ground")
        time.sleep(0.5)
        check(m.health == 20.0, f"a gentle landing took {20 - m.health}")
        # the same height without wings hurts
        m.command("gamemode 1")
        time.sleep(0.3)
        m.creative(6, ELYTRA_19, 0)
        time.sleep(0.2)
        m.pos = None
        a.cmd(f"/tp Bob 3 {Y + 12} 12", 0.6)
        m.pos = None
        a.cmd("/gamemode 0 Bob", 0.3)
        m.air = (3.0, float(Y + 12), 12.0)
        glide_command(m)
        fly(m, -0.4, steps=30)
        m.send(0x1A, struct.pack(">ddd?", 3.0, float(Y), 12.0, True))
        m.pos = (3.0, float(Y), 12.0)
        check(m.wait(lambda: m.health is not None and m.health < 20, 3), "a fall without wings did nothing")
    return "put on by a click, glides 5 s, wears, boosts with a rocket, lands unhurt"


@proof("élytre : foncer dans un mur fait mal")
def elytra_wall():
    w, m = arena()
    with m_closed(w, m):
        a = w.a
        give_modern(m, 6, ELYTRA_19)
        for y in range(Y + 25, Y + 45):
            a.setblock(14, y, 12, 1)
        survive(w, m)
        heal(w, m)
        take_off(w, m, 36)
        m.air = (3.6, m.air[1], m.air[2])
        fly(m, -0.05, dx=1.0, steps=10)  # one block a step, up to the wall at x = 14
        fly(m, -0.05, dx=0.0, steps=3)   # and stopped dead
        check(m.wait(lambda: m.health < 20, 3), f"no harm from the wall: {m.health}")
        check(12.0 <= m.health <= 15.0, f"the wall took {20 - m.health}")
    return "stopping dead against a wall at one block a tick hurts"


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
