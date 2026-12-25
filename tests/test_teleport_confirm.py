#!/usr/bin/env python3
"""Unit test for RC-10 (teleport confirm) and RC-02 (binary paths).

No server needed: feeds synthetic clientbound Player Position And Look
(0x08, protocol 47) packets to the v26 world test client and checks the
serverbound Player Position And Look (0x06) confirm it queues, including
relative-flag handling. Also checks the three v26 matrices resolve the
server binary from the repo root, not from tests/target/...

This does NOT prove the live matrix passes; that needs a built server
(RC-01) and a re-run, which is the next step in RC-10.
Run: python3 tests/test_teleport_confirm.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _server_bin as sb
import test_v26_live_world as world


def make_client():
    c = world.MCClient("127.0.0.1", 25566, "UnitTest")
    c.pos = (8.5, 70.0, 8.5)
    return c


def poslook(x, y, z, yaw, pitch, flags=0):
    return struct.pack(">dddffB", x, y, z, yaw, pitch, flags)


def main():
    checks = []

    # Absolute teleport: confirm echoes the exact position/look.
    c = make_client()
    c._dispatch(0x08, poslook(251.5, 40.0, -646.5, 90.0, 10.0, 0))
    pending = c._pending_teleport_confirm
    checks.append(("absolute 0x08 queues a confirm", pending is not None))
    if pending is not None:
        x, y, z, yaw, pitch, ground = struct.unpack(">dddffB", pending)
        checks.append(("confirm payload matches teleport",
                       (x, y, z) == (251.5, 40.0, -646.5)
                       and (yaw, pitch) == (90.0, 10.0)
                       and ground == 0))
    checks.append(("client pos updated", c.pos == (251.5, 40.0, -646.5)))
    checks.append(("confirm counted", c.teleport_confirms == 1))

    # Relative flags: x/z/yaw relative (bits 0, 2, 3), y/pitch absolute.
    c._pending_teleport_confirm = None
    c._dispatch(0x08, poslook(1.0, 65.0, -2.0, 45.0, -5.0, 0x01 | 0x04 | 0x08))
    checks.append(("relative fields resolved against current pos/look",
                   c.pos == (252.5, 65.0, -648.5) and c.yaw == 135.0
                   and c.pitch == -5.0))

    # RC-02: binary paths point at <repo>/target, never tests/target.
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    override = os.environ.get("RATTLECRAFT_BIN", "").strip()
    expected_candidates = {
        os.path.join(repo, "target", "release", name)
        for name in sb._CANDIDATE_NAMES
    }

    def _valid_bin_path(value):
        if override:
            return value == os.path.abspath(override)
        return value in expected_candidates and value == sb.resolve_server_bin()

    checks.append(("world BIN_PATH is repo-root target",
                   _valid_bin_path(world.BIN_PATH)))
    for mod_name, attr in (("test_v26_live_gameplay", "BINARY"),
                           ("test_v26_live_entities", "BIN_PATH")):
        mod = __import__(mod_name)
        value = getattr(mod, attr)
        checks.append((f"{mod_name} {attr} is repo-root target",
                       _valid_bin_path(value)))

    failed = 0
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}: {name}")
        failed += 0 if ok else 1
    print(f"{len(checks) - failed}/{len(checks)} unit checks pass "
          "(live matrix re-run still required, see docstring)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
