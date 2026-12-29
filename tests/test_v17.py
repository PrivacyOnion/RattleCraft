#!/usr/bin/env python3
"""Rattlestone v17: Q/drop, PvP, ender chest, enclume, lait/pomme,
peche, mort/respawn, sprint, aventure, random tick (canne).
Serveur frais requis. Usage: python3 test_v17.py <port>"""
import os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t

def dig(c, status, x=0, y=64, z=0):
    c.conn.send_packet(0x07, bytes([status]) + t.encode_position(x, y, z) + b"\x00")

def use_air(c, item):
    # Block Placement face 255 = clic droit dans l'air
    c.place_block((0, 0, 0), 255, item)

def main():
    a = t.Client("AliceV17").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look and c.eid, 12.0)
    t.step("login v17", ok, f"{a.position_look} eid={a.eid}")
    px, py, pz = a.position_look or (8.5, 64.0, 8.5)
    bx, by, bz = int(px) + 3, int(py), int(pz) + 3
    a.send_chat("/op AliceV17"); a.send_chat("/gamemode 1"); time.sleep(0.4)

    # Q (statut 4) : 1 item ; Ctrl+Q (statut 3) : la pile
    t.creative_set(a, 36, 264, 5)
    a.conn.send_packet(0x09, struct.pack(">h", 0)); time.sleep(0.2)
    mark = a.snapshot(); dig(a, 4); time.sleep(0.6)
    drops = [p for pid, p in a.events_since(mark) if pid == 0x0E]
    t.step("Q jette 1 item (drop objet)", len(drops) >= 1, f"{len(drops)}")
    mark = a.snapshot(); dig(a, 3); time.sleep(0.6)
    # Vanilla drops one entity that carries the whole stack: metadata index 10, slot 264 x4.
    stack = b"\xaa" + struct.pack(">hB", 264, 4)
    metas = [p for pid, p in a.events_since(mark) if pid == 0x1C]
    t.step("Ctrl+Q jette la pile (1 entite x4)", any(stack in p for p in metas), f"{metas}")

    # Ender chest: poser bloc, ouvrir, deposer via curseur
    a.send_chat(f"/setblock {bx} {by} {bz} 130"); time.sleep(0.4)
    mark = a.snapshot(); a.place_block((bx, by, bz), 1, -1); time.sleep(0.6)
    wins = [p for pid, p in a.events_since(mark) if pid == 0x2D]
    t.step("ender chest fenetre minecraft:ender_chest",
           any(b"ender_chest" in p for p in wins), f"{wins}")
    a.close_window(10); time.sleep(0.2)

    # Enclume: deux epees usees -> resultat repare
    a.send_chat(f"/setblock {bx+1} {by} {bz} 1"); a.send_chat(f"/setblock {bx+1} {by+1} {bz} 145"); time.sleep(0.4)
    a.send_chat("/xp 10L"); time.sleep(0.2)
    mark = a.snapshot(); a.place_block((bx + 1, by + 1, bz), 1, -1); time.sleep(0.6)
    wins = [p for pid, p in a.events_since(mark) if pid == 0x2D]
    t.step("enclume fenetre minecraft:anvil",
           any(b"anvil" in p for p in wins), f"{wins}")
    # curseur = epee diamant damage 100, clic slot0; idem slot1
    for slot in (0, 1):
        t.creative_set(a, 36, 276, 1, 100)
        # prendre depuis inventaire bas: slot fenetre = 3 + (36-9)=30
        t.click(a, 8, 30); time.sleep(0.3)
        mark = a.snapshot(); t.click(a, 8, slot); time.sleep(0.5)
    # The result arrives in Window Items (0x30) of the anvil window.
    wins = [t.slot_items(p) for pid, p in a.events_since(mark) if pid == 0x30 and p[0] == 8]
    t.step("enclume resultat reparation (slot 2)",
           any(len(w) > 2 and w[2] and w[2][0] == 276 for w in wins), f"{[w[:3] for w in wins]}")
    a.close_window(8); time.sleep(0.2)

    # Lait: retire les effets (paquets 0x1E)
    # The server refuses creative items in survival, so take the items first.
    t.creative_set(a, 36, 335, 1); t.creative_set(a, 37, 322, 1)
    t.creative_set(a, 38, 346, 1); time.sleep(0.2)
    a.send_chat("/gamemode 0"); time.sleep(0.3)
    a.conn.send_packet(0x09, struct.pack(">h", 0)); time.sleep(0.2)
    a.send_chat("/effect AliceV17 speed 60 0"); a.send_chat("/effect AliceV17 strength 60 0"); time.sleep(0.3)
    mark = a.snapshot(); use_air(a, 335); a.stand(2.2)  # drinking takes 32 ticks
    removes = [p for pid, p in a.events_since(mark) if pid == 0x1E]
    t.step("lait retire les effets actifs (0x1E)", len(removes) == 2, f"{len(removes)}")

    # Pomme doree: effets regen/absorption 0x1D
    a.conn.send_packet(0x09, struct.pack(">h", 1))
    time.sleep(0.2); mark = a.snapshot(); use_air(a, 322); a.stand(2.2)
    effs = [p for pid, p in a.events_since(mark) if pid == 0x1D]
    t.step("pomme doree effets 0x1D", len(effs) >= 2, f"{len(effs)}")

    # Peche: eau a cote, lancer + relever -> drop ou xp
    # A real pond on a stone bed: the bobber must land in water whatever the
    # terrain around spawn looks like.
    a.send_chat(f"/fill {bx} {by-2} {bz-2} {bx+6} {by-2} {bz+14} 1"); time.sleep(0.3)
    a.send_chat(f"/fill {bx} {by} {bz-2} {bx+6} {by+4} {bz+14} 0"); time.sleep(0.3)
    a.send_chat(f"/fill {bx} {by-1} {bz-2} {bx+6} {by-1} {bz+14} 9"); time.sleep(0.3)
    a.send_chat(f"/tp {bx+3} {by+1} {bz}"); time.sleep(0.5)
    a.send_position(bx + 3.5, by + 1.0, bz + 0.5); time.sleep(0.3)
    a.conn.send_packet(0x09, struct.pack(">h", 2)); time.sleep(0.2)
    cast = a.snapshot(); use_air(a, 346)
    # Vanilla : on ferre quand le flotteur plonge (eclaboussure), pas avant.
    deadline = time.monotonic() + 50
    while time.monotonic() < deadline and not any(pid == 0x29 and b"random.splash" in p for pid, p in a.events_since(cast)):
        time.sleep(0.2)
    mark = a.snapshot(); use_air(a, 346); time.sleep(0.8)
    got = [p for pid, p in a.events_since(mark) if pid in (0x0E, 0x1F)]
    t.step("peche relever: loot/xp", len(got) >= 1, f"{len(got)}")

    # PvP: B survie, A attaque B a l'epee
    b = t.Client("BobV17").login()
    b.wait_until(lambda c: c.eid and c.position_look, 12.0)
    a.send_chat("/gamemode 0 BobV17"); time.sleep(0.4)
    t.creative_set(a, 36, 276, 1)
    a.conn.send_packet(0x09, struct.pack(">h", 0)); time.sleep(0.2)
    a.send_chat("/tp BobV17 AliceV17"); time.sleep(0.5)  # within sword reach
    mark = b.snapshot()
    a.conn.send_packet(0x02, t.encode_varint(b.eid) + t.encode_varint(1))
    time.sleep(0.8)
    health = [p for pid, p in b.events_since(mark) if pid == 0x06]
    hurt = False
    for p in health:
        if len(p) >= 4 and struct.unpack(">f", p[:4])[0] < 20.0:
            hurt = True
    t.step("PvP degats epee diamant (sante B < 20)", hurt, f"{health}")

    # Sprint: Entity Action 3 accepte, serveur vivant
    a.conn.send_packet(0x0B, t.encode_varint(a.eid) + t.encode_varint(3))
    time.sleep(0.3)
    t.step("sprint Entity Action accepte", a.alive)

    # Aventure: casse refusee (pas de block change air)
    a.send_chat("/gamemode 2"); time.sleep(0.3)
    a.send_chat(f"/setblock {bx+5} {by} {bz} 1"); time.sleep(0.3)
    mark = a.snapshot(); dig(a, 0, bx + 5, by, bz); time.sleep(0.6)
    # Only this block: grass and leaves around the player change on their own (RC-13).
    # The server may resend the stone itself, but never air.
    air = [p for pid, p in a.events_since(mark) if pid == 0x23
           and t.decode_position(struct.unpack(">q", p[:8])[0]) == (bx + 5, by, bz)
           and t.decode_varint(p, 8)[0] >> 4 == 0]
    t.step("aventure: casse refusee", not air, f"{len(air)}")
    a.send_chat("/gamemode 1"); time.sleep(0.3)

    # Random tick: canne a sucre pres de l'eau pousse (speed force)
    a.send_chat("/gamerule randomTickSpeed 100"); time.sleep(0.3)
    cx, cy, cz = int(px) + 1, int(py), int(pz) + 1
    a.send_chat(f"/setblock {cx} {cy-1} {cz} 12")
    a.send_chat(f"/setblock {cx+1} {cy-1} {cz} 9")
    a.send_chat(f"/setblock {cx} {cy} {cz} 83")
    a.send_position(cx + 0.5, cy + 1.0, cz + 0.5)
    mark = a.snapshot(); time.sleep(4.0)
    changes = [p for pid, p in a.events_since(mark) if pid == 0x23]
    t.step("random tick: changements de blocs (croissance)",
           len(changes) >= 1, f"{len(changes)}")
    a.send_chat("/gamerule randomTickSpeed 3"); time.sleep(0.2)

    # Mort + respawn: /kill soi (survie), Client Status 0
    a.send_chat("/gamemode 0"); time.sleep(0.3)
    mark = a.snapshot()
    a.send_chat("/kill"); time.sleep(0.4); a.send_position(px, py, pz); time.sleep(0.8)
    chats = [p.decode("utf-8", "replace") for pid, p in a.events_since(mark) if pid == 2]
    t.step("mort: message de mort", any("died" in c for c in chats), f"{chats}")
    mark = a.snapshot(); a.client_status_respawn(); time.sleep(1.5)
    health = [p for pid, p in a.events_since(mark) if pid == 0x06]
    full = any(len(p) >= 4 and struct.unpack(">f", p[:4])[0] >= 20.0 for p in health)
    t.step("respawn Client Status: sante pleine", full, f"{health}")

    a.close(); b.close()
    passed = sum(1 for _, ok, _ in t.RESULTS if ok)
    print(f"\n{passed}/{len(t.RESULTS)} PASS")
    return 0 if passed == len(t.RESULTS) else 1

if __name__ == "__main__":
    sys.exit(main())
