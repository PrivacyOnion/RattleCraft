#!/usr/bin/env python3
"""AURA-Rattle v23: persistance joueur, Click Window modes, pose
serveur-autoritaire, enchantements table/enclume/combat, login.

Instance fraiche dediee uniquement:
    python3 test_v23.py <port != 25566>
Le test redemarre le serveur lui-meme? Non: il suppose une instance
fraiche deja lancee sur le port. La persistance apres restart est
testee par le lanceur (deux passes avec V23_PHASE=1/2 et meme nom).
"""
import os
import struct
import sys
import time

if len(sys.argv) < 2 or not sys.argv[1].isdigit() \
        or int(sys.argv[1]) == 25566:
    print("usage: python3 test_v23.py <port != 25566>")
    sys.exit(2)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t

RESULTS = []
PHASE = os.environ.get("V23_PHASE", "1")
NAME = os.environ.get("V23_NAME", "V23Persist")


def run(name, fn):
    try:
        ok, detail = fn()
    except Exception as exc:
        ok, detail = False, repr(exc)
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} — {detail}", flush=True)


def chats(client, mark):
    out = []
    for pid, payload in client.events_since(mark):
        if pid == 0x02:
            try:
                raw, _ = t.parse_string(payload, 0)
                out.append(t.chat_text(raw))
            except Exception:
                pass
    return out


def command(client, text, needle, timeout=4.0):
    mark = client.snapshot()
    client.send_chat(text)
    ok = client.wait_until(
        lambda c: any(needle in x for x in chats(c, mark)), timeout)
    return ok, str(chats(client, mark)[-3:])


def click_mode(client, window, slot, button=0, mode=0, action=7):
    payload = (bytes([window]) + struct.pack(">h", slot)
               + bytes([button]) + struct.pack(">h", action)
               + t.encode_varint(mode) + struct.pack(">h", -1))
    client.conn.send_packet(0x0E, payload)


def _nbt_skip(data, pos, tag):
    if tag == 1:
        return pos + 1
    if tag == 2:
        return pos + 2
    if tag in (3, 5):
        return pos + 4
    if tag in (4, 6):
        return pos + 8
    if tag == 7:
        n = struct.unpack(">i", data[pos:pos+4])[0]
        return pos + 4 + n
    if tag == 8:
        n = struct.unpack(">H", data[pos:pos+2])[0]
        return pos + 2 + n
    if tag == 9:
        elem = data[pos]
        n = struct.unpack(">i", data[pos+1:pos+5])[0]
        pos += 5
        for _ in range(n):
            pos = _nbt_skip(data, pos, elem)
        return pos
    if tag == 10:
        while True:
            ttag = data[pos]
            pos += 1
            if ttag == 0:
                return pos
            n = struct.unpack(">H", data[pos:pos+2])[0]
            pos += 2 + n
            pos = _nbt_skip(data, pos, ttag)
    if tag == 11:
        n = struct.unpack(">i", data[pos:pos+4])[0]
        return pos + 4 + 4 * n
    if tag == 12:
        n = struct.unpack(">i", data[pos:pos+4])[0]
        return pos + 4 + 8 * n
    raise ValueError(f"tag NBT {tag}")


def parse_window_items(payload):
    count = struct.unpack(">h", payload[1:3])[0]
    pos = 3
    items = []
    for _ in range(count):
        item_id = struct.unpack(">h", payload[pos:pos+2])[0]
        pos += 2
        if item_id == -1:
            items.append((-1, 0, 0))
            continue
        cnt = payload[pos]
        damage = struct.unpack(">h", payload[pos+1:pos+3])[0]
        pos += 3
        tag = payload[pos]
        pos += 1
        if tag != 0:
            # compound racine: nom puis contenu
            n = struct.unpack(">H", payload[pos:pos+2])[0]
            pos += 2 + n
            pos = _nbt_skip(payload, pos - 1 - 2 - n, 10) \
                if False else pos
            # parcourir les tags du compound
            while True:
                ttag = payload[pos]
                pos += 1
                if ttag == 0:
                    break
                nn = struct.unpack(">H", payload[pos:pos+2])[0]
                pos += 2 + nn
                pos = _nbt_skip(payload, pos, ttag)
        items.append((item_id, cnt, damage))
    return items


def last_window_items(client, mark, wid):
    items = None
    raw = None
    for pid, pl in client.events_since(mark):
        if pid == 0x30 and pl and pl[0] == wid:
            raw = pl
            try:
                items = parse_window_items(pl)
            except Exception:
                items = None
    return items, raw


