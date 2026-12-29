#!/usr/bin/env python3
"""Rattlestone v18: spawner, beacon, equipement mobs, chat couleurs,
resource pack (properties requis), banniere, wagonnet coffre,
monument (setblock prismarine + tp), neige/meteo.
Serveur frais avec server.properties resource-pack=https://example.invalid/pack.zip
Usage: python3 test_v18.py <port>"""
import os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t

def main():
    a = t.Client("AliceV18").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look and c.eid, 12.0)
    t.step("login v18", ok, f"{a.position_look}")
    packs = [p for pid, p in a.events if pid == 0x48]
    t.step("resource pack 0x48 envoye au login",
           any(b"example.invalid" in p for p in packs), f"{packs}")
    px, py, pz = a.position_look or (8.5, 64.0, 8.5)
    bx, by, bz = int(px) + 4, int(py), int(pz) + 4
    a.send_chat("/op AliceV18"); a.send_chat("/gamemode 1"); time.sleep(0.4)

    # Chat couleurs section
    mark = a.snapshot()
    a.send_chat("/say \u00a7cRouge \u00a7lgras")
    time.sleep(0.6)
    chats = [p.decode("utf-8", "replace") for pid, p in a.events_since(mark) if pid == 2]
    t.step("chat couleurs section -> JSON red/bold",
           any('"red"' in c and '"bold"' in c for c in chats), f"{chats}")

    # Equipement mob: summon zombie, paquet 0x04 possible (deterministe
    # par eid, on summon plusieurs)
    mark = a.snapshot()
    for i in range(6):
        a.send_chat(f"/summon Zombie {bx+i} {by+1} {bz}")
        time.sleep(0.25)
    time.sleep(0.8)
    equips = [p for pid, p in a.events_since(mark) if pid == 0x04]
    t.step("equipement mobs 0x04 (arme/armure)", len(equips) >= 1, f"{len(equips)}")

    # Spawner: poser 52 pres du joueur, attendre spawn
    a.send_chat("/kill @e"); time.sleep(0.5)
    # @e comprend le joueur : comme le client vanilla, il reapparait.
    a.conn.send_packet(0x16, b"\x00"); time.sleep(0.5)
    a.send_chat(f"/setblock {bx} {by+1} {bz+4} 52")
    a.send_position(bx + 0.5, by + 1.0, bz + 0.5)
    mark = a.snapshot(); time.sleep(3.0)
    spawns = [p for pid, p in a.events_since(mark) if pid == 0x0F]
    t.step("spawner pose: spawn mob proche", len(spawns) >= 1, f"{len(spawns)}")

    # Beacon: pyramide fer 3x3 + balise, survie, effet vitesse 0x1D
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            a.send_chat(f"/setblock {bx+dx} {by} {bz-4+dz} 42")
    a.send_chat(f"/setblock {bx} {by+1} {bz-4} 138")
    time.sleep(0.5)
    mark = a.snapshot(); a.place_block((bx, by + 1, bz - 4), 1, -1); time.sleep(0.6)
    wins = [p for pid, p in a.events_since(mark) if pid == 0x2D]
    t.step("beacon fenetre minecraft:beacon",
           any(b"beacon" in p for p in wins), f"{wins}")
    # 1.8.9 : aucun effet sans paiement (lingot) ni effet choisi (MC|Beacon).
    t.creative_set(a, 36, 265, 1); time.sleep(0.2)
    t.click(a, 9, 28); time.sleep(0.2)
    t.click(a, 9, 0); time.sleep(0.2)
    a.conn.send_packet(0x17, t.encode_varint(9) + b"MC|Beacon" + struct.pack(">ii", 1, 0)); time.sleep(0.4)
    a.close_window(9)
    a.send_chat("/gamemode 0")
    a.send_position(bx + 0.5, by + 2.0, bz - 3.5)
    mark = a.snapshot(); time.sleep(5.0)
    effs = [p for pid, p in a.events_since(mark) if pid == 0x1D]
    t.step("beacon effet de zone 0x1D", len(effs) >= 1, f"{len(effs)}")
    a.send_chat("/gamemode 1"); time.sleep(0.3)

    # Banniere: item 425 pose bloc 176
    t.creative_set(a, 36, 425, 1, 14)
    a.conn.send_packet(0x09, struct.pack(">h", 0)); time.sleep(0.2)
    mark = a.snapshot(); a.place_block((bx, by, bz), 1, 425); time.sleep(0.6)
    changes = [p for pid, p in a.events_since(mark) if pid == 0x23]
    t.step("banniere posee (block change)", len(changes) >= 1, f"{len(changes)}")

    # Wagonnet coffre: item 342 sur rail
    a.send_chat(f"/setblock {bx+2} {by} {bz+2} 1"); a.send_chat(f"/setblock {bx+2} {by+1} {bz+2} 66"); time.sleep(0.3)
    a.send_position(bx + 2.5, by + 2.0, bz + 0.5); t.creative_set(a, 36, 342, 1); a.conn.send_packet(0x09, struct.pack(">h", 0)); time.sleep(0.3)
    mark = a.snapshot(); a.place_block((bx + 2, by + 1, bz + 2), 1, 342); time.sleep(0.6)
    objs = [p for pid, p in a.events_since(mark) if pid == 0x0E]
    t.step("wagonnet coffre spawn objet", len(objs) >= 1, f"{len(objs)}")

    # Tripwire: fil 132, marcher dessus -> click son
    # En vanilla le clic vient des crochets : un fil seul reste muet.
    a.send_chat(f"/setblock {bx-1} {by+1} {bz+6} 131 3")
    a.send_chat(f"/setblock {bx+1} {by+1} {bz+6} 131 1")
    a.send_chat(f"/setblock {bx} {by+1} {bz+6} 132"); time.sleep(0.3)
    a.send_position(bx + 0.5, by + 1.0, bz + 6.5)
    mark = a.snapshot(); time.sleep(1.2)
    sounds = [p for pid, p in a.events_since(mark) if pid == 0x29]
    t.step("tripwire declenche (son click)",
           any(b"random.click" in p for p in sounds), f"{len(sounds)}")

    # Meteo neige: /weather rain accepte + paquets game state
    mark = a.snapshot(); a.send_chat("/weather rain"); time.sleep(0.6)
    states = [p for pid, p in a.events_since(mark) if pid == 0x2B]
    t.step("meteo pluie paquets 0x2B", len(states) >= 1, f"{len(states)}")
    a.send_chat("/weather clear"); time.sleep(0.3)

    # Lune: /time set + commande stats repond
    mark = a.snapshot(); a.send_chat("/time set 18000"); time.sleep(0.5)
    times = [p for pid, p in a.events_since(mark) if pid == 0x03]
    t.step("cycle temps paquet 0x03", len(times) >= 1, f"{len(times)}")

    # Houe: labourer herbe/terre
    a.send_chat(f"/setblock {bx} {by} {bz+8} 2"); time.sleep(0.3)
    a.send_position(bx + 0.5, by + 1.0, bz + 6.5)
    t.creative_set(a, 36, 292, 1); a.conn.send_packet(0x09, struct.pack(">h", 0)); time.sleep(0.2)
    mark = a.snapshot(); a.place_block((bx, by, bz + 8), 1, 292); time.sleep(0.6)
    changes = [p for pid, p in a.events_since(mark) if pid == 0x23]
    t.step("houe labourage block change", len(changes) >= 1, f"{len(changes)}")
    # Horloge + lune
    t.creative_set(a, 36, 347, 1); time.sleep(0.2)
    mark = a.snapshot(); a.place_block((0, 0, 0), 255, 347); time.sleep(0.5)
    chats = [p.decode("utf-8", "replace") for pid, p in a.events_since(mark) if pid == 2]
    t.step("horloge lecture heure", any("Time:" in c for c in chats), f"{chats}")
    mark = a.snapshot(); a.send_chat("/moon"); time.sleep(0.5)
    chats = [p.decode("utf-8", "replace") for pid, p in a.events_since(mark) if pid == 2]
    t.step("phase de lune /moon", any("Moon phase:" in c for c in chats), f"{chats}")

    a.close()
    passed = sum(1 for _, ok, _ in t.RESULTS if ok)
    print(f"\n{passed}/{len(t.RESULTS)} PASS")
    return 0 if passed == len(t.RESULTS) else 1

if __name__ == "__main__":
    sys.exit(main())
