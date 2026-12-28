#!/usr/bin/env python3
"""Rattlestone v15: interactions entites, commerce par entite,
cache chunks (relogin), persistance M2/VILL apres restart.

Usage:
  python3 test_v15.py <port> setup
  # redemarrer le serveur sur le meme cwd/state
  python3 test_v15.py <port> verify
"""
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t
from test_v13_entities import parse_spawn, parse_meta, find, summon


def bring(client):
    # Mobs wander and the server checks reach: fetch them before using one.
    for kind in ("Sheep", "Cow", "Wolf", "Villager"):
        client.send_chat(f"/tp @e[type={kind}] AliceV15")
    time.sleep(0.3)


def use_entity(client, eid):
    bring(client)
    client.conn.send_packet(0x02, t.encode_varint(eid) + t.encode_varint(0))
    time.sleep(0.25)


def set_held(client, item, count=64, damage=0):
    # The server refuses creative items in survival, so switch for the time of the gift.
    client.send_chat("/gamemode 1"); time.sleep(0.2)
    t.creative_set(client, 36, item, count, damage); time.sleep(0.2)
    client.send_chat("/gamemode 0"); time.sleep(0.2)
    client.conn.send_packet(0x09, struct.pack(">h", 0))
    time.sleep(0.2)


def inventory_items(client, mark):
    for pid, payload in reversed(client.events_since(mark)):
        if pid == 0x30 and payload and payload[0] == 0:
            return t.slot_items(payload)
    return []


def parse_trade_list(payload):
    if b"MC|TrList" not in payload:
        return None
    channel, pos = t.parse_string(payload, 0)
    if channel != "MC|TrList":
        return None
    _wid = struct.unpack(">i", payload[pos:pos + 4])[0]
    pos += 4
    count = payload[pos]
    pos += 1
    offers = []
    for _ in range(count):
        buy, pos = t.parse_slot(payload, pos)
        sell, pos = t.parse_slot(payload, pos)
        has_buy2 = payload[pos]
        pos += 1
        buy2 = (-1, 0, 0)
        if has_buy2:
            buy2, pos = t.parse_slot(payload, pos)
        disabled = payload[pos]
        pos += 1
        uses, max_uses = struct.unpack(">ii", payload[pos:pos + 8])
        pos += 8
        offers.append({"buy": buy, "buy2": buy2, "sell": sell,
                       "disabled": disabled, "uses": uses,
                       "max_uses": max_uses})
    return offers


def open_trade(client, eid):
    mark = client.snapshot()
    use_entity(client, eid)
    offers = find(client, mark,
                  lambda pid, pl: parse_trade_list(pl) if pid == 0x3F else None,
                  3.0)
    return offers, mark


def do_trade(client, offer):
    """Place buy (+buy2) depuis le hotbar puis clique le resultat."""
    # Selection offre 0 via MC|TrSel.
    payload = t.mc_string("MC|TrSel") + struct.pack(">i", 0)
    client.conn.send_packet(0x17, payload)
    time.sleep(0.2)
    for slot, item in ((0, offer["buy"]), (1, offer["buy2"])):
        if item[0] <= 0:
            continue
        t.creative_set(client, 36, item[0], min(64, item[1]), item[2])
        time.sleep(0.15)
        # Fenetre commerce: slot 30 = hotbar 0 (inv 36), slots 0/1 entrees.
        t.click(client, 6, 30)
        time.sleep(0.15)
        t.click(client, 6, slot)
        time.sleep(0.15)
    mark = client.snapshot()
    t.click(client, 6, 2)
    time.sleep(0.4)
    offers = None
    for pid, payload in client.events_since(mark):
        if pid == 0x3F:
            offers = parse_trade_list(payload) or offers
    return offers


def meta_for(client, mark, eid, timeout=3.0):
    return find(client, mark,
                lambda pid, pl: (lambda m: m if m and m["eid"] == eid
                                 else None)(parse_meta(pid, pl)), timeout)