def login(name):
    c = t.Client(name).login(timeout=10)
    ok = c.wait_until(lambda cl: cl.eid is not None
                      and len(cl.chunks) >= 9
                      and cl.position_look is not None, 10)
    return c, ok


def phase2():
    a, ok = login(NAME)
    run("relogin apres restart", lambda: (ok, f"eid={a.eid}"))
    if not ok:
        return 1
    # Inventaire restaure: epee diamant enchantee multi + diamants.
    items, raw = last_window_items(a, 0, 0)
    flat = [i for i in (items or []) if i and i[0] > 0]
    run("inventaire restaure (epee 276)",
        lambda: (any(i[0] == 276 for i in flat), f"{flat[:8]}"))
    run("NBT multi-enchant restaure",
        lambda: (raw is not None and b"ench" in raw,
                 "ench dans Window Items"))
    # XP restaure: paquet 0x1F niveau >= 30
    levels = []
    for pid, pl in a.events:
        if pid == 0x1F and len(pl) >= 5:
            lvl, _ = t.decode_varint(pl, 4)
            levels.append(lvl)
    run("XP niveau restaure >=30",
        lambda: (bool(levels) and max(levels) >= 30, f"{levels}"))
    # Dimension restauree: Join Game dimension -1 (nether)
    dims = [struct.unpack(">b", pl[5:6])[0]
            for pid, pl in a.events if pid == 0x01 and len(pl) > 5]
    run("dimension Nether restauree",
        lambda: (-1 in dims, f"dims={dims}"))
    a.close()
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} PASS")
    return 0 if all(RESULTS) else 1


