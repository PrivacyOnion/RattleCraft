#!/usr/bin/env python3
"""AURA-Rattle v16: server.properties, favicon, seed, actionbar,
/inventaire, jukebox. Serveur frais requis avec, dans son cwd:
  server.properties: server-port=<port>, motd=Serveur Test V16,
                     max-players=7, level-seed=123456789
  server-icon.png: PNG <= 64 Ko
Usage: python3 test_v16.py <port>
"""
import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t


def main():
    conn = t.connect()
    conn.handshake(1)
    conn.send_packet(0, b"")
    pid, payload = conn.read_packet()
    text, _ = t.parse_string(payload, 0)
    data = json.loads(text)
    t.step("statut motd/max-players server.properties",
           pid == 0 and data["description"]["text"] == "Serveur Test V16"
           and data["players"]["max"] == 7, f"{data}")
    t.step("favicon server-icon.png base64",
           data.get("favicon", "").startswith("data:image/png;base64,"))
    conn.close()

    a = t.Client("AliceV16").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look, 10.0)
    t.step("login+chunks v16", ok, f"{a.position_look}")
    a.send_chat("/op AliceV16")
    a.send_chat("/gamemode 1")
    time.sleep(0.3)
    mark = a.snapshot()
    a.send_chat("/seed")
    time.sleep(0.5)
    chats = [p.decode("utf-8", "replace")
             for pid, p in a.events_since(mark) if pid == 2]
    t.step("/seed level-seed configurable",
           any("123456789" in c for c in chats), f"{chats}")
    mark = a.snapshot()
    a.send_chat("/title @a actionbar Bonjour action")
    time.sleep(0.5)
    # Protocol 47 has no actionbar title: it is Chat Message (0x02), position 2.
    bars = [p for pid, p in a.events_since(mark)
            if pid == 0x02 and p[-1] == 2 and b"Bonjour action" in p]
    t.step("/title actionbar -> chat 0x02 position 2", bool(bars), f"{bars}")
    mark = a.snapshot()
    a.send_chat("/inventaire")
    time.sleep(0.5)
    t.step("/inventaire fenetre 0x30",
           any(pid == 0x30 for pid, _ in a.events_since(mark)))
    px, py, pz = a.position_look or (8.5, 64.0, 8.5)
    bx, by, bz = int(px) + 2, int(py), int(pz) + 2
    a.send_chat(f"/setblock {bx} {by} {bz} 84")
    time.sleep(0.4)
    t.creative_set(a, 36, 2257, 1)
    a.conn.send_packet(0x09, struct.pack(">h", 0))
    time.sleep(0.2)
    mark = a.snapshot()
    a.place_block((bx, by, bz), 1, 2257)
    time.sleep(0.6)
    sounds = [p for pid, p in a.events_since(mark) if pid == 0x29]
    t.step("jukebox disque cat son record.cat",
           any(b"record.cat" in p for p in sounds), f"{sounds}")
    a.close()
    passed = sum(1 for _, ok, _ in t.RESULTS if ok)
    print(f"\n{passed}/{len(t.RESULTS)} PASS")
    return 0 if passed == len(t.RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
