#!/usr/bin/env python3
"""RC-54: every plugin of plugins/ loads without error and does its job.

test_v5, test_v8 and test_v9 use welcome, home, economy and kit as an operator.
This suite covers a normal player: the protected spawn, and coins earned by mining.

    RATTLESTONE_BIN=$PWD/target/release/rattlestone python3 tests/test_rc54_plugins.py
"""
import glob
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _server_bin import REPO_ROOT, require_server_bin
import test_rc32_atomic_save as rc32

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f" -- {detail}"))


def wait_port(port):
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.5).close()
            return
        except OSError:
            time.sleep(0.1)


def main():
    # test_v4 reads the port from sys.argv when it is imported.
    port = rc32.free_port()
    sys.argv = [sys.argv[0], str(port)]
    import test_v4 as t

    d = tempfile.mkdtemp(prefix="rc54_")
    shutil.copytree(os.path.join(REPO_ROOT, "plugins"), os.path.join(d, "plugins"))
    with open(os.path.join(d, "server.properties"), "w") as f:
        f.write("spawn-monsters=false\n")
    log_path = os.path.join(d, "server.log")
    with open(log_path, "w") as log:
        srv = subprocess.Popen([require_server_bin(), str(port), "--op", "Boss"],
                               cwd=d, stdout=log, stderr=subprocess.STDOUT)
    try:
        wait_port(port)
        want = len(glob.glob(os.path.join(REPO_ROOT, "plugins", "*.txt")))
        found = re.search(r"\[plugins\] (\d+) plugins, (\d+) rules, (\d+) errors",
                          open(log_path, errors="replace").read())
        check(f"the {want} plugins load without error",
              found and int(found[1]) == want and found[3] == "0", found and found[0])

        boss = t.Client("Boss").login()
        guest = t.Client("Guest").login()
        for c in (boss, guest):
            c.wait_until(lambda c: c.eid and c.position_look and len(c.chunks) >= 9, 12.0)
        x, y, z = (int(v) for v in guest.position_look[:3])
        boss.send_chat("/gamemode 1 Guest")
        time.sleep(0.4)

        def dig(c, pos):
            """Creative dig. Returns (block became air, chat text)."""
            mark = guest.snapshot()
            c.conn.send_packet(0x07, bytes([0]) + t.encode_position(*pos) + b"\x01")
            time.sleep(0.8)
            events = guest.events_since(mark)
            air = any(pid == 0x23
                      and t.decode_position(struct.unpack(">q", p[:8])[0]) == pos
                      and t.decode_varint(p, 8)[0] >> 4 == 0 for pid, p in events)
            text = " ".join(t.chat_text(t.parse_string(p)[0]) for pid, p in events if pid == 0x02)
            return air, text

        def stone(pos):
            boss.send_chat("/setblock {} {} {} 1".format(*pos))
            time.sleep(0.4)
            return pos

        near = stone((x + 2, y, z))
        air, text = dig(guest, near)
        check("a player cannot break at spawn", not air and "protected" in text, (air, text))
        air, _ = dig(boss, near)
        check("an operator can", air)

        boss.send_chat("/tp Guest 40 80 40")
        time.sleep(1.0)
        far = stone((42, 80, 40))
        air, text = dig(guest, far)
        check("a player can break away from spawn", air and "protected" not in text, (air, text))
        mark = guest.snapshot()
        guest.send_chat("/balance")
        paid = guest.wait_until(lambda c: any(
            pid == 0x02 and b"Coin balance: 1" in p for pid, p in c.events_since(mark)), 3.0)
        seen = [p for pid, p in guest.events_since(mark) if pid == 0x02]
        check("mining earns a coin, a refused dig does not", paid, seen)
        boss.close()
        guest.close()
    finally:
        srv.terminate()
        srv.wait(timeout=10)
        shutil.rmtree(d, ignore_errors=True)
    print(f"{sum(map(bool, RESULTS))}/{len(RESULTS)} PASS")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