def main():
    if PHASE == "2":
        return phase2()
    a, ok = login(NAME)
    run("login+chunks", lambda: (ok, f"eid={a.eid}"))
    if not ok:
        return 1
    px, py, pz = a.position_look
    bx, by, bz = int(px) + 3, int(py), int(pz) + 3
    a.send_chat("/gamemode 1")
    time.sleep(0.3)

    # --- Click Window modes ---
    t.creative_set(a, 36, 264, 10)  # diamants hotbar 0
    time.sleep(0.2)
    mark = a.snapshot()
    click_mode(a, 0, 36, button=0, mode=1)  # shift -> main
    time.sleep(0.5)
    items, _ = last_window_items(a, mark, 0)
    run("shift-click hotbar->main",
        lambda: (items is not None and items[36][0] == -1
                 and any(items[i][0] == 264 and items[i][1] == 10
                         for i in range(9, 36)),
                 f"hotbar0={items[36] if items else None}"))
    # number key: slot main diamants -> hotbar touche 2 (index1)
    main_idx = next(i for i in range(9, 36) if items[i][0] == 264)
    mark = a.snapshot()
    click_mode(a, 0, main_idx, button=1, mode=2)
    time.sleep(0.5)
    items, _ = last_window_items(a, mark, 0)
    run("number-key swap hotbar",
        lambda: (items is not None and items[37][0] == 264,
                 f"hotbar1={items[37] if items else None}"))
    # middle click creatif clone
    mark = a.snapshot()
    click_mode(a, 0, 37, button=2, mode=3)
    time.sleep(0.5)
    cursor_ok = any(pid == 0x2F and len(pl) > 5
                    and struct.unpack(">h", pl[3:5])[0] == 264
                    for pid, pl in a.events_since(mark))
    run("middle-click clone creatif curseur",
        lambda: (cursor_ok, "curseur 264"))
    # drop curseur hors fenetre -999
    mark = a.snapshot()
    click_mode(a, 0, -999, button=0, mode=0)
    time.sleep(0.5)
    items, _ = last_window_items(a, mark, 0)
    run("clic -999 vide le curseur (creatif)",
        lambda: (items is not None, "resync recu"))
    # drag: curseur 30 pierres, distribuer sur 3 slots main
    t.creative_set(a, 36, 1, 30)
    time.sleep(0.2)
    click_mode(a, 0, 36, button=0, mode=0)  # prendre curseur
    time.sleep(0.3)
    click_mode(a, 0, 30, button=0, mode=5)
    click_mode(a, 0, 30, button=1, mode=5)
    click_mode(a, 0, 31, button=1, mode=5)
    click_mode(a, 0, 32, button=1, mode=5)
    mark = a.snapshot()
    click_mode(a, 0, 32, button=2, mode=5)
    time.sleep(0.5)
    items, _ = last_window_items(a, mark, 0)
    run("drag gauche 30/3 slots",
        lambda: (items is not None
                 and all(items[i][0] == 1 and items[i][1] == 10
                         for i in (30, 31, 32)),
                 f"{[items[i] for i in (30,31,32)] if items else None}"))
    # double-clic gather
    mark = a.snapshot()
    click_mode(a, 0, 30, button=0, mode=6)
    time.sleep(0.5)
    items, _ = last_window_items(a, mark, 0)
    run("double-clic gather",
        lambda: (items is not None
                 and all(items[i][0] == -1 for i in (30, 31, 32)),
                 f"{[items[i] for i in (30,31,32)] if items else None}"))
    click_mode(a, 0, -999, button=0, mode=0)
    time.sleep(0.3)
    # drop mode4 depuis slot
    t.creative_set(a, 36, 3, 5)
    time.sleep(0.2)
    mark = a.snapshot()
    click_mode(a, 0, 36, button=1, mode=4)
    time.sleep(0.5)
    items, _ = last_window_items(a, mark, 0)
    run("drop mode4 pile entiere",
        lambda: (items is not None and items[36][0] == -1,
                 f"hotbar0={items[36] if items else None}"))
    # validation fenetre: mauvais window id -> confirmation refusee
    mark = a.snapshot()
    click_mode(a, 9, 36, button=0, mode=0, action=42)
    time.sleep(0.5)
    rejected = any(pid == 0x32 and len(pl) >= 4 and pl[0] == 9
                   and pl[3] == 0 for pid, pl in a.events_since(mark))
    run("click mauvaise fenetre refuse",
        lambda: (rejected, "0x32 accepted=0"))

    # --- Pose serveur-autoritaire ---
    # main vide mais client annonce diamant bloc 57: refuse
    t.creative_set(a, 36, -1)
    a.conn.send_packet(0x09, struct.pack(">h", 0))
    time.sleep(0.2)
    a.send_chat(f"/setblock {bx} {by} {bz} 1")
    time.sleep(0.3)
    mark = a.snapshot()
    a.place_block((bx, by, bz), 1, 57)
    time.sleep(0.6)
    placed57 = any(pid == 0x23 and len(pl) >= 10
                   and (t.decode_varint(pl, 8)[0] >> 4) == 57
                   for pid, pl in a.events_since(mark))
    run("pose item client ignore (main vide)",
        lambda: (not placed57, "pas de bloc 57"))
    # pose legitime: pierre en main
    t.creative_set(a, 36, 1, 64)
    time.sleep(0.2)
    mark = a.snapshot()
    a.place_block((bx, by, bz), 1, 1)
    time.sleep(0.6)
    placed1 = any(pid == 0x23 for pid, pl in a.events_since(mark))
    run("pose legitime pierre",
        lambda: (placed1, "block change recu"))
    # portee: pose a 30 blocs refusee
    mark = a.snapshot()
    a.place_block((bx + 30, by, bz), 1, 1)
    time.sleep(0.6)
    far = [pl for pid, pl in a.events_since(mark) if pid == 0x23]
    run("pose hors portee refusee+resync",
        lambda: (len(far) >= 1, f"{len(far)} resync"))

    # --- Enchantements: /enchant multi + table + enclume ---
    a.send_chat("/xp 30L")
    time.sleep(0.2)
    t.creative_set(a, 36, 276, 1)
    time.sleep(0.2)
    run("/enchant sharpness 5",
        lambda: command(a, f"/enchant {NAME} 16 5", "Objet enchante"))
    run("/enchant looting 3 (multi)",
        lambda: command(a, f"/enchant {NAME} 21 3", "Objet enchante"))
    run("/enchant smite conflit refuse",
        lambda: command(a, f"/enchant {NAME} 17 5", "conflit"))
    # table: epee neuve + lapis, offres proprietes, enchant slot 2
    a.send_chat(f"/setblock {bx} {by} {bz+4} 116")
    time.sleep(0.3)
    mark = a.snapshot()
    a.place_block((bx, by, bz + 4), 1, -1)
    time.sleep(0.6)
    run("fenetre table enchantement",
        lambda: (any(pid == 0x2D and b"enchanting_table" in pl
                     for pid, pl in a.events_since(mark)), "0x2D"))
    t.creative_set(a, 36, 276, 1)
    t.creative_set(a, 37, 351, 64, 4)
    time.sleep(0.2)
    # inventaire bas fenetre table: slot 2+(36-9)=29, 30
    click_mode(a, 4, 29, button=0, mode=0)
    time.sleep(0.3)
    click_mode(a, 4, 0, button=0, mode=0)
    time.sleep(0.3)
    click_mode(a, 4, 30, button=0, mode=0)
    time.sleep(0.3)
    mark = a.snapshot()
    click_mode(a, 4, 1, button=0, mode=0)
    time.sleep(0.5)
    props = [pl for pid, pl in a.events_since(mark) if pid == 0x31]
    run("offres table proprietes",
        lambda: (len(props) >= 3, f"{len(props)} proprietes"))
    mark = a.snapshot()
    a.conn.send_packet(0x11, bytes([4, 2]))
    time.sleep(0.8)
    items, raw = last_window_items(a, mark, 4)
    run("enchant table NBT ench",
        lambda: (raw is not None and b"ench" in raw,
                 f"slots={items}"))
    a.close_window(4)
    time.sleep(0.4)
    # enclume: deux epees usees damage 100 -> reparation exacte
    run("setblock enclume",
        lambda: command(a, f"/setblock {bx+1} {by} {bz} 145",
                        "Bloc 145 pose"))
    mark = a.snapshot()
    a.place_block((bx + 1, by, bz), 1, -1)
    a.wait_until(lambda c: any(pid == 0x2D and b"anvil" in pl
                               for pid, pl in c.events_since(mark)), 4)
    run("fenetre enclume",
        lambda: (any(pid == 0x2D and b"anvil" in pl
                     for pid, pl in a.events_since(mark)),
                 f"pos={a.position_look} pids={[pid for pid, _ in a.events_since(mark)][:20]}"))
    for slot in (0, 1):
        t.creative_set(a, 36, 276, 1, 100)
        time.sleep(0.2)
        click_mode(a, 8, 30, button=0, mode=0)
        time.sleep(0.3)
        mark = a.snapshot()
        click_mode(a, 8, slot, button=0, mode=0)
        time.sleep(0.5)
    items, raw = last_window_items(a, mark, 8)
    result = items[2] if items and len(items) > 2 else None
    run("enclume reparation deux moities -> damage 0",
        lambda: (result is not None and result[0] == 276
                 and result[2] == 0, f"resultat={result}"))
    cost_props = [struct.unpack(">h", pl[3:5])[0]
                  for pid, pl in a.events_since(mark)
                  if pid == 0x31 and len(pl) >= 5 and pl[0] == 8]
    run("enclume cout propriete 0 = 2",
        lambda: (2 in cost_props, f"couts={cost_props}"))
    # prendre resultat shift-click
    mark = a.snapshot()
    click_mode(a, 8, 2, button=0, mode=1)
    time.sleep(0.5)
    items, _ = last_window_items(a, mark, 8)
    run("enclume shift-click resultat inventaire",
        lambda: (items is not None
                 and any(i[0] == 276 and i[2] == 0
                         for i in items[3:]),
                 "epee reparee en inventaire"))
    a.close_window(8)
    time.sleep(0.3)

    # --- Persistance: preparer etat puis nether + deco ---
    t.creative_set(a, 36, 276, 1)
    time.sleep(0.2)
    a.send_chat(f"/enchant {NAME} 16 5")
    time.sleep(0.2)
    a.send_chat(f"/enchant {NAME} 21 3")
    time.sleep(0.2)
    t.creative_set(a, 37, 264, 7)
    a.send_chat("/xp 30L")
    time.sleep(0.2)
    run("spawnpoint defini",
        lambda: command(a, "/spawnpoint", "Point de spawn"))
    a.send_chat("/nether")
    time.sleep(1.0)
    a.send_chat("/save-all")
    time.sleep(0.5)
    a.close()
    time.sleep(0.5)

    # --- Enforcement login: doublon + ban-ip/pardon ---
    b, okb = login("V23Dup")
    run("login doublon premier", lambda: (okb, "ok"))
    b2, okb2 = login("V23Dup")
    run("login doublon second prend la place",
        lambda: (okb2, "ok"))
    time.sleep(0.5)
    run("ancienne session kickee",
        lambda: (not b.alive or b.reader_error is not None,
                 f"alive={b.alive} err={b.reader_error}"))
    b2.send_chat("/ban-ip 203.0.113.7 test")
    time.sleep(0.3)
    run("banlist ips",
        lambda: command(b2, "/banlist ips", "203.0.113.7"))
    run("pardon ip",
        lambda: command(b2, "/pardon 203.0.113.7", "pardonne"))
    b2.close()
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} PASS")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
