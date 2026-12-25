#!/usr/bin/env python3
"""Static and live regression test for RC-31 (negative coordinate lookups).

Static checks run always against src/main.rt:
- verifies block_coord, chunk_coord, and chunk_from_block helpers exist with
  bounds contracts;
- verifies no direct truncating conversion of player/mob/drop/command
  position variables remains in src/main.rt.

Live checks run when RATTLECRAFT_BIN points to a compiled server binary:
- starts a fresh server on an ephemeral port (!= 25566) in a temp directory
  and stops it by PID on exit;
- bootstraps /op on the test player (matching current main behavior);
- tests all four quadrants (+x,+z), (-x,+z), (+x,-z), (-x,-z) with
  fractional coordinates for:
  1. chunk streaming: (-0.5, -0.5) -> chunk (-1, -1), (-16.5, -16.5) -> (-2, -2),
     plus (+0.5, +0.5) -> (0, 0), (-15.5, +0.5) -> (-1, 0), (+0.5, -15.5) -> (0, -1);
  2. lava damage: no damage at (-0.5, y, -0.5) when lava is only at (0, y, 0);
     real 0x06 health drop in all 4 quadrants when lava is at the floored block;
  3. End portal detection: no teleport at (-0.5, y, -0.5) when portal is only
     at (0, y, 0); real Respawn 0x07 (dim=1) at (-4.5, y, -4.5) when portal is
     at (-5, y, -5);
  4. drop spawn + pickup: /give in all 4 quadrants spawns the drop (0x0E) inside
     the floored block (not truncated toward 0) and is picked up into inventory
     (0x30 Window Items).

Run static only:
    python3 tests/test_rc31_neg_coords.py
Run static + live:
    RATTLECRAFT_BIN=$PWD/target/release/aura_rattle python3 tests/test_rc31_neg_coords.py
"""
import math
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO_ROOT, "src", "main.rt")