def setup():
    a = t.Client("AliceV15").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look, 10.0)
    t.step("login+chunks v15", ok, f"eid={a.eid} pos={a.position_look}")
    a.send_chat("/op AliceV15")
    a.send_chat("/gamemode 1")
    a.send_chat("/time day")
    time.sleep(0.4)

    sheep, sheep_meta, _ = summon(a, "Sheep", 91)
    cow, _, _ = summon(a, "Cow", 92)
    wolf, _, _ = summon(a, "Wolf", 95)
    vil1, vil1_meta, _ = summon(a, "Villager", 120)
    vil2, _, _ = summon(a, "Villager", 120)
    t.step("summon sheep/cow/wolf/villagers",
           all(x is not None for x in (sheep, cow, wolf, vil1, vil2)),
           f"sheep={sheep} vil1={vil1} vil2={vil2}")

    a.send_chat("/gamemode 0")
    time.sleep(0.3)

    # Teinture rouge (351 meta1 -> laine 14) puis tonte cisailles.
    if sheep:
        set_held(a, 351, 4, 1)
        mark = a.snapshot()
        use_entity(a, sheep["eid"])
        meta = meta_for(a, mark, sheep["eid"])
        inv = inventory_items(a, mark)
        t.step("teinture mouton metadata16=14 + consommation",
               meta is not None and meta["entries"].get(16) == 14
               and len(inv) > 36 and inv[36][1] == 3,
               f"meta={meta} held={inv[36] if len(inv) > 36 else None}")
        set_held(a, 359, 1)
        mark = a.snapshot()
        use_entity(a, sheep["eid"])
        meta = meta_for(a, mark, sheep["eid"])
        inv = inventory_items(a, mark)
        wool_drop = any(pid == 0x0E for pid, _ in a.events_since(mark))
        t.step("tonte mouton metadata tondu + drop laine + usure cisailles",
               meta is not None and meta["entries"].get(16) == (14 | 16)
               and wool_drop
               and len(inv) > 36 and inv[36][0] == 359 and inv[36][2] == 1,
               f"meta={meta} drop={wool_drop} held={inv[36] if len(inv) > 36 else None}")

    # Traite vache : seau vide -> seau de lait dans la main.
    if cow:
        set_held(a, 325, 1)
        mark = a.snapshot()
        use_entity(a, cow["eid"])
        inv = inventory_items(a, mark)
        t.step("traite vache seau->lait 335",
               len(inv) > 36 and inv[36][0] == 335,
               f"held={inv[36] if len(inv) > 36 else None}")

    # Apprivoisement loup aux os (chance 1/3, stack 64).
    if wolf:
        set_held(a, 352, 64)
        tamed = None
        for _ in range(30):
            mark = a.snapshot()
            use_entity(a, wolf["eid"])
            meta = meta_for(a, mark, wolf["eid"], 1.0)
            if meta and meta["entries"].get(16, 0) & 1:
                tamed = meta
                break
        t.step("apprivoisement loup metadata apprivoise", tamed is not None,
               f"{tamed}")

    # Commerce par entite : offres du villageois clique, uses propres.
    if vil1 and vil2:
        a.send_chat("/gamemode 1")
        time.sleep(0.3)
        offers1, _ = open_trade(a, vil1["eid"])
        t.step("commerce villageois1 offres tier1 uses0",
               bool(offers1) and all(o["uses"] == 0 for o in offers1),
               f"{offers1}")
        after = do_trade(a, offers1[0]) if offers1 else None
        t.step("echange villageois1 uses offre0=1",
               bool(after) and after[0]["uses"] == 1, f"{after}")
        a.close_window(6)
        time.sleep(0.3)
        offers2, _ = open_trade(a, vil2["eid"])
        t.step("commerce villageois2 uses independants (0)",
               bool(offers2) and all(o["uses"] == 0 for o in offers2),
               f"{offers2}")
        a.close_window(6)

    # Cache chunks : bloc pose, relogin rapide, chunk servi (cache/version).
    px, py, pz = a.position_look or (8.5, 70.0, 8.5)
    bx, by, bz = int(px) + 3, int(py) + 2, int(pz) + 3
    a.send_chat(f"/setblock {bx} {by} {bz} 57")
    time.sleep(0.4)
    a.send_chat("/save-all")
    time.sleep(0.6)
    a.close()
    time.sleep(0.5)
    start = time.monotonic()
    b = t.Client("BobV15").login()
    ok = b.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look, 10.0)
    elapsed = time.monotonic() - start
    t.step("relogin chunks (cache)", ok and elapsed < 5.0,
           f"{elapsed:.2f}s chunks={len(b.chunks)}")
    b.close()


def verify():
    a = t.Client("AliceV15").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look, 10.0)
    t.step("verify login apres restart", ok, f"eid={a.eid}")
    time.sleep(1.0)
    spawns = []
    metas = {}
    for pid, payload in a.events_since(0):
        s = parse_spawn(pid, payload)
        if s:
            spawns.append(s)
        m = parse_meta(pid, payload)
        if m:
            metas.setdefault(m["eid"], {}).update(m["entries"])
    sheep = [s for s in spawns if s["kind"] == 91]
    # La laine repousse (timer aux2) entre setup et verify : le variant
    # rouge persistant est le critere, tondu ou repousse.
    shorn_red = [s for s in sheep
                 if metas.get(s["eid"], {}).get(16) in (14, 14 | 16)]
    t.step("persistance mouton variant rouge apres restart",
           len(shorn_red) >= 1,
           f"sheep={[(s['eid'], metas.get(s['eid'])) for s in sheep]}")
    wolves = [s for s in spawns if s["kind"] == 95]
    tamed = [s for s in wolves if metas.get(s["eid"], {}).get(16, 0) & 1]
    t.step("persistance loup apprivoise apres restart", len(tamed) >= 1,
           f"wolves={[(s['eid'], metas.get(s['eid'])) for s in wolves]}")
    villagers = [s for s in spawns if s["kind"] == 120]
    used_found = False
    details = []
    for v in villagers:
        offers, _ = open_trade(a, v["eid"])
        if offers:
            details.append((v["eid"], [o["uses"] for o in offers]))
            if any(o["uses"] >= 1 for o in offers):
                used_found = True
        a.close_window(6)
        time.sleep(0.2)
    t.step("persistance commerce uses>=1 apres restart", used_found,
           f"{details}")
    a.close()


def main():
    phase = sys.argv[2] if len(sys.argv) > 2 else "setup"
    if phase == "verify":
        verify()
    else:
        setup()
    passed = sum(1 for _, ok, _ in t.RESULTS if ok)
    print(f"\n{passed}/{len(t.RESULTS)} PASS")
    return 0 if passed == len(t.RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
