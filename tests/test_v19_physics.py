#!/usr/bin/env python3
"""RattleCraft v19-C: falling-block entities + physique items/drops.

Pre-requis : serveur v19 avec v19-parts/falling-items.txt integre
(§2.1-2.9 minimum), etat frais recommande.
Usage: python3 test_v19_physics.py <port>

Couvre : spawn objet type 70 (sable), acceleration (teleports 0x18
descendants), atterrissage (Block Change + Destroy), colonne de
gravier en cascade, enclume cassee sur torche -> item, degats
d'enclume, item jete Q (velocite, chute, pickup-delay 40t, Collect
0x0D), pile Ctrl+Q / fusion count=4, inventaire plein (item non
detruit puis ramasse apres liberation d'un slot), aspiration hopper,
item brule dans la lave.
Non couvert (trop long) : despawn 6000t, timeout falling 600t
(verifier via state ITEM age=5990 + redemarrage, cf. falling-items.txt §4).
"""
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t


# ---------- parseurs paquets ----------
def parse_spawn_object(payload):
    eid, pos = t.decode_varint(payload, 0)
    kind = payload[pos]; pos += 1
    x, y, z = struct.unpack(">iii", payload[pos:pos + 12]); pos += 12
    pos += 2  # pitch, yaw
    data = struct.unpack(">i", payload[pos:pos + 4])[0]; pos += 4
    vel = None
    if data != 0 and pos + 6 <= len(payload):
        vel = struct.unpack(">hhh", payload[pos:pos + 6])
    return {"eid": t.to_signed32(eid), "kind": kind,
            "x": x / 32.0, "y": y / 32.0, "z": z / 32.0,
            "data": data, "vel": vel}


def parse_teleport(payload):
    eid, pos = t.decode_varint(payload, 0)
    x, y, z = struct.unpack(">iii", payload[pos:pos + 12])
    return t.to_signed32(eid), x / 32.0, y / 32.0, z / 32.0


def parse_block_change(payload):
    x, y, z = t.decode_position(struct.unpack(">q", payload[:8])[0])
    state, _ = t.decode_varint(payload, 8)
    return x, y, z, state


def parse_destroy(payload):
    count, pos = t.decode_varint(payload, 0)
    eids = []
    for _ in range(count):
        eid, pos = t.decode_varint(payload, pos)
        eids.append(t.to_signed32(eid))
    return eids


def parse_item_metadata(payload):
    """Entity Metadata item : eid, index 10 type5, slot, 127."""
    eid, pos = t.decode_varint(payload, 0)
    if pos >= len(payload) or payload[pos] != ((5 << 5) | 10):
        return None
    slot, _ = t.parse_slot(payload, pos + 1)
    if slot is None:
        return None
    return t.to_signed32(eid), slot  # (eid, (item, count, meta))


def parse_collect(payload):
    collected, pos = t.decode_varint(payload, 0)
    collector, _ = t.decode_varint(payload, pos)
    return t.to_signed32(collected), t.to_signed32(collector)


def spawns(client, mark, kind=None, data=None):
    out = []
    for pid, pl in client.events_since(mark):
        if pid == 0x0E:
            try:
                s = parse_spawn_object(pl)
            except Exception:
                continue
            if kind is not None and s["kind"] != kind:
                continue
            if data is not None and s["data"] != data:
                continue
            out.append(s)
    return out


def teleports_of(client, mark, eid):
    out = []
    for pid, pl in client.events_since(mark):
        if pid == 0x18:
            try:
                e, x, y, z = parse_teleport(pl)
            except Exception:
                continue
            if e == eid:
                out.append((x, y, z))
    return out


def block_changes(client, mark, pos=None, state=None):
    out = []
    for pid, pl in client.events_since(mark):
        if pid == 0x23:
            try:
                bc = parse_block_change(pl)
            except Exception:
                continue
            if pos is not None and bc[:3] != pos:
                continue
            if state is not None and bc[3] != state:
                continue
            out.append(bc)
    return out


def destroyed(client, mark, eid):
    for pid, pl in client.events_since(mark):
        if pid == 0x13:
            try:
                if eid in parse_destroy(pl):
                    return True
            except Exception:
                pass
    return False