# ----------------------------------------------------------------- static checks
def run_static_checks():
    with open(SRC, encoding="utf-8") as f:
        src = f.read()

    bad_patterns = [
        ("px as i32", r"\bpx\s+as\s+i32\b"),
        ("py as i32", r"\bpy\s+as\s+i32\b"),
        ("pz as i32", r"\bpz\s+as\s+i32\b"),
        ("pl.x/y/z as i32", r"\bpl\.[xyz]\s+as\s+i32\b"),
        ("mob.x/y/z as i32", r"\bmob\.[xyz]\s+as\s+i32\b"),
        ("m.x/y/z as i32", r"\bm\.[xyz]\s+as\s+i32\b"),
        ("drop.x/y/z as i32", r"\bdrop\.[xyz]\s+as\s+i32\b"),
        ("t.x/y/z as i32", r"\bt\.[xyz]\s+as\s+i32\b"),
        ("p.x/y/z as i32", r"\bp\.[xyz]\s+as\s+i32\b"),
        ("(px/pz as i32).div_euclid(16)", r"\(p[xz]\s+as\s+i32\)\.div_euclid\(16\)"),
        ("(m.x/m.z as i32).div_euclid(16)", r"\(m\.[xz]\s+as\s+i32\)\.div_euclid\(16\)"),
        ("(p.x/p.z as i32).div_euclid(16)", r"\(p\.[xz]\s+as\s+i32\)\.div_euclid\(16\)"),
    ]
    checks = [
        ("block_coord helper defined with bounds contract",
         "fn block_coord(v: f64) -> i32" in src
         and "ensures { -30000000 ≤ result }" in src
         and "ensures { result ≤ 30000000 }" in src
         and "v.floor().clamp(-30000000.0, 30000000.0) as i32" in src),
        ("chunk_from_block helper defined with #[total] contract",
         "fn chunk_from_block(b: i32) -> i32" in src
         and "requires { -30000000 ≤ b }" in src
         and "ensures { -1875000 ≤ result }" in src
         and "b.div_euclid(16)" in src),
        ("chunk_coord delegates to chunk_from_block(block_coord(v))",
         "fn chunk_coord(v: f64) -> i32 {\n    chunk_from_block(block_coord(v))\n}" in src),
        ("floor math sanity across 4 quadrants and chunk boundaries",
         math.floor(0.5) == 0 and math.floor(-0.5) == -1
         and math.floor(-15.5) == -16 and math.floor(-16.5) == -17
         and (-1 // 16) == -1 and (-16 // 16) == -1 and (-17 // 16) == -2),
    ]
    for label, pat in bad_patterns:
        hits = []
        for lineno, line in enumerate(src.splitlines(), 1):
            code = line.split("//", 1)[0]
            if re.search(pat, code):
                hits.append(f"L{lineno}: {line.strip()}")
        checks.append((f"no direct truncating `{label}`", len(hits) == 0))
        if hits:
            for h in hits[:5]:
                print(f"    unexpected match: {h}")

    failed = 0
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'} [static]: {name}")
        failed += 0 if ok else 1
    return failed, len(checks)


# --------------------------------------------------------------- MC 1.8.9 client
def enc_varint(v):
    v &= 0xFFFFFFFF
    out = bytearray()
    while True:
        if v < 128:
            out.append(v)
            return bytes(out)
        out.append((v & 0x7F) | 0x80)
        v >>= 7


def dec_varint(data, pos=0):
    res = 0
    shift = 0
    while True:
        if pos >= len(data):
            raise ValueError("truncated varint")
        b = data[pos]
        pos += 1
        res |= (b & 0x7F) << shift
        if not (b & 0x80):
            return res & 0xFFFFFFFF, pos
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")


def mc_str(s):
    b = s.encode("utf-8")
    return enc_varint(len(b)) + b


def read_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("socket closed")
        buf.extend(chunk)
    return bytes(buf)


def read_varint_sock(sock):
    res = 0
    shift = 0
    while True:
        b = read_exact(sock, 1)[0]
        res |= (b & 0x7F) << shift
        if not (b & 0x80):
            return res & 0xFFFFFFFF
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")


class MCClient:
    def __init__(self, port, name):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5.0)
        self.sock.settimeout(5.0)
        self.port = port
        self.name = name
        self.compressed = False
        self.events = []
        self.lock = threading.Lock()
        self.stop_flag = False
        self.reader = None

    def send_raw(self, pid, payload=b""):
        inner = enc_varint(pid) + payload
        if self.compressed:
            frame = enc_varint(0) + inner
        else:
            frame = inner
        self.sock.sendall(enc_varint(len(frame)) + frame)

    def _recv_one(self):
        plen = read_varint_sock(self.sock)
        body = read_exact(self.sock, plen)
        if self.compressed:
            dlen, pos = dec_varint(body, 0)
            raw = body[pos:] if dlen == 0 else zlib.decompress(body[pos:])
        else:
            raw = body
        pid, pos = dec_varint(raw, 0)
        return pid, raw[pos:]

    def login(self):
        # Handshake (next_state=2 login)
        hs = enc_varint(47) + mc_str("127.0.0.1") + struct.pack(">H", self.port) + enc_varint(2)
        self.send_raw(0x00, hs)
        # Login Start
        self.send_raw(0x00, mc_str(self.name))
        while True:
            pid, pl = self._recv_one()
            if pid == 0x03:  # Set Compression
                self.compressed = True
            elif pid == 0x02:  # Login Success
                break
            elif pid == 0x00:
                raise RuntimeError(f"login disconnect: {pl!r}")
        self.sock.settimeout(1.0)
        self.reader = threading.Thread(target=self._loop, daemon=True)
        self.reader.start()

    def _loop(self):
        while not self.stop_flag:
            try:
                pid, pl = self._recv_one()
            except socket.timeout:
                continue
            except Exception:
                break
            if pid == 0x00:  # KeepAlive echo
                try:
                    self.send_raw(0x00, pl)
                except Exception:
                    break
                continue
            with self.lock:
                self.events.append((pid, pl))

    def mark(self):
        with self.lock:
            return len(self.events)

    def since(self, m):
        with self.lock:
            return list(self.events[m:])

    def wait_for(self, m, pred, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for pid, pl in self.since(m):
                res = pred(pid, pl)
                if res is not None:
                    return res
            time.sleep(0.05)
        return None

    def chat(self, msg):
        self.send_raw(0x01, mc_str(msg))

    def move_pos(self, x, y, z, on_ground=True):
        self.send_raw(0x04, struct.pack(">dddB", x, y, z, 1 if on_ground else 0))

    def close(self):
        self.stop_flag = True
        try:
            self.sock.close()
        except Exception:
            pass


def parse_slot(pl, pos):
    if pos + 2 > len(pl):
        return None, pos
    item_id = struct.unpack(">h", pl[pos:pos + 2])[0]
    pos += 2
    if item_id == -1:
        return (-1, 0, 0), pos
    if pos + 4 > len(pl):
        return None, pos
    count = pl[pos]
    dmg = struct.unpack(">h", pl[pos + 1:pos + 3])[0]
    nbt_tag = pl[pos + 3]
    pos += 4
    if nbt_tag != 0:
        # Stop parsing after first non-empty NBT compound (not expected here).
        return (item_id, count, dmg), len(pl)
    return (item_id, count, dmg), pos


def parse_window_items(pl):
    if len(pl) < 3:
        return []
    win_id = pl[0]
    count = struct.unpack(">h", pl[1:3])[0]
    if win_id != 0 or count <= 0:
        return []
    pos = 3
    out = []
    for _ in range(count):
        slot, pos = parse_slot(pl, pos)
        if slot is None:
            break
        out.append(slot)
    return out


def find_free_port():
    while True:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        if port != 25566:
            return port


def wait_port(port, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return True
        except OSError:
            time.sleep(0.1)
    return False


# ------------------------------------------------------------------ live checks
def run_live_checks(bin_path):
    port = find_free_port()
    tmpdir = tempfile.mkdtemp(prefix="rc31-live-")
    log_path = os.path.join(tmpdir, "server.log")
    log_f = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [bin_path, str(port), "--op", "RC31Tester"],
        cwd=tmpdir,
        stdout=log_f,
        stderr=subprocess.STDOUT,
    )
    client = None
    checks = []

    def record(name, ok, detail=""):
        checks.append((name, bool(ok)))
        suffix = f" ({detail})" if detail else ""
        print(f"{'PASS' if ok else 'FAIL'} [live]: {name}{suffix}", flush=True)

    try:
        if not wait_port(port, timeout=10.0):
            record("server startup", False, f"port {port} did not open")
            return 1, 1

        client = MCClient(port, "RC31Tester")
        client.login()
        joined = client.wait_for(0, lambda pid, pl: True if pid == 0x01 else None, timeout=4.0)
        record("login + Join Game 0x01", joined is not None)
        if not joined:
            return 1, 1

        # Wait for initial login chunk stream to finish before running chunk tests.
        time.sleep(0.5)
        client.chat("/op RC31Tester")
        time.sleep(0.25)
        client.chat("/gamemode 1")
        time.sleep(0.25)

        # ---- 1. Chunk streaming across all 4 quadrants & negative boundary ----
        stream_cases = [
            ("(+0.5, +0.5) -> chunk (0, 0)", 0.5, 0.5, (0, 0)),
            ("(-0.5, +0.5) -> chunk (-1, 0)", -0.5, 0.5, (-1, 0)),
            ("(+0.5, -0.5) -> chunk (0, -1)", 0.5, -0.5, (0, -1)),
            ("(-0.5, -0.5) -> chunk (-1, -1)", -0.5, -0.5, (-1, -1)),
            ("(-15.5, -15.5) -> chunk (-1, -1)", -15.5, -15.5, (-1, -1)),
            ("(-16.5, -16.5) -> chunk (-2, -2)", -16.5, -16.5, (-2, -2)),
        ]
        def collect_loaded_chunks(mark, expected_count=None, timeout=3.0):
            deadline = time.monotonic() + timeout
            last_n = -1
            quiet_since = None
            while time.monotonic() < deadline:
                chunks = [
                    struct.unpack(">ii", pl[:8])
                    for pid, pl in client.since(mark)
                    if pid == 0x21 and len(pl) >= 11 and struct.unpack(">H", pl[9:11])[0] != 0
                ]
                if expected_count is not None and len(chunks) >= expected_count:
                    time.sleep(0.15)
                    return [
                        struct.unpack(">ii", pl[:8])
                        for pid, pl in client.since(mark)
                        if pid == 0x21 and len(pl) >= 11 and struct.unpack(">H", pl[9:11])[0] != 0
                    ]
                if len(chunks) != last_n:
                    last_n = len(chunks)
                    quiet_since = time.monotonic()
                elif len(chunks) > 0 and expected_count is None and (time.monotonic() - quiet_since) >= 0.3:
                    return chunks
                time.sleep(0.05)
            return [
                struct.unpack(">ii", pl[:8])
                for pid, pl in client.since(mark)
                if pid == 0x21 and len(pl) >= 11 and struct.unpack(">H", pl[9:11])[0] != 0
            ]

        _ = collect_loaded_chunks(0, expected_count=None, timeout=3.0)
        for label, px, pz, expected in stream_cases:
            if px == -15.5:
                # Directly after (-0.5, -0.5): must stay in chunk (-1, -1) with no new chunks.
                m = client.mark()
                client.move_pos(px, 200.0, pz)
                chunks = collect_loaded_chunks(m, expected_count=None, timeout=0.5)
                record(f"chunk stream {label} stays in (-1,-1)",
                       len(chunks) == 0, f"unexpected chunks={chunks}")
                continue
            # Jump far away (chunk 20,20) so origin chunks are unloaded, and wait for full square.
            m_far = client.mark()
            client.move_pos(320.5, 200.0, 320.5)
            _ = collect_loaded_chunks(m_far, expected_count=25, timeout=3.0)
            m = client.mark()
            client.move_pos(px, 200.0, pz)
            chunks = collect_loaded_chunks(m, expected_count=25, timeout=3.0)
            if chunks:
                xs = [c[0] for c in chunks]
                zs = [c[1] for c in chunks]
                center = ((min(xs) + max(xs)) / 2.0, (min(zs) + max(zs)) / 2.0)
                ok = expected in chunks and center == (float(expected[0]), float(expected[1]))
            else:
                center = None
                ok = False
            record(f"chunk stream {label}", ok, f"center={center} count={len(chunks)}")

        # ---- 2. Lava damage: boundary check + 4 quadrants ----
        # Build safe stone platform at y=199 and clear y=200..202
        client.chat("/fill -3 199 -3 3 199 3 1")
        client.chat("/fill -3 200 -3 3 202 3 0")
        time.sleep(0.3)

        # Boundary: lava ONLY at (0, 200, 0); player in survival at (-0.5, 200.0, -0.5)
        client.chat("/setblock 0 200 0 11")
        client.chat("/setblock -1 200 -1 0")
        client.chat("/tp RC31Tester -0.5 200 -0.5")
        time.sleep(0.25)
        client.move_pos(-0.5, 200.0, -0.5)
        client.chat("/gamemode 0")
        m_bnd = client.mark()
        client.move_pos(-0.5, 200.0, -0.5)
        hit_wrong = client.wait_for(
            m_bnd,
            lambda pid, pl: struct.unpack(">f", pl[:4])[0]
            if (pid == 0x06 and len(pl) >= 4 and struct.unpack(">f", pl[:4])[0] < 20.0)
            else None,
            timeout=1.4,
        )
        record("lava boundary: no damage at (-0.5,200,-0.5) when lava is at (0,200,0)",
               hit_wrong is None, f"unexpected health={hit_wrong}")
        client.chat("/setblock 0 200 0 0")
        client.chat("/gamemode 1")
        time.sleep(0.15)

        lava_quads = [
            ("(+x,+z)", 1, 1, 1.5, 1.5),
            ("(-x,+z)", -1, 1, -0.5, 1.5),
            ("(+x,-z)", 1, -1, 1.5, -0.5),
            ("(-x,-z)", -1, -1, -0.5, -0.5),
        ]
        prev_hp = 20.0
        for qname, bx, bz, px, pz in lava_quads:
            client.chat("/gamemode 1")
            client.chat(f"/setblock {bx} 200 {bz} 11")
            client.chat(f"/tp RC31Tester {px} 200 {pz}")
            time.sleep(0.2)
            client.move_pos(px, 200.0, pz)
            client.chat("/gamemode 0")
            m_q = client.mark()
            dmg = client.wait_for(
                m_q,
                lambda pid, pl, ph=prev_hp: struct.unpack(">f", pl[:4])[0]
                if (pid == 0x06 and len(pl) >= 4 and struct.unpack(">f", pl[:4])[0] < ph)
                else None,
                timeout=2.5,
            )
            record(f"lava damage {qname} block=({bx},200,{bz}) pos=({px},200,{pz})",
                   dmg is not None, f"prev={prev_hp} new={dmg}")
            if dmg is not None:
                prev_hp = dmg
            client.chat(f"/setblock {bx} 200 {bz} 0")
            client.chat("/gamemode 1")
            time.sleep(0.15)

        # ---- 3. End portal detection: boundary check + negative coords ----
        client.chat("/fill -7 204 -7 2 204 2 1")
        client.chat("/fill -7 205 -7 2 207 2 0")
        time.sleep(0.25)

        # Boundary: portal ONLY at (0, 205, 0); player at (-0.5, 205.0, -0.5) -> no teleport
        client.chat("/setblock 0 205 0 119")
        client.chat("/tp RC31Tester -0.5 205 -0.5")
        time.sleep(0.2)
        m_pb = client.mark()
        client.move_pos(-0.5, 205.0, -0.5)
        bad_resp = client.wait_for(
            m_pb,
            lambda pid, pl: struct.unpack(">i", pl[:4])[0] if (pid == 0x07 and len(pl) >= 4) else None,
            timeout=0.8,
        )
        record("portal boundary: no teleport at (-0.5,205,-0.5) when portal is at (0,205,0)",
               bad_resp is None, f"unexpected respawn dim={bad_resp}")
        client.chat("/setblock 0 205 0 0")

        # Negative portal at (-5, 205, -5); player at (-4.5, 205.0, -4.5) -> Respawn dim=1
        client.chat("/setblock -5 205 -5 119")
        client.chat("/tp RC31Tester -4.5 205 -4.5")
        time.sleep(0.2)
        m_p = client.mark()
        client.move_pos(-4.5, 205.0, -4.5)
        resp_dim = client.wait_for(
            m_p,
            lambda pid, pl: struct.unpack(">i", pl[:4])[0] if (pid == 0x07 and len(pl) >= 4) else None,
            timeout=3.0,
        )
        record("portal negative coords (-5,205,-5) from (-4.5,205,-4.5) -> dim 1",
               resp_dim == 1, f"got dim={resp_dim}")
        # Return to Overworld for pickup tests
        client.chat("/setblock -5 205 -5 0")
        client.chat("/overworld")
        time.sleep(0.4)
        client.chat("/gamemode 1")
        time.sleep(0.2)

        # ---- 4. Drop spawn + pickup across all 4 quadrants ----
        client.chat("/fill -3 199 -3 3 199 3 1")
        client.chat("/fill -3 200 -3 3 202 3 0")
        time.sleep(0.25)

        pickup_quads = [
            ("(+x,+z)", 1, 1, 1.5, 1.5, 3),    # dirt
            ("(-x,+z)", -1, 1, -0.5, 1.5, 4),  # cobblestone
            ("(+x,-z)", 1, -1, 1.5, -0.5, 5),  # planks
            ("(-x,-z)", -1, -1, -0.5, -0.5, 12),  # sand
        ]
        for qname, bx, bz, px, pz, item_id in pickup_quads:
            client.chat(f"/tp RC31Tester {px} 200 {pz}")
            time.sleep(0.2)
            client.move_pos(px, 200.0, pz)
            m_d = client.mark()
            client.chat(f"/give RC31Tester {item_id} 1")

            # Parse 0x0E properly: varint eid, u8 type, i32 x*32, i32 y*32, i32 z*32
            def parse_item_spawn(pid, pl):
                if pid != 0x0E:
                    return None
                _, pos = dec_varint(pl, 0)
                if pos + 13 > len(pl) or pl[pos] != 2:
                    return None
                sx, sy, sz = struct.unpack(">iii", pl[pos + 1:pos + 13])
                return (sx / 32.0, sy / 32.0, sz / 32.0)

            spos = client.wait_for(m_d, parse_item_spawn, timeout=2.5)
            spawn_ok = (
                spos is not None
                and math.floor(spos[0]) == bx
                and math.floor(spos[2]) == bz
            )

            # v19_pickup_near runs on movement packets after pickup_delay (10 ticks = 0.5s).
            picked = False
            deadline = time.monotonic() + 3.5
            while time.monotonic() < deadline and not picked:
                time.sleep(0.15)
                client.move_pos(px, 200.0, pz)
                for pid, pl in client.since(m_d):
                    if pid == 0x30 and any(s[0] == item_id and s[1] >= 1 for s in parse_window_items(pl)):
                        picked = True
                        break
            record(
                f"drop spawn+pickup {qname} block=({bx},200,{bz}) item={item_id}",
                bool(spawn_ok and picked),
                f"spawn={spos} picked={bool(picked)}",
            )

    finally:
        if client is not None:
            client.close()
        proc.terminate()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3.0)
        log_f.close()

    failed = sum(1 for _, ok in checks if not ok)
    return failed, len(checks)


def main():
    s_fail, s_total = run_static_checks()
    print(f"Static summary: {s_total - s_fail}/{s_total} passed")

    bin_path = os.environ.get("RATTLECRAFT_BIN", "")
    l_fail, l_total = 0, 0
    if bin_path:
        if not os.path.isfile(bin_path) or not os.access(bin_path, os.X_OK):
            print(f"FAIL [live]: RATTLECRAFT_BIN is not executable: {bin_path}")
            return 1
        l_fail, l_total = run_live_checks(bin_path)
        print(f"Live summary: {l_total - l_fail}/{l_total} passed")
    else:
        print("INFO [live]: skipped (set RATTLECRAFT_BIN to run live 4-quadrant tests)")

    return 1 if (s_fail + l_fail) else 0


if __name__ == "__main__":
    sys.exit(main())
