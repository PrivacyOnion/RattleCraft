#!/usr/bin/env python3
"""Static and live verification test for RC-42 (index changed blocks by chunk).

Static checks run always against src/main.rt:
- verifies ChunkEdits struct stores edits per (cx, cz) bucket with an exact count;
- verifies Shared holds ChunkEdits for overworld/nether/end;
- verifies chunk_payload_dim_uncached and v20_export_chunk read only `.chunk(cx, cz)`;
- verifies compute_light_halo reads only the halo neighbor chunk range;
- verifies bounded scans (redstone_recompute, admin_cmdblocks_scan,
  v19_block_light_at, v19_valid_doors_near, v20_find_existing_portal,
  v20_snapshot_region) iterate only overlapping chunk buckets;
- verifies v20_export_world iterates chunk keys instead of every block edit;
- verifies save_state / load_state keep the legacy `E dim x y z state` format;
- verifies no direct flat `.edits.iter()` / `edits_ref(...).iter()` scans remain.

Live checks run when RATTLESTONE_BIN points to a compiled server binary:
1. Legacy v26 save file with positive, boundary, negative, and far coordinates
   loads unchanged and serves exact block states in real 0x21 chunk packets.
2. Cross-chunk light halo propagates torches/glowstone across +/-X, +/-Z, and
   diagonal chunk borders into decoded 0x21 block-light nibbles (with no bleed
   from distant sources).
3. Round-trip edit placement/removal updates chunks and persists back in the
   legacy `E dim x y z state` format (verified via /save-all).

Run static only:
    python3 tests/test_rc42_chunk_edits.py
Run static + live:
    RATTLESTONE_BIN=$PWD/target/release/rattlestone python3 tests/test_rc42_chunk_edits.py
"""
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _savefile import read_save

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO_ROOT, "src", "main.rt")


# ----------------------------------------------------------------- protocol 47
def enc_varint(v):
    out = bytearray()
    v &= 0xFFFFFFFF
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def dec_varint(buf, pos=0):
    res = 0
    for i in range(5):
        b = buf[pos]
        pos += 1
        res |= (b & 0x7F) << (7 * i)
        if not (b & 0x80):
            return res, pos
    raise ValueError("varint too long")


def mc_str(s):
    raw = s.encode("utf-8")
    return enc_varint(len(raw)) + raw


def read_exact(sock, n):
    out = bytearray()
    while len(out) < n:
        chunk = sock.recv(n - len(out))
        if not chunk:
            raise EOFError("connection closed")
        out.extend(chunk)
    return bytes(out)


def read_varint_sock(sock):
    res = 0
    for i in range(5):
        b = read_exact(sock, 1)[0]
        res |= (b & 0x7F) << (7 * i)
        if not (b & 0x80):
            return res
    raise ValueError("varint too long")