def item_metas(client, mark, item=None):
    out = []
    for pid, pl in client.events_since(mark):
        if pid == 0x1C:
            try:
                m = parse_item_metadata(pl)
            except Exception:
                m = None
            if m and (item is None or m[1][0] == item):
                out.append(m)
    return out


def collects(client, mark):
    out = []
    for pid, pl in client.events_since(mark):
        if pid == 0x0D:
            try:
                out.append(parse_collect(pl))
            except Exception:
                pass
    return out


def dig(c, status):
    c.conn.send_packet(0x07, bytes([status]) + t.encode_position(0, 64, 0) + b"\x00")


def setblock(c, x, y, z, bid, meta=0):
    c.send_chat(f"/setblock {x} {y} {z} {bid} {meta}")


def clear_column(c, x, y0, y1, z):
    for y in range(y0, y1 + 1):
        setblock(c, x, y, z, 0)


def items_at(client, mark, x, z):
    """Les items apparus au-dessus de ce bloc : d'autres tombent ailleurs."""
    return [i for i in spawns(client, mark, kind=2)
            if abs(i["x"] - x - 0.5) < 1 and abs(i["z"] - z - 0.5) < 1]


def thrown(client, mark, x, y, z):
    """Les items partis du joueur, au-dessus de ce bloc (a un bloc pres)."""
    return [i for i in spawns(client, mark, kind=2)
            if abs(i["x"] - x - 0.5) < 2 and abs(i["z"] - z - 0.5) < 2 and i["y"] > y]


