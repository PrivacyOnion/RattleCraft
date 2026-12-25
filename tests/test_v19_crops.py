#!/usr/bin/env python3
"""AURA-Rattle v19 B : cultures 1.8.9, effets joueur serveur, NBT slot.
A lancer APRES integration de v19-parts/crops-effects-nbt.txt
(avant integration : plantation/bonemeal/drops carotte/effets tickes/
NBT nomme doivent echouer, c'est le but).
Usage: python3 test_v19_crops.py <port>   (serveur frais, offline)
"""
import os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t


def block_changes(events):
    out = []
    for pid, pl in events:
        if pid == 0x23 and len(pl) >= 9:
            pos = t.decode_position(struct.unpack(">q", pl[:8])[0])
            state, _ = t.decode_varint(pl, 8)
            out.append((pos, state))
    return out


def effects(events):
    out = []
    for pid, pl in events:
        if pid == 0x1D:
            eid, p = t.decode_varint(pl, 0)
            if p + 2 <= len(pl):
                dur, _ = t.decode_varint(pl, p + 2)
                out.append((pl[p], pl[p + 1], dur))  # id, amp, duree
    return out


def removed_effects(events):
    out = []
    for pid, pl in events:
        if pid == 0x1E:
            eid, p = t.decode_varint(pl, 0)
            if p < len(pl):
                out.append(pl[p])
    return out


def healths(events):
    return [struct.unpack(">f", pl[:4])[0]
            for pid, pl in events if pid == 0x06 and len(pl) >= 4]


def drop_item_ids(events):
    # Entity Metadata 0x1C : eid varint, 0xAA (slot index 10 type 5),
    # slot (i16 id, u8 count, i16 damage, NBT...)
    out = []
    for pid, pl in events:
        if pid == 0x1C:
            eid, p = t.decode_varint(pl, 0)
            if p + 3 <= len(pl) and pl[p] == 0xAA:
                out.extend([struct.unpack(">h", pl[p + 1:p + 3])[0]] * pl[p+3])
    return out


def dig(a, x, y, z):
    a.conn.send_packet(0x07, bytes([0]) + t.encode_position(x, y, z)
                       + bytes([1]))


def nbt_compound_display(name):
    def named(tag, s):
        b = s.encode()
        return bytes([tag]) + struct.pack(">H", len(b)) + b
    inner = named(8, "Name") + struct.pack(">H", len(name)) + name.encode()
    return (b"\x0a\x00\x00" + named(10, "display") + inner + b"\x00\x00")