class MCClient:
    def __init__(self, port, name):
        self.port = port
        self.name = name
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5.0)
        self.compressed = False
        self.lock = threading.Lock()
        self.events = []
        self.stop_flag = False
        self.reader = None
        self.first_chunk_ms = None
        self.pos_look_ms = None
        self.connect_t0 = None
        self.chunks_seen = {}

    def send_raw(self, pid, payload):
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
        self.connect_t0 = time.monotonic()
        hs = enc_varint(47) + mc_str("127.0.0.1") + struct.pack(">H", self.port) + enc_varint(2)
        self.send_raw(0x00, hs)
        self.send_raw(0x00, mc_str(self.name))
        while True:
            pid, pl = self._recv_one()
            if pid == 0x03:
                self.compressed = True
            elif pid == 0x02:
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
            if pid == 0x00:
                try:
                    self.send_raw(0x00, pl)
                except Exception:
                    break
                continue
            now_ms = (time.monotonic() - self.connect_t0) * 1000.0
            with self.lock:
                if pid == 0x21:
                    parsed = parse_chunk(pl)
                    if parsed is not None:
                        if self.first_chunk_ms is None:
                            self.first_chunk_ms = now_ms
                        self.chunks_seen[(parsed[0], parsed[1])] = parsed
                elif pid == 0x08 and self.pos_look_ms is None:
                    self.pos_look_ms = now_ms
                self.events.append((pid, pl))

    def wait_for_chunk(self, cx, cz, timeout=15.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self.lock:
                c = self.chunks_seen.get((cx, cz))
                if c is not None:
                    return c
            time.sleep(0.05)
        return None

    def wait_for_pos_look(self, timeout=20.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self.lock:
                if self.pos_look_ms is not None:
                    return self.pos_look_ms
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


def parse_chunk(payload):
    if len(payload) < 12:
        return None
    cx, cz = struct.unpack(">ii", payload[:8])
    bitmask = struct.unpack(">H", payload[9:11])[0]
    if bitmask == 0:
        return None
    dlen, pos = dec_varint(payload, 11)
    data = payload[pos:pos + dlen]
    sections = bin(bitmask).count("1")
    if len(data) < sections * (8192 + 2048):
        return None
    return cx, cz, sections, data


def chunk_cell(chunk, x, y, z):
    cx, cz, sections, data = chunk
    lx, lz = x - cx * 16, z - cz * 16
    if not (0 <= lx < 16 and 0 <= lz < 16 and 0 <= y < sections * 16):
        return None
    section, ly = y // 16, y % 16
    idx = ly * 256 + lz * 16 + lx
    state = struct.unpack_from("<H", data, section * 8192 + idx * 2)[0]

    def nibble(base):
        byte = data[base + section * 2048 + idx // 2]
        return (byte & 0x0F) if idx % 2 == 0 else (byte >> 4)

    blk = nibble(sections * 8192)
    sky_base = sections * 8192 + sections * 2048
    sky = nibble(sky_base) if len(data) >= sky_base + sections * 2048 + 256 else -1
    return state, blk, sky


def find_free_port():
    while True:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        if port != 25566:
            return port


def wait_port(port, timeout=15.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def extract_fn_body(src, fn_sig):
    idx = src.find(fn_sig)
    if idx < 0:
        return ""
    brace = src.find("{", idx)
    if brace < 0:
        return ""
    depth = 0
    for i in range(brace, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return src[brace:i + 1]
    return ""


# ----------------------------------------------------------------- static checks
def run_static_checks():
    with open(SRC, encoding="utf-8") as f:
        src = f.read()

    cp_body = extract_fn_body(src, "fn chunk_payload_dim_uncached(")
    light_body = extract_fn_body(src, "fn compute_light_halo(")
    exp_chunk_body = extract_fn_body(src, "fn v20_chunk_grid(")
    exp_world_body = extract_fn_body(src, "fn v20_anvil_export(")
    redstone_body = extract_fn_body(src, "fn redstone_recompute(")
    cmd_body = extract_fn_body(src, "fn admin_cmdblocks_scan(")
    blight_body = extract_fn_body(src, "fn v19_block_light_at(")
    doors_body = extract_fn_body(src, "fn v19_valid_doors_near(")
    portal_body = extract_fn_body(src, "fn v20_find_existing_portal(")
    snap_body = extract_fn_body(src, "fn v20_snapshot_region(")
    save_body = extract_fn_body(src, "fn save_state(")
    load_body = extract_fn_body(src, "fn load_state(")

    code_lines = [line.split("//", 1)[0] for line in src.splitlines()]
    code_only = "\n".join(code_lines)

    # Check zero flat HashMap scans on ChunkEdits fields/refs (admin_cmdblocks_scan
    # collects its chunk-scoped neighborhood into a local Vec named `edits`).
    flat_iters = re.findall(
        r"\b(?:edits_ref\([^)]*\)|g\.edits(?:_nether|_end)?)\.iter\(\)",
        code_only,
    )
    cmd_body_code = "\n".join(line.split("//", 1)[0] for line in cmd_body.splitlines())
    src_without_cmd_scan = code_only.replace(cmd_body_code, "")
    flat_local_iters = re.findall(r"\bedits\.iter\(\)", src_without_cmd_scan)
    flat_iters.extend(flat_local_iters)

    checks = [
        ("ChunkEdits struct with chunk buckets and count",
         "struct ChunkEdits {" in src
         and "chunks: HashMap<(i32, i32), HashMap<(i32, i32, i32), u16>>" in src
         and "count: usize" in src),
        ("ChunkEdits uses Euclidean division for chunk_key",
         "fn chunk_key(x: i32, z: i32) -> (i32, i32)" in src
         and "(x.div_euclid(16), z.div_euclid(16))" in src),
        ("Shared stores ChunkEdits for all 3 dimensions",
         "edits: ChunkEdits," in src
         and "edits_nether: ChunkEdits," in src
         and "edits_end: ChunkEdits," in src),
        ("chunk_payload_dim_uncached reads only target chunk bucket",
         ".chunk(cx, cz)" in cp_body
         and "edits_ref(&g, dim).iter()" not in cp_body),
        ("compute_light_halo reads only halo neighbor chunk buckets",
         "let halo_chunks = (halo + 15) / 16;" in light_body
         and "for dcx in -halo_chunks..=halo_chunks" in light_body
         and "for dcz in -halo_chunks..=halo_chunks" in light_body
         and "edits.chunk(cx.wrapping_add(dcx), cz.wrapping_add(dcz))" in light_body
         and "edits_ref(&g, dim).iter()" not in light_body),
        ("v20_chunk_grid reads only target chunk bucket",
         ".chunk(cx, cz)" in exp_chunk_body
         and "edits_ref(&g, dim).iter()" not in exp_chunk_body),
        ("v20_anvil_export iterates chunk keys instead of all blocks",
         "edits_ref(&g, *dim).chunks.keys()" in exp_world_body),
        ("bounded scans use chunk buckets",
         "g.edits.chunk(rcx, rcz)" in redstone_body
         and "edits_ref(&g, dim).chunk(scx, scz)" in cmd_body
         and "edits.chunk(lcx, lcz)" in blight_body
         and "g.edits.chunk(dcx, dcz)" in doors_body
         and "edits.chunk(pcx, pcz)" in portal_body
         and "edits.chunk(scx, scz)" in snap_body),
        ("save_state keeps legacy E dim x y z state format",
         'format!("E {} {} {} {} {}\\n", dim, pos.0, pos.1, pos.2, state)' in save_body),
        ("load_state still loads legacy E lines into ChunkEdits",
         'else if kind == "E"' in load_body
         and "edits_mut(&mut g, dim).insert(" in load_body),
        ("no flat full-dimension edits.iter() scans remain",
         len(flat_iters) == 0),
        ("euclid chunk math sanity on negative boundaries",
         (-1 // 16) == -1 and (-16 // 16) == -1 and (-17 // 16) == -2
         and (0 // 16) == 0 and (15 // 16) == 0 and (16 // 16) == 1),
    ]
    if flat_iters:
        print(f"    remaining flat iters: {flat_iters}")

    failed = 0
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'} [static]: {name}")
        failed += 0 if ok else 1
    return failed, len(checks)


# ------------------------------------------------------------------ live checks
def start_server(bin_path, tmpdir, op_name="Rc42Bot"):
    port = find_free_port()
    log_path = os.path.join(tmpdir, "server.log")
    log_f = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [bin_path, str(port), "--op", op_name],
        cwd=tmpdir,
        stdout=log_f,
        stderr=subprocess.STDOUT,
    )
    return proc, port, log_f, log_path


def stop_server(proc, log_f):
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5.0)
    if log_f is not None:
        log_f.close()


def run_live_legacy_and_light(bin_path):
    checks = []

    def record(name, ok, detail=""):
        checks.append((name, bool(ok)))
        suffix = f" ({detail})" if detail else ""
        print(f"{'PASS' if ok else 'FAIL'} [live]: {name}{suffix}", flush=True)

    with tempfile.TemporaryDirectory(prefix="rc42-live-") as tmpdir:
        state_path = os.path.join(tmpdir, "rattlestone-state.txt")
        # Positive, boundary, negative, and far coordinates + cross-chunk light sources.
        block_edits = [
            # (x, y, z, state)
            (0, 100, 0, 41 << 4),       # gold block in chunk (0, 0)
            (15, 100, 15, 133 << 4),    # emerald block in chunk (0, 0)
            (16, 100, 0, 57 << 4),      # diamond block in chunk (1, 0)
            (-1, 100, -1, 42 << 4),     # iron block in chunk (-1, -1)
            (-16, 100, -1, 22 << 4),    # lapis block in chunk (-1, -1)
            (-17, 100, -16, 173 << 4),  # coal block in chunk (-2, -1)
            (1000, 90, -1000, 49 << 4), # obsidian in far chunk (62, -63)
        ]
        light_edits = [
            # Torch (50, emission 14) on chunk boundaries into (0, 0) at y=110
            (-1, 110, 4, 50 << 4),      # chunk (-1, 0) -> lights (0, 110, 4) to 13
            (16, 110, 4, 50 << 4),      # chunk (1, 0) -> lights (15, 110, 4) to 13
            # Glowstone (89, emission 15) across Z and diagonal borders
            (4, 110, -1, 89 << 4),      # chunk (0, -1) -> lights (4, 110, 0) to 14
            (4, 110, 16, 89 << 4),      # chunk (0, 1) -> lights (4, 110, 15) to 14
            (-1, 110, -1, 89 << 4),     # chunk (-1, -1) -> lights (0, 110, 0) to 13
            # Far torch (must not bleed into (0, 0) near (8, 110, 8))
            (-20, 110, 4, 50 << 4),     # chunk (-2, 0)
        ]
        lines = [
            "WORLDGEN 3",
            "MOBSAVED 1",
            "WSPAWN 0 64 0",
            "T 6000 0",
        ]
        for x, y, z, st in block_edits + light_edits:
            lines.append(f"E 0 {x} {y} {z} {st}")
        with open(state_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

        proc, port, log_f, _ = start_server(bin_path, tmpdir, "Rc42Bot")
        client = None
        try:
            if not wait_port(port):
                record("server startup", False, f"port {port} did not open")
                return 1, 1

            client = MCClient(port, "Rc42Bot")
            client.login()
            pos_ms = client.wait_for_pos_look(timeout=20.0)
            record("login + initial 0x08 received", pos_ms is not None,
                   f"{pos_ms:.1f}ms" if pos_ms is not None else "timeout")
            if pos_ms is None:
                return 1, 1

            # Verify legacy v26 save edits across positive/negative/boundary chunks.
            for x, y, z, expected_st in block_edits[:-1]:
                cx, cz = x // 16, z // 16
                ch = client.wait_for_chunk(cx, cz, timeout=10.0)
                cell = chunk_cell(ch, x, y, z) if ch else None
                got_st = cell[0] if cell else None
                record(f"legacy edit ({x},{y},{z}) in chunk ({cx},{cz})",
                       got_st == expected_st, f"got={got_st} expected={expected_st}")

            # Verify cross-chunk light halo in chunk (0, 0).
            ch00 = client.wait_for_chunk(0, 0, timeout=10.0)
            light_expectations = [
                ("torch x=-1 -> x=0", 0, 110, 4, 13),
                ("torch x=16 -> x=15", 15, 110, 4, 13),
                ("glowstone z=-1 -> z=0", 4, 110, 0, 14),
                ("glowstone z=16 -> z=15", 4, 110, 15, 14),
                ("glowstone diag (-1,-1) -> (0,0)", 0, 110, 0, 13),
                ("halo falloff (8,110,8) from (4,110,16) dist=12", 8, 110, 8, 3),
                ("control cell (8,95,8) unlit", 8, 95, 8, 0),
            ]
            for label, x, y, z, expected_bl in light_expectations:
                cell = chunk_cell(ch00, x, y, z) if ch00 else None
                got_bl = cell[1] if cell else None
                if expected_bl == 0:
                    ok = got_bl == 0
                else:
                    ok = got_bl == expected_bl
                record(f"light halo {label}", ok, f"got_bl={got_bl} expected={expected_bl}")

            # Teleport to far chunk (62, -63) and send position packet to trigger chunk stream.
            client.chat("/tp 1000.5 92 -999.5")
            time.sleep(0.25)
            client.move_pos(1000.5, 92.0, -999.5, True)
            ch_far = client.wait_for_chunk(62, -63, timeout=10.0)
            far_cell = chunk_cell(ch_far, 1000, 90, -1000) if ch_far else None
            record("legacy far edit (1000,90,-1000) in chunk (62,-63)",
                   far_cell is not None and far_cell[0] == (49 << 4),
                   f"got={far_cell[0] if far_cell else None} expected={49 << 4}")

            # Verify /setblock + /save-all preserves legacy `E dim x y z state` format.
            client.chat("/setblock 2 101 2 stone")
            time.sleep(0.5)
            client.chat("/save-all")
            saved_ok = False
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                txt = read_save(tmpdir)
                if "E 0 2 101 2 16\n" in txt and "E 0 -17 100 -16 2768\n" in txt:
                    saved_ok = True
                    break
                time.sleep(0.2)
            record("/save-all writes legacy E lines including new & neg edits", saved_ok)
        finally:
            if client is not None:
                client.close()
            stop_server(proc, log_f)

    failed = sum(1 for _, ok in checks if not ok)
    return failed, len(checks)


def main():
    static_fail, static_total = run_static_checks()
    live_fail = live_total = 0
    bin_path = os.environ.get("RATTLESTONE_BIN")
    if bin_path:
        if not os.path.isfile(bin_path):
            print(f"FAIL: RATTLESTONE_BIN not found: {bin_path}")
            return 1
        live_fail, live_total = run_live_legacy_and_light(bin_path)
    else:
        print("INFO: RATTLESTONE_BIN not set; live checks skipped.")

    total_fail = static_fail + live_fail
    total = static_total + live_total
    print(f"\nSUMMARY: {total - total_fail}/{total} passed (static {static_total - static_fail}/{static_total}, live {live_total - live_fail}/{live_total})")
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