def main():
    a = t.Client("AliceV19").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look and c.eid, 12.0)
    t.step("login v19", ok, f"{a.position_look} eid={a.eid}")
    px, py, pz = a.position_look or (8.5, 64.0, 8.5)
    # Zone de test en l'air (y=100), decalee a chaque run (etat persiste).
    bx = int(px) + 6 + (int(time.time()) % 300)
    bz = int(pz) + 6 + (int(time.time()) % 61)
    by = 100
    a.send_chat("/op AliceV19"); a.send_chat("/gamemode 1"); time.sleep(0.4)
    a.send_position(bx + 0.5, by + 1.0, bz + 4.5); time.sleep(0.3)
    # Un sol sous le joueur : un item jete reste a portee au lieu de tomber
    # 35 blocs plus bas, parfois dans l'eau.
    a.send_chat(f"/fill {bx - 3} {by - 1} {bz + 2} {bx + 12} {by - 1} {bz + 16} 1"); time.sleep(0.3)

    # --- 1. Sable : entite type 70, chute acceleree, atterrissage ---
    setblock(a, bx, by - 1, bz, 1)            # sol pierre y=99
    clear_column(a, bx, by, by + 6, bz)
    time.sleep(0.3)
    mark = a.snapshot()
    setblock(a, bx, by + 5, bz, 12)           # sable a y=105, vide dessous
    time.sleep(3.0)
    falls = spawns(a, mark, kind=70, data=12)
    t.step("sable: spawn falling type70 data=12", len(falls) >= 1, f"{falls}")
    if falls:
        ys = [p[1] for p in teleports_of(a, mark, falls[0]["eid"])]
        t.step("sable: teleports descendants (physique, pas teleport-bloc)",
               len(ys) >= 3 and ys[-1] < ys[0], f"ys={ys[:3]}..{ys[-3:] if ys else []}")
        t.step("sable: entite detruite a l'atterrissage",
               destroyed(a, mark, falls[0]["eid"]))
    t.step("sable: bloc pose au sol y=100",
           len(block_changes(a, mark, (bx, by, bz), 12 << 4)) >= 1)

    # --- 2. Colonne de gravier : cascade + empilement ---
    gx = bx + 2
    setblock(a, gx, by - 1, bz, 1)
    clear_column(a, gx, by, by + 6, bz)
    time.sleep(0.3)
    mark = a.snapshot()
    for dy in (3, 4, 5):
        setblock(a, gx, by + dy, bz, 13)
    time.sleep(4.0)
    falls = spawns(a, mark, kind=70, data=13)
    t.step("gravier x3: 3 entites falling", len(falls) >= 3, f"{len(falls)}")
    landed = [dy for dy in (0, 1, 2)
              if block_changes(a, mark, (gx, by + dy, bz), 13 << 4)]
    t.step("gravier x3: empiles y=100..102", landed == [0, 1, 2], f"{landed}")

    # --- 3. Enclume sur torche : se casse en item ---
    ax = bx + 4
    setblock(a, ax, by - 1, bz, 1)
    clear_column(a, ax, by, by + 6, bz)
    setblock(a, ax, by, bz, 50)               # torche au sol
    time.sleep(0.3)
    mark = a.snapshot()
    setblock(a, ax, by + 4, bz, 145)
    time.sleep(3.0)
    falls = spawns(a, mark, kind=70, data=145)
    t.step("enclume: spawn falling type70 data=145", len(falls) >= 1, f"{falls}")
    t.step("enclume sur torche: drop item 145",
           len(item_metas(a, mark, item=145)) >= 1,
           f"{item_metas(a, mark, item=145)}")
    t.step("enclume sur torche: pas de bloc enclume pose",
           not block_changes(a, mark, (ax, by + 1, bz), 145 << 4))

    # --- 4. Enclume : degats sur joueur survie dessous ---
    hx = bx + 6
    setblock(a, hx, by - 1, bz, 1)
    clear_column(a, hx, by, by + 8, bz)
    time.sleep(0.3)
    a.send_chat("/gamemode 0"); time.sleep(0.3)
    a.send_position(hx + 0.5, by + 0.0, bz + 0.5); time.sleep(0.3)
    mark = a.snapshot()
    setblock(a, hx, by + 6, bz, 145)
    time.sleep(3.0)
    healths = [struct.unpack(">f", pl[:4])[0]
               for pid, pl in a.events_since(mark) if pid == 0x06 and len(pl) >= 4]
    t.step("enclume: degats de chute (sante < 20)",
           any(h < 20.0 for h in healths), f"healths={healths}")
    a.send_chat("/gamemode 1"); a.send_chat("/heal AliceV19"); time.sleep(0.3)
    a.send_position(bx + 0.5, by + 1.0, bz + 4.5); time.sleep(0.3)

    # --- 5. Q : velocite, chute item, delay 40t, Collect 0x0D ---
    setblock(a, bx, by - 1, bz + 4, 1)
    t.creative_set(a, 36, 264, 5)
    a.conn.send_packet(0x09, struct.pack(">h", 0)); time.sleep(0.2)
    mark = a.snapshot()
    dig(a, 4)                                  # Q : 1 diamant
    time.sleep(0.4)
    items = thrown(a, mark, bx, by, bz + 4)
    t.step("Q: spawn item type2 avec velocite non nulle",
           len(items) >= 1 and items[0]["vel"] not in (None, (0, 0, 0)),
           f"{items}")
    if items:
        ieid = items[0]["eid"]
        # Ramassage immediat refuse (delay 40t = 2 s)
        for _ in range(4):
            a.send_position(bx + 0.5, by + 1.0, bz + 4.5); time.sleep(0.15)
        t.step("Q: pas de collect pendant le pickup-delay",
               not any(c[0] == ieid for c in collects(a, mark)),
               f"{collects(a, mark)}")
        time.sleep(2.2)
        # Aller sur l'item (derniere position connue) et ramasser
        pts = teleports_of(a, mark, ieid)
        ix, iy, iz = pts[-1] if pts else (bx + 0.5, by + 1.0, bz + 4.5)
        mark2 = a.snapshot()
        for _ in range(32):    # a loaded machine ticks slowly
            a.send_position(ix, iy, iz); time.sleep(0.25)
            if collects(a, mark2):
                break
        got = [c for c in collects(a, mark2) if c[0] == ieid]
        t.step("item: Collect 0x0D apres delay", len(got) >= 1, f"{got}")
        t.step("item: Destroy apres ramassage complet",
               destroyed(a, mark2, ieid))
    a.send_position(bx + 0.5, by + 1.0, bz + 4.5); time.sleep(0.3)

    # --- 6. Ctrl+Q pile de 4 / fusion : metadata count=4 ---
    t.creative_set(a, 36, 388, 4)              # emeraudes
    a.conn.send_packet(0x09, struct.pack(">h", 0)); time.sleep(0.2)
    mark = a.snapshot()
    dig(a, 3)                                  # Ctrl+Q : la pile
    time.sleep(2.0)
    counts = [slot[1] for _, slot in item_metas(a, mark, item=388)]
    t.step("pile/fusion: une entite count=4 (metadata)",
           4 in counts, f"counts={counts}")

    # --- 7. Inventaire plein : item conserve, puis ramasse ---
    for slot in range(45):
        t.creative_set(a, slot, 1, 64)
    time.sleep(0.4)
    a.send_position(bx + 0.5, by + 1.0, bz + 4.5); time.sleep(0.2)
    mark = a.snapshot()
    a.send_chat("/give AliceV19 264 1")
    time.sleep(1.2)                            # delay naturel 10t ecoule
    items = thrown(a, mark, bx, by, bz + 4)
    for _ in range(4):
        a.send_position(bx + 0.5, by + 1.0, bz + 4.5); time.sleep(0.2)
    t.step("inventaire plein: pas de collect (item non detruit)",
           len(items) >= 1 and not collects(a, mark),
           f"items={len(items)} collects={collects(a, mark)}")
    if items:
        ieid = items[-1]["eid"]
        t.creative_set(a, 20, -1)              # liberer un slot
        time.sleep(0.2)
        mark2 = a.snapshot()
        pts = teleports_of(a, mark, ieid)
        ix, iy, iz = pts[-1] if pts else (bx + 0.5, by + 1.0, bz + 4.5)
        for _ in range(32):    # a loaded machine ticks slowly
            a.send_position(ix, iy, iz); time.sleep(0.25)
            if collects(a, mark2):
                break
        t.step("inventaire plein: ramasse apres liberation",
               any(c[0] == ieid for c in collects(a, mark2)),
               f"{collects(a, mark2)}")

    # --- 8. Hopper : aspiration de l'item au-dessus ---
    ox = bx + 8
    setblock(a, ox, by - 1, bz, 1)
    clear_column(a, ox, by, by + 4, bz)
    setblock(a, ox, by, bz, 154)               # hopper, meta 0 = bas
    time.sleep(0.3)
    a.send_position(ox + 0.5, by + 2.0, bz + 0.5); time.sleep(0.2)
    mark = a.snapshot()
    a.send_chat("/give AliceV19 266 1")        # lingot d'or au-dessus
    deadline = time.time() + 10
    time.sleep(2.5)
    items = items_at(a, mark, ox, bz)
    while time.time() < deadline and not (items and destroyed(a, mark, items[-1]["eid"])):
        time.sleep(0.25)
        items = items_at(a, mark, ox, bz)
    sucked = bool(items) and destroyed(a, mark, items[-1]["eid"])
    t.step("hopper: item aspire (Destroy)", sucked, f"items={items}")
    a.send_position(ox + 0.5, by + 1.0, bz + 2.5); time.sleep(0.2)
    mark = a.snapshot()
    a.place_block((ox, by, bz), 1, -1)         # ouvrir le hopper
    time.sleep(0.8)
    in_hopper = False
    for pid, pl in a.events_since(mark):
        if pid == 0x30:
            try:
                in_hopper = any(s and s[0] == 266 for s in t.slot_items(pl))
            except Exception:
                pass
    t.step("hopper: lingot present dans l'inventaire hopper", in_hopper)
    a.close_window(0); time.sleep(0.2)

    # --- 9. Item dans la lave : brule et disparait ---
    lx = bx + 10
    setblock(a, lx, by - 1, bz, 1)
    setblock(a, lx, by, bz, 11)                # lave statique
    clear_column(a, lx, by + 1, by + 4, bz)
    time.sleep(0.3)
    a.send_position(lx + 0.5, by + 2.0, bz + 0.5); time.sleep(0.2)
    mark = a.snapshot()
    a.send_chat("/give AliceV19 263 1")        # charbon lache dans la lave
    deadline = time.time() + 10
    time.sleep(2.5)
    items = items_at(a, mark, lx, bz)
    while time.time() < deadline and not (items and destroyed(a, mark, items[-1]["eid"])):
        time.sleep(0.25)
        items = items_at(a, mark, lx, bz)
    t.step("lave: item brule (Destroy)",
           bool(items) and destroyed(a, mark, items[-1]["eid"]),
           f"items={items}")

    a.close()
    passed = sum(1 for _, ok, _ in t.RESULTS if ok)
    print(f"\n{passed}/{len(t.RESULTS)} PASS")
    return 0 if passed == len(t.RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
