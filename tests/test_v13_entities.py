#!/usr/bin/env python3
"""Tests v13 EntStore IA w19 : ombre (100 ticks) -> autorite.

Serveur frais requis (etat vierge, plugins copies) :
  ./target/release/rattlestone 25571   (cwd temporaire)
  python3 test_v13_entities.py 25571
Le log serveur doit contenir la ligne de promotion [entstore].
Preuves autorite distinctives vs ancienne IA : metadata variant
(WitherSkeleton/ElderGuardian/Slime taille 4), split slime en enfants
taille 2, bebe reproduction metadata age<0, drops+XPorbe via events,
despawn >128 blocs. Poursuite/melee/tir/creeper/brulure en regression.
"""
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t


def parse_spawn(pid, payload):
    if pid != 0x0F:
        return None
    eid, pos = t.decode_varint(payload, 0)
    kind = payload[pos]
    x, y, z = struct.unpack(">iii", payload[pos + 1:pos + 13])
    return {"eid": t.to_signed32(eid), "kind": kind,
            "pos": (x / 32.0, y / 32.0, z / 32.0)}


def parse_meta(pid, payload):
    if pid != 0x1C:
        return None
    eid, pos = t.decode_varint(payload, 0)
    entries = {}
    while pos < len(payload):
        header = payload[pos]
        pos += 1
        if header == 127:
            break
        mtype, index = header >> 5, header & 31
        if mtype == 0:
            entries[index] = struct.unpack(">b", payload[pos:pos + 1])[0]
            pos += 1
        elif mtype == 1:
            entries[index] = struct.unpack(">h", payload[pos:pos + 2])[0]
            pos += 2
        elif mtype == 2:
            entries[index] = struct.unpack(">i", payload[pos:pos + 4])[0]
            pos += 4
        elif mtype == 3:
            entries[index] = struct.unpack(">f", payload[pos:pos + 4])[0]
            pos += 4
        elif mtype == 4:
            entries[index], pos = t.parse_string(payload, pos)
        elif mtype == 5:
            entries[index], pos = t.parse_slot(payload, pos)
        elif mtype == 6:
            pos += 12
        elif mtype == 7:
            pos += 12
        else:
            return None
    return {"eid": t.to_signed32(eid), "entries": entries}


def find(client, mark, matcher, timeout=4.0):
    box = []

    def check(c):
        for pid, payload in c.events_since(mark):
            got = matcher(pid, payload)
            if got:
                box.append(got)
                return True
        return False

    return box[0] if client.wait_until(check, timeout) and box else None


def summon(client, name, kind, timeout=4.0):
    mark = client.snapshot()
    client.send_chat(f"/summon {name}")
    spawn = find(client, mark,
                 lambda pid, pl: (lambda s: s if s and s["kind"] == kind
                                  else None)(parse_spawn(pid, pl)), timeout)
    if not spawn:
        return None, None, mark
    meta = find(client, mark,
                lambda pid, pl: (lambda m: m if m and m["eid"] == spawn["eid"]
                                 and 6 in m["entries"] else None)(
                    parse_meta(pid, pl)), 2.0)
    return spawn, meta, mark


def attack(client, eid, times=1):
    for _ in range(times):
        client.conn.send_packet(0x02, t.encode_varint(eid) + t.encode_varint(1))
        time.sleep(0.55)  # a mob just hit cannot be hit again for half a second


def destroyed(client, mark, eid, timeout=4.0):
    def matcher(pid, payload):
        if pid != 0x13:
            return None
        count, pos = t.decode_varint(payload, 0)
        for _ in range(min(count, 64)):
            got, pos = t.decode_varint(payload, pos)
            if t.to_signed32(got) == eid:
                return True
        return None
    return find(client, mark, matcher, timeout) is not None


