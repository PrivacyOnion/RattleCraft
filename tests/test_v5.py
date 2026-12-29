#!/usr/bin/env python3
"""Tests v5 Rattlestone: admin, scoreboard, equipes, commandes vanilla,
gamerules, worldborder, achievements, plugins, wither, tab completion."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t

def chat_has(client, mark, needle):
    def check(c):
        for pid, p in c.events_since(mark):
            if pid != 0x02:
                continue
            try:
                raw, _ = t.parse_string(p, 0)
            except Exception:
                continue
            if needle.lower() in t.chat_text(raw).lower():
                return True
        return False
    return client.wait_until(check, 3.0)

def pkt_has(client, mark, pid_want):
    return client.wait_until(lambda c: any(pid == pid_want for pid, p in c.events_since(mark)), 3.0)

def main():
    t.test_status()
    a = t.Client("AliceV5").login()
    b = t.Client("BobV5").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9, 6.0)
    t.step("login+chunks v5", ok, f"{len(a.chunks)} chunks")
    # plugin bienvenue (hook join ou chat bonjour)
    m = a.snapshot(); a.send_chat("hello everyone")
    t.step("plugin chat hook", chat_has(a, m, "Hello,"))
    m = a.snapshot(); a.send_chat("/rattlestone")
    t.step("plugin commande custom /rattlestone", chat_has(a, m, "Rattlestone is a Minecraft server"))
    m = a.snapshot(); a.send_chat("/plugins")
    t.step("/plugins liste", chat_has(a, m, "rules"))
    # admin
    for cmd, needle in [("/op AliceV5", "op"), ("/whitelist list", "Whitelist"),
                        ("/banlist", "Bans"), ("/gamerule keepInventory true", "keepInventory"),
                        ("/worldborder set 1000", "World border"),
                        ("/achievement give achievement.openInventory", "achievement"),
                        ("/stats", "Stats"), ("/tell BobV5 salut", "BobV5"),
                        ("/testfor @a", "passed"), ("/difficulty 1", "Difficulty")]:
        m = a.snapshot(); a.send_chat(cmd)
        t.step(cmd, chat_has(a, m, needle))
    m = a.snapshot(); a.send_chat("/scoreboard set AliceV5 42")
    t.step("/scoreboard paquets 0x3B/0x3C/0x3D",
           pkt_has(a, m, 0x3B) and pkt_has(a, m, 0x3C))
    m = a.snapshot(); a.send_chat("/team join rouge AliceV5")
    t.step("/team paquet 0x3E", pkt_has(a, m, 0x3E))
    m = a.snapshot(); a.send_chat("/title @a title Bonjour")
    t.step("/title paquet 0x45", pkt_has(a, m, 0x45))
    m = a.snapshot(); a.send_chat("/summon Wither")
    t.step("/summon Wither spawn mob", pkt_has(a, m, 0x0F))
    m = a.snapshot(); a.send_chat("/clone 0 64 0 1 65 1 20 64 20")
    t.step("/clone", chat_has(a, m, "Clone"))
    # tab completion serverbound 0x14
    m = a.snapshot()
    a.conn.send_packet(0x14, t.mc_string("/whi") + b"\x00")
    t.step("tab completion 0x3A", pkt_has(a, m, 0x3A))
    # stubs documentes
    for cmd in ["/debug start", "/publish", "/blockdata 0 64 0 {}", "/entitydata @p {}",
                "/execute @a ~ ~ ~ say hi", "/spreadplayers 0 0 10 100 false @a",
                "/trigger x", "/save-off", "/save-on"]:
        m = a.snapshot(); a.send_chat(cmd)
        t.step(cmd + " repond", a.wait_until(
            lambda c: any(pid == 0x02 for pid, p in c.events_since(m)), 3.0))
    a.close(); b.close()
    passed = sum(1 for _, ok, _ in t.RESULTS if ok)
    print(f"\n{passed}/{len(t.RESULTS)} PASS")
    return 0 if passed == len(t.RESULTS) else 1

if __name__ == "__main__":
    sys.exit(main())
