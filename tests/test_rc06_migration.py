#!/usr/bin/env python3
"""RC-06: a world saved under the old name (aura-rattle-state.txt) opens without loss.

Checks, on a real server:
  a) the old save is loaded, and the next save writes rattlecraft-state.txt
     with the same block, while the old file keeps every byte;
  b) once the new save exists, the old one is ignored;
  c) a damaged old save falls back to its own .bak.

    RATTLECRAFT_BIN=$PWD/target/release/rattlecraft python3 tests/test_rc06_migration.py
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _server_bin import require_server_bin
import test_rc32_atomic_save as rc32

OLD, NEW = "aura-rattle-state.txt", "rattlecraft-state.txt"
POS = "20 70 20"
IRON, GOLD = 42, 41
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f" -- {detail}"))


def save(block):
    """A legacy v26 save: no SAVEFORMAT or checksum line."""
    return f"WORLDGEN 3\nMOBSAVED 1\nT 6001 0\nE 0 {POS} {block << 4}\n"


def read(d, name):
    try:
        with open(os.path.join(d, name)) as f:
            return f.read()
    except FileNotFoundError:
        return None


def block_there(d, block, then_save=False):
    """Start a server in d; is the block at POS the expected one?"""
    srv = rc32.IsolatedServer(d, rc32.free_port(), ops=["Mig:4"])
    try:
        srv.start()
        c = rc32.Proto47Client(srv.port, "Mig").login()
        c.wait_for_spawn()
        seen = c.chat_wait_for(f"/testforblock {POS} {block}", "Testforblock", 4.0)
        if then_save:
            c.chat_wait_for("/save-all", "auvegard", 6.0)
        c.close()
        return any("reussi" in m for m in seen), seen
    finally:
        srv.stop()


def write(d, name, text):
    with open(os.path.join(d, name), "w") as f:
        f.write(text)


def main():
    require_server_bin()
    dirs = []
    try:
        d = tempfile.mkdtemp(prefix="rc06_")
        dirs.append(d)
        write(d, OLD, save(IRON))
        ok, seen = block_there(d, IRON, then_save=True)
        check("a) old save is loaded", ok, seen)
        new = read(d, NEW)
        check("a) next save uses the new name and keeps the block",
              new is not None and f"E 0 {POS} {IRON << 4}\n" in new, (new or "")[:200])
        check("a) old file is untouched", read(d, OLD) == save(IRON))

        write(d, OLD, save(GOLD))
        ok, seen = block_there(d, IRON)
        check("b) the new save wins over the old one", ok, seen)

        d = tempfile.mkdtemp(prefix="rc06_")
        dirs.append(d)
        write(d, OLD, "WORLDGEN 3\n")
        write(d, OLD + ".bak", save(GOLD))
        ok, seen = block_there(d, GOLD)
        check("c) damaged old save falls back to its .bak", ok, seen)
    finally:
        for d in dirs:
            shutil.rmtree(d, ignore_errors=True)
    print(f"{sum(RESULTS)}/{len(RESULTS)} PASS")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