def main():
    a = t.Client("AliceV19").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look
                      and c.eid, 12.0)
    t.step("login v19", ok, f"{a.position_look}")
    px, py, pz = a.position_look or (8.5, 64.0, 8.5)
    bx, by, bz = int(px) + 6, int(py), int(pz) + 6
    a.send_chat("/op AliceV19"); a.send_chat("/gamemode 1")
    a.send_chat("/time set 1000"); time.sleep(0.5)
    a.send_position(bx + 0.5, by + 2.0, bz + 0.5)

    # --- Plantation : graines sur farmland -> ble age 0 (59<<4) ---
    a.send_chat(f"/setblock {bx} {by} {bz} 60 7"); time.sleep(0.3)
    t.creative_set(a, 36, 295, 64)
    a.conn.send_packet(0x09, struct.pack(">h", 0)); time.sleep(0.2)
    mark = a.snapshot(); a.place_block((bx, by, bz), 1, 295); time.sleep(0.6)
    t.step("plantation graines -> ble 59 age 0",
           ((bx, by + 1, bz), 59 << 4) in block_changes(a.events_since(mark)),
           f"{block_changes(a.events_since(mark))}")

    # --- Poudre d'os : +2..5 par usage, 4 usages => age 7 garanti ---
    t.creative_set(a, 36, 351, 64, 15); time.sleep(0.2)
    mark = a.snapshot()
    for _ in range(4):
        a.place_block((bx, by + 1, bz), 1, 351); time.sleep(0.3)
    states = [s for pos, s in block_changes(a.events_since(mark))
              if pos == (bx, by + 1, bz)]
    t.step("bonemeal x4 -> ble age 7",
           bool(states) and states[-1] == (59 << 4 | 7), f"{states}")

    # --- Croissance random tick : champ hydrate age 6, speed 100 ---
    # Probabilite conditionnelle exacte 1/6 (plein champ hydrate) ;
    # avec 49 plants et speed 100, aucun passage en 6 s serait
    # astronomiquement improbable dans les deux samplings (v17 ou
    # sections vanilla).
    for dx in range(-3, 4):
        for dz in range(-3, 4):
            a.send_chat(f"/setblock {bx+dx} {by} {bz+4+dz} 60 7")
            a.send_chat(f"/setblock {bx+dx} {by+1} {bz+4+dz} 59 6")
    a.send_chat("/gamerule randomTickSpeed 100"); time.sleep(0.3)
    mark = a.snapshot(); time.sleep(6.0)
    grown = [1 for pos, s in block_changes(a.events_since(mark))
             if s == (59 << 4 | 7)]
    a.send_chat("/gamerule randomTickSpeed 3")
    t.step("random tick : ble age 6 -> 7 (champ hydrate)",
           len(grown) >= 1, f"{len(grown)} passages age 7")

    # --- Drops : carotte mature -> items 391 (pas le bloc 141) ---
    a.send_chat("/gamemode 0"); time.sleep(0.3)
    a.send_chat(f"/setblock {bx+2} {by+1} {bz} 141 7"); time.sleep(0.3)
    t.creative_set(a, 36, -1)
    a.conn.send_packet(0x09, struct.pack(">h", 0)); time.sleep(0.2)
    mark = a.snapshot(); dig(a, bx + 2, by + 1, bz); time.sleep(2.0)
    ids = drop_item_ids(a.events_since(mark))
    t.step("drop carotte mature = 391 x1..4, jamais bloc 141",
           1 <= ids.count(391) <= 4 and 141 not in ids, f"{ids}")

    # --- Drops : verrue mature -> 372 x2..4 ---
    a.send_chat(f"/setblock {bx+3} {by+1} {bz} 115 3"); time.sleep(0.3)
    mark = a.snapshot(); dig(a, bx + 3, by + 1, bz); time.sleep(2.0)
    ids = drop_item_ids(a.events_since(mark))
    t.step("drop verrue mature = 372 x2..4",
           2 <= ids.count(372) <= 4, f"{ids}")

    # --- Effets : poison ticke cote serveur (sante baisse) ---
    a.send_chat("/heal"); time.sleep(0.3)
    mark = a.snapshot()
    a.send_chat("/effect AliceV19 poison 3 0"); time.sleep(2.6)
    ev = a.events_since(mark)
    t.step("poison 0x1D id 19", any(e[0] == 19 for e in effects(ev)),
           f"{effects(ev)}")
    hs = healths(ev)
    t.step("poison degats serveur (sante < 20, >= 1)",
           bool(hs) and min(hs) < 20.0 and min(hs) >= 1.0, f"{hs}")

    # --- Effets : noms 20..23 + clear ---
    mark = a.snapshot()
    a.send_chat("/effect AliceV19 health_boost 30 0"); time.sleep(0.6)
    t.step("health_boost id 21 accepte",
           any(e[0] == 21 for e in effects(a.events_since(mark))),
           f"{effects(a.events_since(mark))}")
    mark = a.snapshot()
    a.send_chat("/effect AliceV19 clear"); time.sleep(0.6)
    t.step("/effect clear -> 0x1E",
           21 in removed_effects(a.events_since(mark)),
           f"{removed_effects(a.events_since(mark))}")

    # --- Lait : retire un effet actif cote serveur ---
    a.send_chat("/effect AliceV19 speed 60 0"); time.sleep(0.5)
    # Before survival: the server refuses creative items there.
    a.send_chat("/gamemode 1"); time.sleep(0.2)
    t.creative_set(a, 36, 335, 1); time.sleep(0.2)
    a.send_chat("/gamemode 0"); time.sleep(0.2)
    a.conn.send_packet(0x09, struct.pack(">h", 0)); time.sleep(0.2)
    mark = a.snapshot(); a.place_block((0, 0, 0), 255, 335); time.sleep(2.2)  # 32 ticks
    t.step("lait -> 0x1E vitesse (id 1)",
           1 in removed_effects(a.events_since(mark)),
           f"{removed_effects(a.events_since(mark))}")

    # --- NBT slot : item nomme en creatif, relu via curseur 0x2F ---
    a.send_chat("/gamemode 1"); time.sleep(0.3)
    payload = (struct.pack(">h", 36)
               + struct.pack(">hBh", 276, 1, 0)
               + nbt_compound_display("EpeeV19"))
    a.conn.send_packet(0x10, payload); time.sleep(0.3)
    mark = a.snapshot(); t.click(a, 0, 36); time.sleep(0.6)
    found = any(pid == 0x2F and b"EpeeV19" in pl and b"display" in pl
                for pid, pl in a.events_since(mark))
    t.step("NBT display.Name conserve (creatif -> curseur)", found,
           f"{[(hex(p), len(pl)) for p, pl in a.events_since(mark) if p == 0x2F]}")
    t.click(a, 0, 36); time.sleep(0.3)  # reposer l'item

    a.close()
    passed = sum(1 for _, ok, _ in t.RESULTS if ok)
    print(f"\n{passed}/{len(t.RESULTS)} PASS")
    return 0 if passed == len(t.RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