def main():
    a = t.Client("AliceV13").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look, 8.0)
    t.step("login+chunks v13", ok, f"eid={a.eid} pos={a.position_look}")
    px, py, pz = a.position_look or (8.5, 70.0, 8.5)

    meta0 = find(a, 0, lambda pid, pl: (lambda m: m if m and 6 in m["entries"]
                                        else None)(parse_meta(pid, pl)), 3.0)
    t.step("metadata initiale 0x1C sante index6", meta0 is not None,
           f"{meta0}")

    a.send_chat("/op AliceV13")
    a.send_chat("/gamemode 1")
    a.send_chat("/difficulty 2")
    a.send_chat("/time night")
    time.sleep(0.4)

    pig, pig_meta, _ = summon(a, "Pig", 90)
    t.step("ombre summon Pig + metadata hp10",
           pig is not None and pig_meta is not None
           and pig_meta["entries"].get(6) == 10.0, f"{pig} {pig_meta}")
    if pig:
        mark = a.snapshot()
        moved = find(a, mark, lambda pid, pl: (
            True if pid == 0x18 and t.to_signed32(
                t.decode_varint(pl, 0)[0]) == pig["eid"] else None), 3.0)
        t.step("ombre mouvements 0x18 (ancienne IA)", moved is not None)

    ws, ws_meta, _ = summon(a, "WitherSkeleton", 51)
    t.step("summon WitherSkeleton metadata type13=1",
           ws is not None and ws_meta is not None
           and ws_meta["entries"].get(13) == 1, f"{ws} {ws_meta}")
    eg, eg_meta, _ = summon(a, "ElderGuardian", 68)
    t.step("summon ElderGuardian metadata elder16=4 hp80",
           eg is not None and eg_meta is not None
           and eg_meta["entries"].get(16) == 4  # drapeau 1.8.9 "ancien"
           and eg_meta["entries"].get(6) == 80.0, f"{eg} {eg_meta}")
    vil, vil_meta, _ = summon(a, "Villager", 120)
    t.step("summon Villager metadata profession16",
           vil is not None and vil_meta is not None
           and 16 in vil_meta["entries"], f"{vil} {vil_meta}")

    mark = a.snapshot()
    a.send_chat("/summon PasUnMob")
    time.sleep(0.6)
    no_spawn = not any(pid == 0x0F for pid, _ in a.events_since(mark))
    t.step("summon inconnu refuse (pas de cochon silencieux)", no_spawn)

    # Promotion ombre -> autorite : 100 ticks = 5 s apres demarrage.
    time.sleep(6.0)

    p1, _, _ = summon(a, "Pig", 90)
    p2, _, _ = summon(a, "Pig", 90)
    baby = None
    if p1 and p2:
        t.creative_set(a, 36, 391, 64)
        a.conn.send_packet(0x09, struct.pack(">h", 0))
        time.sleep(0.2)
        mark = a.snapshot()
        for p in (p1, p2):
            a.conn.send_packet(0x02, t.encode_varint(p["eid"])
                               + t.encode_varint(0))
            time.sleep(0.2)

        def baby_matcher(pid, payload):
            m = parse_meta(pid, payload)
            if m and m["entries"].get(12, 0) < 0 \
                    and m["eid"] not in (p1["eid"], p2["eid"]):
                return m
            return None
        baby = find(a, mark, baby_matcher, 6.0)
    t.step("autorite reproduction bebe metadata age<0", baby is not None,
           f"{baby}")

    t.creative_set(a, 36, 276, 1)
    a.conn.send_packet(0x09, struct.pack(">h", 0))
    time.sleep(0.2)

    slime, slime_meta, _ = summon(a, "Slime", 55)
    t.step("summon Slime taille4 metadata16=4 hp16",
           slime is not None and slime_meta is not None
           and slime_meta["entries"].get(16) == 4
           and slime_meta["entries"].get(6) == 16.0, f"{slime} {slime_meta}")
    if slime:
        mark = a.snapshot()
        attack(a, slime["eid"], 4)

        def child_matcher(pid, payload):
            s = parse_spawn(pid, payload)
            if s and s["kind"] == 55 and s["eid"] != slime["eid"]:
                return s
            return None
        child = find(a, mark, child_matcher, 4.0)
        t.step("autorite split slime enfant 0x0F kind55", child is not None,
               f"{child}")
        t.step("slime parent detruit 0x13",
               destroyed(a, mark, slime["eid"], 2.0))
        if child:
            cmeta = find(a, mark, lambda pid, pl: (
                lambda m: m if m and m["eid"] == child["eid"]
                and m["entries"].get(16) == 2 else None)(
                parse_meta(pid, pl)), 2.0)
            t.step("enfant slime metadata taille16=2", cmeta is not None,
                   f"{cmeta}")

    pig2, _, _ = summon(a, "Pig", 90)
    if pig2:
        mark = a.snapshot()
        attack(a, pig2["eid"], 3)

        def drop_matcher(pid, payload):
            m = parse_meta(pid, payload)
            if m:
                slot = m["entries"].get(10)
                if slot and slot[0] in (319, 320):
                    return slot
            return None
        drop = find(a, mark, drop_matcher, 4.0)
        t.step("autorite drop porc 319/320 metadata slot", drop is not None,
               f"{drop}")
        orb = find(a, mark, lambda pid, pl: (
            struct.unpack(">h", pl[-2:])[0] if pid == 0x11 else None), 2.0)
        t.step("autorite orbe XP 0x11", orb is not None and orb > 0,
               f"xp={orb}")
        t.step("cochon detruit 0x13", destroyed(a, mark, pig2["eid"], 2.0))

    a.send_chat("/time night")
    a.send_chat("/gamemode 0")
    a.send_chat("/heal")
    time.sleep(0.3)
    zom, _, _ = summon(a, "Zombie", 54)
    hurt = None
    if zom:
        mark = a.snapshot()

        def hurt_matcher(pid, payload):
            if pid == 0x06 and len(payload) >= 4:
                health = struct.unpack(">f", payload[:4])[0]
                if health < 20.0:
                    return health
            return None
        hurt = find(a, mark, hurt_matcher, 8.0)
    t.step("autorite zombie poursuite+melee sante<20", hurt is not None,
           f"sante={hurt}")
    a.send_chat("/gamemode 1")
    a.send_chat("/heal")
    if zom:
        mark = a.snapshot()
        attack(a, zom["eid"], 4)
        t.step("zombie tue attaques Use Entity",
               destroyed(a, mark, zom["eid"], 3.0))

    a.send_chat("/gamemode 0")
    a.send_chat("/heal")
    time.sleep(0.3)
    skel, _, _ = summon(a, "Skeleton", 51)
    arrow = None
    if skel:
        mark = a.snapshot()

        def arrow_matcher(pid, payload):
            if pid != 0x0E:
                return None
            eid, pos = t.decode_varint(payload, 0)
            if payload[pos] == 60:
                return t.to_signed32(eid)
            return None
        arrow = find(a, mark, arrow_matcher, 8.0)
    t.step("autorite squelette tir fleche 0x0E type60", arrow is not None,
           f"fleche eid={arrow}")
    a.send_chat("/gamemode 1")
    a.send_chat("/heal")
    if skel:
        attack(a, skel["eid"], 4)

    a.send_chat("/gamemode 0")
    a.send_chat("/heal")
    time.sleep(0.3)
    creep, _, _ = summon(a, "Creeper", 50)
    if creep:
        mark = a.snapshot()

        def boom_matcher(pid, payload):
            if pid == 0x29:
                try:
                    name, _ = t.parse_string(payload, 0)
                except Exception:
                    return None
                if "explode" in name:
                    return name
            return None
        boom = find(a, mark, boom_matcher, 8.0)
        t.step("autorite creeper fuse explosion son", boom is not None,
               f"{boom}")
        t.step("creeper detruit apres explosion",
               destroyed(a, mark, creep["eid"], 3.0))
    a.send_chat("/gamemode 1")
    a.send_chat("/heal")

    a.send_chat("/time day")
    time.sleep(0.3)
    zom2, _, _ = summon(a, "Zombie", 54)
    flame = None
    if zom2:
        mark = a.snapshot()
        flame = find(a, mark, lambda pid, pl: (
            True if pid == 0x2A and len(pl) >= 4
            and struct.unpack(">i", pl[:4])[0] == 18 else None), 6.0)
    t.step("autorite zombie brulure soleil particules flamme",
           flame is not None)
    if zom2:
        attack(a, zom2["eid"], 4)

    a.send_chat("/time night")
    time.sleep(0.3)
    zom3, _, _ = summon(a, "Zombie", 54)
    if zom3:
        mark = a.snapshot()
        a.send_position(px + 200.0, py, pz)
        gone = destroyed(a, mark, zom3["eid"], 6.0)
        t.step("autorite despawn zombie >128 blocs 0x13", gone)
        a.send_position(px, py, pz)
        time.sleep(0.5)

    mark = a.snapshot()
    a.send_chat("/list")
    alive = a.wait_until(
        lambda c: any(pid == 0x02 for pid, _ in c.events_since(mark)), 3.0)
    t.step("serveur vivant fin de suite", alive)
    a.close()
    passed = sum(1 for _, ok, _ in t.RESULTS if ok)
    print(f"\n{passed}/{len(t.RESULTS)} PASS")
    return 0 if passed == len(t.RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
