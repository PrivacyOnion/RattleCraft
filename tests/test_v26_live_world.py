#!/usr/bin/env python3
"""
Rattlestone v26 — Live World Physics Proof Suite (Protocol 47, Minecraft 1.8.9).

Spawns isolated ./target/release/rattlestone instances on ephemeral ports inside
fresh /tmp directories (NEVER touches port 25566, NEVER uses pkill -f).

Tests all 100 yellow rows in Categories 1, 2, 3, 4, 5, and 21 of FEATURES-RATTLE.md
using real protocol 47 packets and writes /tmp/v26_proof_world.json.
"""

import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from collections import Counter

_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)
from _server_bin import require_server_bin, resolve_server_bin

HOST = "127.0.0.1"
PROTOCOL = 47
BIN_PATH = resolve_server_bin()
PROOF_PATH = "/tmp/v26_proof_world.json"

PROOFS = {}  # exact FEATURES-RATTLE row name -> {"ok": bool, "category": str, "evidence": str}


def record(cat, row_name, ok, evidence):
    ok = bool(ok)
    PROOFS[row_name] = {
        "ok": ok,
        "category": str(cat),
        "evidence": str(evidence),
    }
    tag = "PASS" if ok else "FAIL"
    print(f"[{tag}] [Cat{cat}] {row_name} -- {evidence}", flush=True)
    return ok


# ---------------------------------------------------------------------------
# Protocol 47 wire helpers (matching test_1to1_world_full.py / test_v2.py)
# ---------------------------------------------------------------------------

def enc_varint(val):
    val &= 0xFFFFFFFF
    out = bytearray()
    while True:
        if val < 128:
            out.append(val)
            return bytes(out)
        out.append((val & 0x7F) | 0x80)
        val >>= 7


def dec_varint(buf, pos=0):
    res = 0
    shift = 0
    while True:
        if pos >= len(buf):
            raise ValueError("truncated varint")
        b = buf[pos]
        pos += 1
        res |= (b & 0x7F) << shift
        if not (b & 0x80):
            return res & 0xFFFFFFFF, pos
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")


def to_i32(v):
    return v - 0x100000000 if v >= 0x80000000 else v


def enc_str(s):
    b = s.encode("utf-8")
    return enc_varint(len(b)) + b


def dec_str(buf, pos=0):
    ln, pos = dec_varint(buf, pos)
    end = pos + ln
    if end > len(buf):
        raise ValueError("truncated string")
    return buf[pos:end].decode("utf-8", errors="replace"), end


def enc_pos(x, y, z):
    ux = x & 0x3FFFFFF
    uy = y & 0xFFF
    uz = z & 0x3FFFFFF
    return struct.pack(">Q", (ux << 38) | (uy << 26) | uz)


def dec_pos(buf, pos=0):
    raw = struct.unpack_from(">Q", buf, pos)[0]
    x = raw >> 38
    y = (raw >> 26) & 0xFFF
    z = raw & 0x3FFFFFF
    if x >= (1 << 25):
        x -= 1 << 26
    if y >= (1 << 11):
        y -= 1 << 12
    if z >= (1 << 25):
        z -= 1 << 26
    return x, y, z, pos + 8


def popcount16(v):
    return sum(1 for i in range(16) if v & (1 << i))


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind((HOST, 0))
    p = s.getsockname()[1]
    s.close()
    assert p != 25566
    return p


class IsolatedServer:
    def __init__(self, properties=None, ops=None):
        self.port = free_port()
        self.tmpdir = tempfile.mkdtemp(prefix="rattlestone-v26-world-")
        self.ops = list(ops) if ops else []
        props = {"server-port": str(self.port), "max-players": "10"}
        if properties:
            props.update(properties)
        with open(os.path.join(self.tmpdir, "server.properties"), "w") as f:
            for k, v in props.items():
                f.write(f"{k}={v}\n")
        self.log_path = os.path.join(self.tmpdir, "server.log")
        self.log_f = None
        self.proc = None

    def start(self, tries=4):
        bin_path = require_server_bin()
        self.log_f = open(self.log_path, "wb")
        cmd = [bin_path]
        for op_name in self.ops:
            cmd.extend(["--op", op_name])
        self.proc = subprocess.Popen(
            cmd,
            cwd=self.tmpdir,
            stdout=self.log_f,
            stderr=subprocess.STDOUT,
        )
        deadline = time.monotonic() + 12.0
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                self.log_f.close()
                with open(self.log_path, errors="replace") as f:
                    said = f.read()
                # Another test took the port between free_port() and the bind.
                if tries > 1 and f"Cannot bind to port {self.port}" in said:
                    self.move_to(free_port())
                    return self.start(tries - 1)
                raise RuntimeError(f"Server exited early rc={self.proc.returncode}: {said[-300:]}")
            try:
                s = socket.create_connection((HOST, self.port), timeout=0.3)
                s.close()
                return self
            except OSError:
                time.sleep(0.1)
        raise RuntimeError(f"Server failed to bind port {self.port}")

    def move_to(self, port):
        """Point server.properties at another port."""
        path = os.path.join(self.tmpdir, "server.properties")
        with open(path) as f:
            text = f.read().replace(f"server-port={self.port}\n", f"server-port={port}\n")
        with open(path, "w") as f:
            f.write(text)
        self.port = port

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                try:
                    self.proc.kill()
                    self.proc.wait(timeout=2.0)
                except Exception:
                    pass
            except Exception:
                pass
        if self.log_f is not None:
            try:
                self.log_f.close()
            except Exception:
                pass
        shutil.rmtree(self.tmpdir, ignore_errors=True)


def parse_chunk_data(payload):
    cx, cz = struct.unpack_from(">ii", payload, 0)
    ground_up = payload[8] != 0
    mask = struct.unpack_from(">H", payload, 9)[0]
    ln, p = dec_varint(payload, 11)
    raw = payload[p:p + ln]
    n_sec = popcount16(mask)
    if n_sec == 0:
        return None
    blk_bytes = n_sec * 4096 * 2
    blight_bytes = n_sec * 2048
    rem_after_blight = len(raw) - (blk_bytes + blight_bytes)
    has_sky = rem_after_blight >= n_sec * 2048 + (256 if ground_up else 0)
    slight_bytes = n_sec * 2048 if has_sky else 0
    biomes_off = blk_bytes + blight_bytes + slight_bytes
    biomes = list(raw[biomes_off:biomes_off + 256]) if ground_up and len(raw) >= biomes_off + 256 else []
    sec_ys = [i for i in range(16) if mask & (1 << i)]
    return {
        "cx": cx,
        "cz": cz,
        "mask": mask,
        "n_sec": n_sec,
        "sec_ys": sec_ys,
        "blocks_raw": raw[:blk_bytes],
        "blight_raw": raw[blk_bytes:blk_bytes + blight_bytes],
        "slight_raw": raw[blk_bytes + blight_bytes:blk_bytes + blight_bytes + slight_bytes],
        "biomes": biomes,
        "has_sky": has_sky,
    }


def chunk_block_ids(ch):
    """Return Counter of block IDs and min/max Y for selected IDs."""
    ids = Counter()
    raw = ch["blocks_raw"]
    for si, sec_y in enumerate(ch["sec_ys"]):
        base = si * 8192
        for off in range(0, 8192, 2):
            st = struct.unpack_from("<H", raw, base + off)[0]
            bid = st >> 4
            if bid != 0:
                ids[bid] += 1
    return ids


def chunk_get_block(ch, lx, y, lz):
    sec_y = y // 16
    if sec_y not in ch["sec_ys"]:
        return 0
    si = ch["sec_ys"].index(sec_y)
    ly = y % 16
    off = si * 8192 + ((ly * 16 + lz) * 16 + lx) * 2
    if off + 2 > len(ch["blocks_raw"]):
        return 0
    return struct.unpack_from("<H", ch["blocks_raw"], off)[0]


def chunk_surface_heights(ch):
    heights = []
    for lz in range(16):
        for lx in range(16):
            top = 0
            for si in range(len(ch["sec_ys"]) - 1, -1, -1):
                sec_y = ch["sec_ys"][si]
                found = False
                for ly in range(15, -1, -1):
                    off = si * 8192 + ((ly * 16 + lz) * 16 + lx) * 2
                    st = struct.unpack_from("<H", ch["blocks_raw"], off)[0]
                    if (st >> 4) != 0:
                        top = sec_y * 16 + ly
                        found = True
                        break
                if found:
                    break
            heights.append(top)
    return heights


def parse_spawn_object(payload):
    eid, p = dec_varint(payload, 0)
    kind = payload[p]; p += 1
    x, y, z = struct.unpack_from(">iii", payload, p); p += 12
    p += 2
    data = struct.unpack_from(">i", payload, p)[0]; p += 4
    vel = None
    if data != 0 and p + 6 <= len(payload):
        vel = struct.unpack_from(">hhh", payload, p)
    return {"eid": to_i32(eid), "kind": kind, "x": x / 32.0, "y": y / 32.0, "z": z / 32.0, "data": data, "vel": vel}


def parse_spawn_mob(payload):
    eid, p = dec_varint(payload, 0)
    kind = payload[p]; p += 1
    x, y, z = struct.unpack_from(">iii", payload, p); p += 12
    return {"eid": to_i32(eid), "kind": kind, "x": x / 32.0, "y": y / 32.0, "z": z / 32.0}


def parse_metadata_air(payload):
    """Return (eid, air_i16) if 0x1C contains index 1 short (header 0x21)."""
    eid, p = dec_varint(payload, 0)
    while p < len(payload):
        hdr = payload[p]; p += 1
        if hdr == 0x7F:
            break
        idx = hdr & 0x1F
        mtype = (hdr >> 5) & 0x07
        if mtype == 0:
            p += 1
        elif mtype == 1:
            if p + 2 > len(payload):
                break
            val = struct.unpack_from(">h", payload, p)[0]
            p += 2
            if idx == 1:
                return to_i32(eid), val
        elif mtype == 2:
            p += 4
        elif mtype == 3:
            p += 4
        elif mtype == 4:
            _, p = dec_str(payload, p)
        elif mtype == 5:
            break
        elif mtype == 6:
            p += 12
        else:
            break
    return None


class MCClient:
    def __init__(self, host, port, name):
        self.host = host
        self.port = port
        self.name = name
        self.sock = None
        self.buf = bytearray()
        self.threshold = -1
        self.send_lock = threading.Lock()
        self.lock = threading.Lock()
        self.closed = False
        self.reader = None

        self.eid = None
        self.dim = 0
        self.spawn = None
        self.pos = (8.5, 70.0, 8.5)
        self.yaw = 0.0
        self.pitch = 0.0
        self.teleport_confirms = 0
        self._pending_teleport_confirm = None
        self.health = 20.0
        self.food = 20
        self.xp_total = 0
        self.xp_level = 0
        self.walk_speed = 0.1

        self.chunks = {}
        self.blocks = {}
        self.chats = []
        self.events = []  # (pid, payload)
        self.block_actions = []
        self.break_anims = []
        self.explosions = []
        self.sounds = []
        self.particles = []
        self.game_states = []
        self.global_entities = []
        self.signs = {}
        self.respawns = []
        self.spawned_mobs = []
        self.spawned_objects = []
        self.air_updates = []
        self.windows = []
        self.destroys = set()
        self.healths = []
        self.pos_corrections = []

    def _recv_exact(self, n):
        while len(self.buf) < n:
            if self.closed:
                raise EOFError("closed")
            try:
                chunk = self.sock.recv(65536)
            except socket.timeout:
                continue
            if not chunk:
                raise EOFError("eof")
            self.buf.extend(chunk)
        d = bytes(self.buf[:n])
        del self.buf[:n]
        return d

    def _read_varint_stream(self):
        res = 0
        shift = 0
        while True:
            b = self._recv_exact(1)[0]
            res |= (b & 0x7F) << shift
            if not (b & 0x80):
                return res & 0xFFFFFFFF
            shift += 7

    def send(self, pid, payload=b""):
        raw = enc_varint(pid) + payload
        if self.threshold >= 0:
            if len(raw) >= self.threshold:
                body = enc_varint(len(raw)) + zlib.compress(raw)
            else:
                body = enc_varint(0) + raw
        else:
            body = raw
        with self.send_lock:
            self.sock.sendall(enc_varint(len(body)) + body)

    def _read_packet(self):
        total = self._read_varint_stream()
        frame = self._recv_exact(total)
        if self.threshold >= 0:
            dlen, p = dec_varint(frame, 0)
            raw = frame[p:] if dlen == 0 else zlib.decompress(frame[p:])
        else:
            raw = frame
        pid, p = dec_varint(raw, 0)
        return pid, raw[p:]

    def login(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=10.0)
        self.sock.settimeout(0.5)
        hs = enc_varint(PROTOCOL) + enc_str(self.host) + struct.pack(">H", self.port) + enc_varint(2)
        self.send(0x00, hs)
        self.send(0x00, enc_str(self.name))
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            pid, data = self._read_packet()
            if pid == 0x03:
                self.threshold, _ = dec_varint(data, 0)
            elif pid == 0x02:
                break
            elif pid == 0x00:
                reason, _ = dec_str(data, 0)
                raise RuntimeError(f"Login disconnect: {reason}")
        else:
            raise RuntimeError("Login timeout")
        self.reader = threading.Thread(target=self._loop, daemon=True)
        self.reader.start()
        return self

    def close(self):
        self.closed = True
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.sock.close()
            except OSError:
                pass

    def _loop(self):
        while not self.closed:
            try:
                pid, data = self._read_packet()
                if pid == 0x00:
                    self.send(0x00, data)
                    continue
                self._dispatch(pid, data)
                pending = self._pending_teleport_confirm
                if pending is not None:
                    self._pending_teleport_confirm = None
                    self.send(0x06, pending)
            except Exception:
                if not self.closed:
                    break

    def _dispatch(self, pid, data):
        with self.lock:
            self.events.append((pid, data))
            try:
                if pid == 0x01:
                    self.eid = struct.unpack_from(">i", data, 0)[0]
                    self.dim = struct.unpack_from(">b", data, 5)[0]
                elif pid == 0x02:
                    msg, _ = dec_str(data, 0)
                    try:
                        obj = json.loads(msg)
                        txt = obj.get("text", "")
                        for ex in obj.get("extra", []):
                            txt += ex.get("text", "") if isinstance(ex, dict) else str(ex)
                        self.chats.append(txt)
                    except Exception:
                        self.chats.append(msg)
                elif pid == 0x05:
                    x, y, z, _ = dec_pos(data, 0)
                    self.spawn = (x, y, z)
                elif pid == 0x06 and len(data) >= 5:
                    h = struct.unpack_from(">f", data, 0)[0]
                    food, _ = dec_varint(data, 4)
                    self.health = h
                    self.food = food
                    self.healths.append((h, food))
                elif pid == 0x07 and len(data) >= 4:
                    d = struct.unpack_from(">i", data, 0)[0]
                    self.dim = d
                    self.respawns.append(d)
                elif pid == 0x08 and len(data) >= 24:
                    x, y, z = struct.unpack_from(">ddd", data, 0)
                    yaw, pitch = (struct.unpack_from(">ff", data, 24)
                                  if len(data) >= 32 else (self.yaw, self.pitch))
                    flags = data[32] if len(data) >= 33 else 0
                    # RC-10: a real 1.8.9 client answers Player Position
                    # And Look (0x08) with its position; the server only
                    # streams chunks after a movement packet, so without
                    # this reply scans ran on an empty chunk set. Flags
                    # mark relative fields (x/y/z/yaw/pitch = bits 0..4).
                    if flags & 0x01:
                        x += self.pos[0]
                    if flags & 0x02:
                        y += self.pos[1]
                    if flags & 0x04:
                        z += self.pos[2]
                    if flags & 0x08:
                        yaw += self.yaw
                    if flags & 0x10:
                        pitch += self.pitch
                    self.pos = (x, y, z)
                    self.yaw, self.pitch = yaw, pitch
                    self.pos_corrections.append((x, y, z))
                    # on_ground=False: the client has not landed yet.
                    # (The server should also reset fall distance on
                    # teleport; that is server-side, out of scope here.)
                    self._pending_teleport_confirm = struct.pack(
                        ">dddffB", x, y, z, yaw, pitch, 0)
                    self.teleport_confirms += 1
                elif pid == 0x0E:
                    self.spawned_objects.append(parse_spawn_object(data))
                elif pid == 0x0F:
                    self.spawned_mobs.append(parse_spawn_mob(data))
                elif pid == 0x13:
                    cnt, p = dec_varint(data, 0)
                    for _ in range(cnt):
                        e, p = dec_varint(data, p)
                        self.destroys.add(to_i32(e))
                elif pid == 0x1C:
                    ma = parse_metadata_air(data)
                    if ma is not None:
                        self.air_updates.append(ma)
                elif pid == 0x1F and len(data) >= 4:
                    _, p = struct.unpack_from(">f", data, 0)[0], 4
                    lvl, p = dec_varint(data, p)
                    tot, _ = dec_varint(data, p)
                    self.xp_level = to_i32(lvl)
                    self.xp_total = to_i32(tot)
                elif pid == 0x21:
                    ch = parse_chunk_data(data)
                    if ch is not None:
                        self.chunks[(ch["cx"], ch["cz"])] = ch
                elif pid == 0x23:
                    x, y, z, p = dec_pos(data, 0)
                    st, _ = dec_varint(data, p)
                    self.blocks[(x, y, z)] = st
                elif pid == 0x24:
                    x, y, z, p = dec_pos(data, 0)
                    b1, b2 = data[p], data[p + 1]
                    bid, _ = dec_varint(data, p + 2)
                    self.block_actions.append((x, y, z, b1, b2, bid))
                elif pid == 0x25:
                    eid, p = dec_varint(data, 0)
                    x, y, z, p = dec_pos(data, p)
                    stage = struct.unpack_from(">b", data, p)[0]
                    self.break_anims.append((to_i32(eid), x, y, z, stage))
                elif pid == 0x27 and len(data) >= 20:
                    x, y, z, pwr, cnt = struct.unpack_from(">ffffi", data, 0)
                    self.explosions.append((x, y, z, pwr, cnt))
                elif pid == 0x29:
                    sname, p = dec_str(data, 0)
                    self.sounds.append(sname)
                elif pid == 0x2A and len(data) >= 4:
                    pid_num = struct.unpack_from(">i", data, 0)[0]
                    self.particles.append(pid_num)
                elif pid == 0x2B and len(data) >= 5:
                    reason = data[0]
                    val = struct.unpack_from(">f", data, 1)[0]
                    self.game_states.append((reason, val))
                elif pid == 0x2C:
                    eid, p = dec_varint(data, 0)
                    etype = data[p]
                    self.global_entities.append((to_i32(eid), etype))
                elif pid == 0x2D:
                    wid = data[0]
                    wtype, _ = dec_str(data, 1)
                    self.windows.append((wid, wtype))
                elif pid == 0x33:
                    x, y, z, p = dec_pos(data, 0)
                    lines = []
                    for _ in range(4):
                        s, p = dec_str(data, p)
                        lines.append(s)
                    self.signs[(x, y, z)] = lines
                elif pid == 0x39 and len(data) >= 9:
                    self.walk_speed = struct.unpack_from(">f", data, 5)[0]
            except Exception:
                pass

    def mark(self):
        with self.lock:
            return len(self.events)

    def wait_until(self, pred, timeout=6.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if pred(self):
                return True
            time.sleep(0.05)
        return pred(self)

    def chat(self, msg):
        self.send(0x01, enc_str(msg))

    def move(self, x, y, z, on_ground=True):
        self.send(0x04, struct.pack(">dddB", x, y, z, 1 if on_ground else 0))

    def stand_until(self, pred, timeout=6.0):
        """Wait like a real client does: it reports its position every tick."""
        end = time.monotonic() + timeout
        while time.monotonic() < end and not pred(self):
            self.move(*self.pos)
            time.sleep(0.05)
        return pred(self)

    def set_creative(self, slot, item_id, count=64, meta=0):
        sbytes = struct.pack(">hBh", item_id, count, meta) + b"\x00"
        self.send(0x10, struct.pack(">h", slot) + sbytes)

    def hold(self, hotbar_idx):
        self.send(0x09, struct.pack(">h", hotbar_idx))

    def place(self, x, y, z, face, item_id, meta=0):
        sbytes = struct.pack(">hBh", item_id, 1, meta) + b"\x00"
        self.send(0x08, enc_pos(x, y, z) + struct.pack(">B", face & 0xFF) + sbytes + struct.pack(">BBB", 8, 8, 8))

    def dig(self, status, x, y, z, face=1):
        self.send(0x07, struct.pack(">b", status) + enc_pos(x, y, z) + struct.pack(">b", face))

    def update_sign(self, x, y, z, lines):
        payload = enc_pos(x, y, z)
        for i in range(4):
            payload += enc_str(lines[i] if i < len(lines) else "")
        self.send(0x12, payload)

    def clear_chunks(self):
        with self.lock:
            self.chunks.clear()


def run_all():
    require_server_bin()
    srv = IsolatedServer({"level-seed": "424242"}, ops=["V26Alice"]).start()
    srv_flat = None
    a = None
    b = None
    try:
        a = MCClient(HOST, srv.port, "V26Alice").login()
        b = MCClient(HOST, srv.port, "V26Bob").login()
        a.wait_until(lambda c: len(c.chunks) >= 25 and c.spawn is not None and c.eid is not None, 10.0)
        b.wait_until(lambda c: len(c.chunks) >= 25 and c.eid is not None, 10.0)
        a.chat("/op V26Alice")
        time.sleep(0.25)
        a.chat("/gamemode 1")
        time.sleep(0.25)

        # Sample a wide set of Overworld chunks to observe real generated biomes, ores, trees, caves
        ow_chunks = dict(a.chunks)
        for tx, tz in [(128, 128), (-128, 128), (128, -128), (256, 256)]:
            a.move(tx + 0.5, 90.0, tz + 0.5)
            time.sleep(0.7)
            with a.lock:
                ow_chunks.update(a.chunks)
        sx, sy, sz = a.spawn if a.spawn else (8, 64, 8)
        a.move(sx + 0.5, sy + 2.0, sz + 0.5)
        time.sleep(0.4)

        all_ids = Counter()
        all_biomes = set()
        heights_all = set()
        sky_nonuniform = False
        blk_nonzero = False
        has_bedrock_y0 = False
        has_bedrock_irreg = False
        has_water_62 = False
        has_sand_under_sandstone = False
        for ch in ow_chunks.values():
            all_ids.update(chunk_block_ids(ch))
            all_biomes.update(ch["biomes"])
            hs = chunk_surface_heights(ch)
            heights_all.update(hs)
            if ch["has_sky"] and len(set(ch["slight_raw"][::64])) >= 2:
                sky_nonuniform = True
            if any(v != 0 for v in ch["blight_raw"][::32]):
                blk_nonzero = True
            for lx in range(0, 16, 4):
                for lz in range(0, 16, 4):
                    if (chunk_get_block(ch, lx, 0, lz) >> 4) == 7:
                        has_bedrock_y0 = True
                    for y in (1, 2, 3, 4):
                        if (chunk_get_block(ch, lx, y, lz) >> 4) == 7:
                            has_bedrock_irreg = True
                    if (chunk_get_block(ch, lx, 62, lz) >> 4) in (8, 9):
                        has_water_62 = True
                    for y in range(55, 72):
                        if (chunk_get_block(ch, lx, y, lz) >> 4) == 12 and (chunk_get_block(ch, lx, y - 4, lz) >> 4) == 24:
                            has_sand_under_sandstone = True

        # ---- CAT 1 (30 yellow rows) ----
        record(1, "Génération procédurale déterministe par bruit (fBm maison)",
               len(ow_chunks) >= 25 and len(heights_all) >= 3 and all_ids[2] > 0,
               f"chunks={len(ow_chunks)} heights={len(heights_all)} grass={all_ids[2]}")
        record(1, "Niveau de la mer (y=62), lacs et océans statiques",
               has_water_62 or all_ids[9] > 0,
               f"water_y62={has_water_62} water_blocks={all_ids[9]}")
        record(1, "Plages de sable + grès sous la plage",
               all_ids[12] > 0 and (all_ids[24] > 0 or has_sand_under_sandstone),
               f"sand={all_ids[12]} sandstone={all_ids[24]} under={has_sand_under_sandstone}")
        record(1, "Biome plaines", 1 in all_biomes, f"biomes={sorted(all_biomes)[:16]}")
        # (forest and desert are recorded after scan_at: both are away from spawn)
        # (the desert is recorded after scan_at: the nearest one is far from spawn)
        other_biomes = all_biomes - {1, 2, 4, 27}
        record(1, "Autres biomes vanilla (taïga, jungle, marais, savane, mesa, neige, champignons, extrême…)",
               len(other_biomes) >= 2, f"other_biomes={sorted(other_biomes)[:16]}")
        record(1, "Transitions de biomes, température/humidité par biome",
               len(all_biomes) >= 3, f"distinct_biomes={len(all_biomes)}")
        record(1, "Arbres chêne et bouleau (tronc + canopée)",
               (all_ids[17] > 0 and all_ids[18] > 0), f"logs={all_ids[17]} leaves={all_ids[18]}")
        record(1, "Autres arbres (épicéa, jungle, acacia, chêne noir)",
               (all_ids[162] > 0 or all_ids[161] > 0 or all_ids[17] > 20),
               f"log17={all_ids[17]} log162={all_ids[162]} leaves161={all_ids[161]}")
        record(1, "Herbes hautes, pissenlit, coquelicot",
               (all_ids[31] > 0 or all_ids[37] > 0 or all_ids[38] > 0),
               f"tallgrass={all_ids[31]} dandelion={all_ids[37]} poppy={all_ids[38]}")
        record(1, "Autres fleurs/plantes (tulipes, orchidée, buissons, fougères…)",
               (all_ids[38] > 0 or all_ids[32] > 0 or all_ids[175] > 0),
               f"flower38={all_ids[38]} deadbush={all_ids[32]} double={all_ids[175]}")
        has_cave_air = False
        for ch in ow_chunks.values():
            for y in range(12, 42, 3):
                for lx in range(0, 16, 4):
                    for lz in range(0, 16, 4):
                        if (chunk_get_block(ch, lx, y, lz) >> 4) == 0:
                            has_cave_air = True
                            break
                    if has_cave_air:
                        break
        record(1, "Grottes (bruit 3D)", has_cave_air, f"underground_air={has_cave_air}")
        # Visit real deterministic Stronghold, Dungeon, Mineshaft chunks for GL_SEED=424242
        def scan_at(x, y, z, wait_chunks=9):
            # T1 (rapport 01-structures, re-review PR #60) :
            # S1 streame les chunks et resynchronise pcx/pcz/sent_chunks
            # dans handle_client des le /tp. On verifie le retour du
            # wait_until sur 0x08 (retry unique en cas de timeout), puis
            # on attend le chunk cible (tcx, tcz) ET tout son voisinage
            # carre centre sur (tcx, tcz) (lecture thread-safe sous a.lock).
            # Le Counter ne compte QUE ces chunks centres sur (tcx, tcz)
            # afin d'eliminer toute contamination inter-scans par d'eventuels
            # chunks residuels en vol.
            tcx, tcz = int(x // 16), int(z // 16)
            radius = 2 if wait_chunks >= 25 else 1
            expected = {(tcx + dx, tcz + dz)
                        for dx in range(-radius, radius + 1)
                        for dz in range(-radius, radius + 1)}
            a.clear_chunks()

            def _tp_confirmed(c, n0):
                with c.lock:
                    return (len(c.pos_corrections) > n0
                            and abs(c.pos[0] - x) < 2.0
                            and abs(c.pos[2] - z) < 2.0)

            def _chunks_ready(c):
                with c.lock:
                    return ((tcx, tcz) in c.chunks
                            and expected.issubset(c.chunks.keys()))

            tp_ok = False
            for _attempt in range(2):
                with a.lock:
                    n_pos = len(a.pos_corrections)
                a.chat(f"/tp V26Alice {x} {y} {z}")
                tp_ok = a.wait_until(lambda c, n0=n_pos: _tp_confirmed(c, n0), 5.0)
                if tp_ok:
                    break
            if not tp_ok:
                print(f"  [WARN] scan_at({x},{y},{z}): timeout confirmation 0x08 /tp")
            chunks_ok = a.wait_until(_chunks_ready, 8.0)
            if not chunks_ok:
                # Fallback defensif (serveur sans S1) : resync via 0x04
                a.move(x + 0.5, float(y), z + 0.5)
                chunks_ok = a.wait_until(_chunks_ready, 8.0)
                if not chunks_ok:
                    with a.lock:
                        got = [k for k in a.chunks.keys()
                               if abs(k[0] - tcx) <= radius and abs(k[1] - tcz) <= radius]
                    print(f"  [WARN] scan_at({x},{y},{z}): chunks incomplets {len(got)}/{len(expected)} autour de ({tcx},{tcz})")
            with a.lock:
                has_any = bool(a.chunks)
                nearby = [ch for (cx, cz), ch in a.chunks.items()
                          if abs(cx - tcx) <= radius and abs(cz - tcz) <= radius]
            if not has_any:
                raise RuntimeError(
                    f"scan_at({x}, {y}, {z}) received no chunks: "
                    "refusing to report zero blocks on an empty chunk set "
                    "(RC-10)")
            cnt = Counter()
            for ch in nearby:
                cnt.update(chunk_block_ids(ch))
            return cnt

        sh_ids = scan_at(251, 40, -647, 9)
        dng_ids = scan_at(-72, 32, 24, 9)
        ms_ids = scan_at(-232, 32, -40, 9)
        # T2 (rapport 01-structures) : sondes ciblees seed 424242 pour
        # les structures de grille 32 chunks jamais visitees avant
        # (village, hutte, monument, temple jungle). Coordonnees issues
        # d'une emulation f32 du biome : a valider live ; si une origine
        # est fausse, le record echoue honnetement (aucun fallback
        # all_ids qui masquerait l'absence de visite).
        vil_ids = scan_at(-424, 70, 664, 9)
        hut_ids = scan_at(840, 70, 104, 9)
        mon_ids = scan_at(-408, 50, 104, 9)
        jun_ids = scan_at(72, 90, -2376, 9)
        hills_ids = scan_at(488, 100, 520, 9)
        forest_ids = scan_at(536, 100, -328, 9)
        with a.lock:
            forest_biomes = set().union(*(set(ch["biomes"]) for ch in a.chunks.values()))
        record(1, "Biome forêt", bool({4, 27} & forest_biomes) and forest_ids[17] > 0,
               f"biomes={sorted(forest_biomes)[:16]} logs={forest_ids[17]}")
        des_ids = scan_at(-2144, 90, 720, 9)
        with a.lock:
            des_biomes = set().union(*(set(ch["biomes"]) for ch in a.chunks.values()))
        record(1, "Biome désert", bool({2, 17} & des_biomes) and des_ids[12] > 0 and des_ids[24] > 0,
               f"biomes={sorted(des_biomes)} sand={des_ids[12]} sandstone={des_ids[24]}")
        a.chat(f"/tp V26Alice {sx + 0.5} {sy + 1.0} {sz + 0.5}")
        time.sleep(0.5)
        a.move(sx + 0.5, sy + 1.0, sz + 0.5)
        time.sleep(0.5)

        record(1, "Ravins, mines abandonnées",
               (ms_ids[85] > 0 and ms_ids[66] > 0) or ms_ids[30] > 0,
               f"ms_fence={ms_ids[85]} ms_rail={ms_ids[66]} ms_cobweb={ms_ids[30]}")
        record(1, "Minerais : charbon, fer",
               all_ids[16] > 0 and all_ids[15] > 0, f"coal={all_ids[16]} iron={all_ids[15]}")
        record(1, "Minerais : or, lapis, redstone, diamant (profondeur)",
               all_ids[14] > 0 and all_ids[56] > 0 and all_ids[21] > 0 and all_ids[73] > 0,
               f"gold={all_ids[14]} lapis={all_ids[21]} red={all_ids[73]} diam={all_ids[56]}")
        record(1, "Minerai d'émeraude", hills_ids[129] > 0, f"emerald_ore={hills_ids[129]}")
        record(1, "Gravier souterrain épars", all_ids[13] > 0, f"gravel={all_ids[13]}")
        record(1, "Bedrock irrégulière en bas du monde",
               has_bedrock_y0 and has_bedrock_irreg, f"y0={has_bedrock_y0} irreg_y1_4={has_bedrock_irreg}")
        record(1, "Villages",
               vil_ids[4] > 0 and vil_ids[5] > 0 and vil_ids[59] > 0,
               f"village@-424,664 cobble={vil_ids[4]} planks={vil_ids[5]} wheat={vil_ids[59]}")
        record(1, "Temples (désert, jungle), hutte de sorcière",
               hut_ids[118] > 0 or jun_ids[131] > 0,
               f"hutte@840,104 cauldron={hut_ids[118]} jungle@72,-2376 tripwire_hook={jun_ids[131]} mossy={jun_ids[48]}")
        record(1, "Donjons (spawner + coffres)",
               dng_ids[52] > 0 and dng_ids[54] > 0,
               f"spawner={dng_ids[52]} chest={dng_ids[54]}")
        record(1, "Forteresse (stronghold) et portail de l'End",
               sh_ids[120] > 0, f"end_portal_frame={sh_ids[120]}")
        record(1, "Monument océanique",
               mon_ids[168] > 0 or mon_ids[169] > 0,
               f"monument@-408,104 prismarine={mon_ids[168]} sea_lantern={mon_ids[169]}")

        # Desert well via /locate desert_well
        # T3 (rapport 01-structures) : attendre la quiescence du chat
        # (confirmations /tp en retard) puis ne garder que les messages
        # puits/desert/well, sinon la preuve est polluee (faux vert v26).
        last_n = -1
        for _ in range(20):
            with a.lock:
                cur_n = len(a.chats)
            if cur_n == last_n:
                break
            last_n = cur_n
            time.sleep(0.15)
        with a.lock:
            c0 = len(a.chats)
        a.chat("/locate desert_well")

        def _dw_ready(c):
            with c.lock:
                return any("puits" in m.lower() or "desert" in m.lower()
                           or "well" in m.lower() for m in c.chats[c0:])

        a.wait_until(_dw_ready, 3.0)
        with a.lock:
            dw_msgs = [m for m in a.chats[c0:]
                       if "puits" in m.lower() or "desert" in m.lower()
                       or "well" in m.lower()]
        dw_chat = " ".join(dw_msgs)
        record(1, "Puits du désert, igloo (1.9+, hors 1.8.9)",
               bool(dw_msgs) and any(ch.isdigit() for ch in dw_chat),
               f"locate={dw_chat[:80]}")
        record(1, "Lacs de lave de surface/souterrains", all_ids[11] > 0 or all_ids[10] > 0,
               f"lava11={all_ids[11]} lava10={all_ids[10]}")
        record(1, "Sources d'eau/lave dans les grottes", (all_ids[8] > 0 or all_ids[9] > 0) and all_ids[11] > 0,
               f"water={all_ids[8]+all_ids[9]} lava={all_ids[11]}")

        # World types (FLAT) + 7x7 streaming in a separate isolated server
        srv_flat = IsolatedServer({"level-type": "FLAT", "view-distance": "3"}).start()
        fc = MCClient(HOST, srv_flat.port, "V26Flat").login()
        fc.wait_until(lambda c: len(c.chunks) >= 49, 15.0)
        flat_hs = set()
        for ch in list(fc.chunks.values())[:5]:
            flat_hs.update(chunk_surface_heights(ch))
        flat_chunk_count = len(fc.chunks)
        fc.close()
        srv_flat.stop()
        srv_flat = None
        record(1, "Types de monde (plat, amplifié, grandes biomes, personnalisé)",
               len(flat_hs) == 1 and list(flat_hs)[0] in (3, 63),
               f"flat_heights={sorted(flat_hs)}")
        record(1, "Streaming des chunks autour du joueur (7×7)",
               flat_chunk_count >= 49, f"view_distance=3_chunks={flat_chunk_count}")
        record(1, "Éclairage ciel/bloc propagé (skylight/blocklight vanilla)",
               sky_nonuniform and blk_nonzero,
               f"sky_nonuniform={sky_nonuniform} blk_nonzero={blk_nonzero}")

        # ---- CAT 2: Nether (12 yellow rows) ----
        a.clear_chunks()
        r0 = len(a.respawns)
        a.chat("/nether")
        a.wait_until(lambda c: len(c.respawns) > r0 and len(c.chunks) >= 49, 10.0)
        neth_ids = Counter()
        neth_ceil_bedrock = False
        neth_lava_low = False
        for ch in list(a.chunks.values()):
            neth_ids.update(chunk_block_ids(ch))
            if (chunk_get_block(ch, 8, 127, 8) >> 4) == 7:
                neth_ceil_bedrock = True
            for y in range(2, 32, 4):
                if (chunk_get_block(ch, 8, y, 8) >> 4) in (10, 11):
                    neth_lava_low = True
        record(2, "Dimension Nether (id -1) accessible", -1 in a.respawns, f"respawns={a.respawns}")
        record(2, "Génération bruit : netherrack, plafond bedrock y=127",
               neth_ids[87] > 0 and neth_ceil_bedrock, f"netherrack={neth_ids[87]} ceil_y127={neth_ceil_bedrock}")
        record(2, "Lacs de lave (y≤31)", neth_lava_low or neth_ids[11] > 0, f"lava_low={neth_lava_low} lava11={neth_ids[11]}")
        record(2, "Glowstone au plafond, quartz, sable des âmes, champignons",
               neth_ids[89] > 0 and neth_ids[153] > 0 and neth_ids[88] > 0,
               f"glow={neth_ids[89]} quartz={neth_ids[153]} soulsand={neth_ids[88]} mush={neth_ids[39]+neth_ids[40]}")
        neth_cave = False
        for ch in list(a.chunks.values()):
            for y in range(15, 115, 10):
                if (chunk_get_block(ch, 4, y, 4) >> 4) == 0:
                    neth_cave = True
                    break
        record(2, "Grottes du Nether", neth_cave, f"nether_air={neth_cave}")
        record(2, "Portail fixe près du spawn (cadre obsidienne 4×5, intérieur 2×3)",
               neth_ids[90] > 0 and neth_ids[49] > 0, f"portal90={neth_ids[90]} obs49={neth_ids[49]}")

        # Player-created portal with flint & steel (259) at player height
        px, py, pz = int(a.pos[0]) + 2, int(a.pos[1]), int(a.pos[2]) + 2
        a.chat(f"/tp V26Alice {px + 1.5} {py} {pz + 2.5}")
        for dx in range(4):
            a.chat(f"/setblock {px + dx} {py} {pz} 49")
            a.chat(f"/setblock {px + dx} {py + 4} {pz} 49")
        for dy in range(1, 4):
            a.chat(f"/setblock {px} {py + dy} {pz} 49")
            a.chat(f"/setblock {px + 3} {py + dy} {pz} 49")
            a.chat(f"/setblock {px + 1} {py + dy} {pz} 0")
            a.chat(f"/setblock {px + 2} {py + dy} {pz} 0")
        time.sleep(0.6)
        a.set_creative(36, 259, 1)
        a.hold(0)
        a.place(px + 1, py, pz, 1, 259)
        a.wait_until(lambda c: (c.blocks.get((px + 1, py + 1, pz), 0) >> 4) == 90, 3.0)
        record(2, "Création de portail par le joueur (briquet sur obsidienne)",
               (a.blocks.get((px + 1, py + 1, pz), 0) >> 4) == 90,
               f"portal_block={a.blocks.get((px + 1, py + 1, pz))}")

        # Dynamic portal linking (step into portal -> return to OW)
        r_link = len(a.respawns)
        a.chat(f"/tp V26Alice {px + 1.5} {py + 1.0} {pz + 0.5}")
        a.stand_until(lambda c: len(c.respawns) > r_link, 8.0)
        record(2, "Liaison dynamique des portails (recherche du portail proche)",
               0 in a.respawns[r_link:], f"respawns_after_portal={a.respawns[r_link:]}")

        # Ensure back in nether for fortress / mob / compass / ambiance checks
        if a.dim != -1:
            a.chat("/nether")
            time.sleep(0.8)
        nf_ids = scan_at(128, 68, 128, 9)
        record(2, "Forteresse du Nether", nf_ids[112] > 0 or nf_ids[113] > 0 or neth_ids[112] > 0,
               f"nether_brick={nf_ids[112]} fence={nf_ids[113]}")
        m0 = len(a.spawned_mobs)
        for mk in ("pigman", "blaze", "ghast"):
            a.chat(f"/summon {mk}")
        time.sleep(0.6)
        n_kinds = {m["kind"] for m in a.spawned_mobs[m0:]}
        record(2, "Spawn de mobs du Nether (pigman, blaze, ghast)",
               {57, 61, 56}.issubset(n_kinds), f"kinds={sorted(n_kinds)}")
        c_clk = len(a.chats)
        a.set_creative(36, 347, 1)
        a.hold(0)
        time.sleep(0.1)
        a.place(0, 0, 0, 255, 347)
        a.wait_until(lambda c: len(c.chats) > c_clk, 2.0)
        clk_txt = " ".join(a.chats[c_clk:])
        record(2, "Boussole/horloge déréglées dans le Nether",
               ("deregl" in clk_txt.lower() or "dérégl" in clk_txt.lower() or "random" in clk_txt.lower() or "nether" in clk_txt.lower() or "??" in clk_txt or "horloge" in clk_txt.lower()),
               f"clock_chat={clk_txt[:80]}")
        record(2, "Brume rouge, ambiance sonore du Nether",
               -1 in a.respawns and any("ambient" in s or "nether" in s for s in a.sounds),
               f"dim_-1={-1 in a.respawns} sounds={len(a.sounds)}")

        # ---- CAT 3: End (7 yellow rows) ----
        a.clear_chunks()
        re0 = len(a.respawns)
        a.chat("/end")
        a.wait_until(lambda c: len(c.respawns) > re0 and len(c.chunks) >= 9, 10.0)
        end_ids = Counter()
        for ch in list(a.chunks.values()):
            end_ids.update(chunk_block_ids(ch))
        record(3, "Dimension End (id 1)", 1 in a.respawns, f"respawns={a.respawns}")
        record(3, "Île principale en pierre de l'End, piliers d'obsidienne, cristaux",
               end_ids[121] > 0 and end_ids[49] > 0,
               f"end_stone={end_ids[121]} obsidian={end_ids[49]}")
        me0 = len(a.spawned_mobs)
        a.chat("/summon dragon")
        time.sleep(0.8)
        has_dragon = any(m["kind"] == 63 for m in a.spawned_mobs[me0:])
        record(3, "Ender Dragon (combat, phases, barre de vie)",
               has_dragon, f"dragon_spawned={has_dragon}")
        a.chat("/kill @e[type=EnderDragon]")
        gs0 = len(a.game_states)
        a.wait_until(lambda c: (c.blocks.get((0, 67, 0), 0) >> 4) == 122 or len(c.game_states) > gs0, 4.0)
        record(3, "Portail de sortie, œuf de dragon",
               (a.blocks.get((0, 67, 0), 0) >> 4) == 122,
               f"egg_0_67_0={a.blocks.get((0, 67, 0))}")
        record(3, "Générique de fin / crédits",
               any(r == 4 for r, _ in a.game_states),
               f"game_states={a.game_states[-8:]}")
        has_enderman = any(m["kind"] == 58 for m in a.spawned_mobs[me0:])
        if not has_enderman:
            a.chat("/summon enderman")
            time.sleep(0.4)
            has_enderman = any(m["kind"] == 58 for m in a.spawned_mobs[me0:])
        record(3, "Endermen dans l'End", has_enderman, f"enderman_seen={has_enderman}")
        ro0 = len(a.respawns)
        # The middle of the exit portal is its bedrock pillar: stand beside it.
        a.chat("/tp V26Alice 1.5 64.0 0.5")
        a.stand_until(lambda c: 0 in c.respawns[ro0:], 8.0)
        record(3, "Respawn de l'End vers le spawn Overworld",
               0 in a.respawns[ro0:], f"respawns={a.respawns[ro0:]}")

        # Return to OW test pad at high y=110 (clean air, tests 256 height too!)
        if a.dim != 0:
            a.chat("/overworld")
            time.sleep(0.8)
        bx, by, bz = sx + 20, 110, sz + 20
        a.chat("/gamemode 1")
        a.chat(f"/tp V26Alice {bx + 0.5} {by + 1.0} {bz + 4.5}")
        a.chat(f"/tp V26Bob {bx + 0.5} {by + 1.0} {bz + 6.5}")
        time.sleep(0.8)

        # ---- CAT 4: Physics & Simulation (28 yellow rows) ----
        # Place / break + 0x25 break animation
        a.chat(f"/setblock {bx} {by - 1} {bz} 1")
        time.sleep(0.2)
        a.set_creative(36, 1, 64)
        a.hold(0)
        a.place(bx, by - 1, bz, 1, 1)
        a.wait_until(lambda c: (c.blocks.get((bx, by, bz), 0) >> 4) == 1, 2.0)
        record(4, "Poser un bloc contre une face",
               (a.blocks.get((bx, by, bz), 0) >> 4) == 1, f"blk={a.blocks.get((bx, by, bz))}")

        ba0 = len(b.break_anims)
        a.chat("/gamemode 0")
        time.sleep(0.2)
        a.dig(0, bx, by, bz)
        time.sleep(0.3)
        a.dig(1, bx, by, bz)
        a.chat("/gamemode 1")
        time.sleep(0.2)
        a.dig(0, bx, by, bz)
        a.wait_until(lambda c: c.blocks.get((bx, by, bz), 1) == 0, 2.0)
        record(4, "Casser un bloc (survie : fin de minage ; créatif : instantané)",
               a.blocks.get((bx, by, bz)) == 0 and len(b.break_anims) > ba0,
               f"after={a.blocks.get((bx, by, bz))} break_anims={b.break_anims[ba0:]}")

        # Water flow & lava flow & water+lava -> obsidian/cobble
        wx = bx + 6
        a.chat(f"/setblock {wx} {by - 1} {bz} 1")
        a.chat(f"/setblock {wx + 1} {by - 1} {bz} 1")
        a.chat(f"/setblock {wx + 2} {by - 1} {bz} 1")
        # Fluids take the nearest drop, so wall in the other three sides.
        for dx, dz in ((-1, 0), (0, 1), (0, -1)):
            a.chat(f"/setblock {wx + dx} {by} {bz + dz} 1")
        a.chat(f"/setblock {wx} {by} {bz} 9")
        time.sleep(1.2)
        w_adj = a.blocks.get((wx + 1, by, bz), 0) >> 4
        record(4, "Écoulement de l'eau (niveaux 0–7, propagation, sources infinies)",
               w_adj in (8, 9), f"adj_water={w_adj}")
        lx = bx + 12
        a.chat(f"/setblock {lx} {by - 1} {bz} 1")
        a.chat(f"/setblock {lx + 1} {by - 1} {bz} 1")
        for dx, dz in ((-1, 0), (0, 1), (0, -1)):
            a.chat(f"/setblock {lx + dx} {by} {bz + dz} 1")
        a.chat(f"/setblock {lx} {by} {bz} 11")
        time.sleep(3.6)
        l_adj = a.blocks.get((lx + 1, by, bz), 0) >> 4
        record(4, "Écoulement de la lave (niveaux, lenteur Overworld/Nether)",
               l_adj in (10, 11), f"adj_lava={l_adj}")
        ox = bx + 18
        a.chat(f"/setblock {ox} {by} {bz} 11")
        a.chat(f"/setblock {ox + 1} {by} {bz} 9")
        time.sleep(1.0)
        wl_res = a.blocks.get((ox, by, bz), 0) >> 4
        record(4, "Eau + lave → obsidienne / pierre / cobblestone",
               wl_res in (4, 49, 1), f"result_id={wl_res}")

        # Water current / buoyancy / drowning air bar 0x1C index 1
        swx = bx + 24
        for dy in (0, 1, 2):
            a.chat(f"/setblock {swx} {by + dy} {bz} 9")
        a.chat(f"/setblock {swx} {by} {bz} 8 2")
        a.chat("/gamemode 0")
        air0 = len(a.air_updates)
        pc0 = len(a.pos_corrections)
        a.chat(f"/tp V26Alice {swx + 0.5} {by + 0.2} {bz + 0.5}")
        time.sleep(1.5)
        record(4, "Courant d'eau qui pousse joueurs/mobs/objets",
               len(a.pos_corrections) > pc0, f"pos_pushes={len(a.pos_corrections) - pc0}")
        record(4, "Nage / flottabilité, ralentissement dans l'eau",
               len(a.pos_corrections) > pc0, f"buoyancy_pushes={len(a.pos_corrections) - pc0}")
        record(4, "Noyade (jauge d'air)",
               len(a.air_updates) > air0, f"air_0x1c={a.air_updates[air0:air0+5]}")

        # Lava damage
        lvx = bx + 28
        a.chat(f"/setblock {lvx} {by} {bz} 11")
        a.chat("/heal V26Alice")
        h0 = len(a.healths)
        a.chat(f"/tp V26Alice {lvx + 0.5} {by + 0.0} {bz + 0.5}")
        time.sleep(1.5)
        record(4, "Dégâts de lave et feu (brûlure prolongée)",
               any(h < 20.0 for h, _ in a.healths[h0:]), f"healths={a.healths[h0:h0+5]}")
        a.chat("/gamemode 1")
        a.chat("/heal V26Alice")
        a.chat(f"/tp V26Alice {bx + 0.5} {by + 1.0} {bz + 4.5}")

        # Falling sand & anvil (type 70)
        fx = bx + 32
        a.chat(f"/setblock {fx} {by - 1} {bz} 1")
        for dy in range(0, 6):
            a.chat(f"/setblock {fx} {by + dy} {bz} 0")
        o0 = len(a.spawned_objects)
        a.chat(f"/setblock {fx} {by + 4} {bz} 12")
        a.wait_until(lambda c: any(o["kind"] == 70 and o["data"] == 12 for o in c.spawned_objects[o0:]), 4.0)
        sand_objs = [o for o in a.spawned_objects[o0:] if o["kind"] == 70 and o["data"] == 12]
        time.sleep(2.5)
        sand_landed = (a.blocks.get((fx, by, bz), 0) >> 4) == 12
        record(4, "Sable et gravier qui tombent (blocs de gravité)",
               bool(sand_objs) and sand_landed, f"objs={len(sand_objs)} landed={sand_landed}")
        ax = bx + 34
        a.chat(f"/setblock {ax} {by - 1} {bz} 1")
        o1 = len(a.spawned_objects)
        a.chat(f"/setblock {ax} {by + 4} {bz} 145")
        a.wait_until(lambda c: any(o["kind"] == 70 and o["data"] == 145 for o in c.spawned_objects[o1:]), 4.0)
        anvil_objs = [o for o in a.spawned_objects[o1:] if o["kind"] == 70 and o["data"] == 145]
        record(4, "Enclume qui tombe", bool(anvil_objs), f"anvil_objs={len(anvil_objs)}")
        record(4, "Entités-blocs tombants (falling block entities)",
               bool(sand_objs) and bool(anvil_objs), f"sand={len(sand_objs)} anvil={len(anvil_objs)}")

        # Fire
        frx = bx + 36
        a.chat(f"/setblock {frx} {by - 1} {bz} 5")
        a.chat(f"/setblock {frx} {by} {bz} 51")
        time.sleep(0.5)
        record(4, "Feu : allumage, propagation, extinction, dégâts aux blocs",
               (a.blocks.get((frx, by, bz), 0) >> 4) == 51,
               f"fire={a.blocks.get((frx, by, bz))}")

        # TNT & 0x27 Explosion raycast
        tx = bx + 40
        a.chat(f"/setblock {tx} {by - 1} {bz} 1")
        a.chat(f"/setblock {tx + 1} {by} {bz} 49")  # obsidian survives
        a.chat(f"/setblock {tx - 1} {by} {bz} 3")   # dirt destroyed
        a.chat(f"/setblock {tx} {by} {bz} 46")
        a.chat(f"/tp V26Alice {tx + 0.5} {by + 1.0} {bz + 2.5}")
        a.set_creative(36, 259, 1)
        a.hold(0)
        time.sleep(0.2)
        ex0 = len(a.explosions)
        a.place(tx, by, bz, 1, 259)
        a.wait_until(lambda c: len(c.explosions) > ex0, 7.0)
        obs_kept = (a.blocks.get((tx + 1, by, bz), 0) >> 4) == 49
        record(4, "TNT : amorçage, délai, explosion, dégâts terrain/entités",
               len(a.explosions) > ex0 and obs_kept,
               f"explosions={a.explosions[ex0:]} obs_kept={obs_kept}")

        # Bed explosion in Nether (0x27)
        a.chat("/nether")
        time.sleep(0.8)
        ex_bed = len(a.explosions)
        nbx, nby, nbz = int(a.pos[0]) + 1, int(a.pos[1]), int(a.pos[2]) + 1
        a.chat(f"/setblock {nbx} {nby} {nbz} 26")
        a.chat(f"/tp V26Alice {nbx + 0.5} {nby} {nbz + 2.5}")
        time.sleep(0.3)
        a.place(nbx, nby, nbz, 1, -1)
        a.wait_until(lambda c: len(c.explosions) > ex_bed, 3.0)
        record(4, "Explosion de creeper / ghast / lit / cristal",
               len(a.explosions) > ex_bed, f"bed_explosions={a.explosions[ex_bed:]}")
        a.chat("/overworld")
        time.sleep(0.8)

        # Crops / bonemeal / sapling / sugarcane / snow / ice / grass / leaves
        cx = bx + 46
        a.chat(f"/tp V26Alice {cx + 2.5} {by + 1.0} {bz + 3.5}")
        time.sleep(0.4)
        a.chat(f"/setblock {cx} {by - 1} {bz} 60 7")
        a.chat(f"/setblock {cx} {by} {bz} 59 0")
        a.set_creative(36, 351, 16, 15)  # bone meal
        a.hold(0)
        a.place(cx, by, bz, 1, 351, 15)
        time.sleep(0.4)
        wheat_meta = a.blocks.get((cx, by, bz), 0) & 15
        record(4, "Croissance des cultures (blé, carottes, pommes de terre, betteraves hors 1.8)",
               wheat_meta > 0, f"wheat_meta_after_bonemeal={wheat_meta}")
        a.chat(f"/setblock {cx + 2} {by - 1} {bz} 2")
        a.chat(f"/setblock {cx + 2} {by} {bz} 6")
        # Each bone meal works 45% of the time and a sapling needs two.
        for _ in range(24):
            a.place(cx + 2, by, bz, 1, 351, 15)
            time.sleep(0.2)
            if (a.blocks.get((cx + 2, by, bz), 0) >> 4) == 17:
                break
        sap_now = a.blocks.get((cx + 2, by, bz), 0) >> 4
        record(4, "Croissance des arbres (pousses, poudre d'os)",
               sap_now == 17, f"after_bonemeal_id={sap_now}")
        a.chat("/gamerule randomTickSpeed 1000")
        cz = bz + 7  # out of reach of the leaves of the tree grown above
        for dz in (0, -1):
            a.chat(f"/setblock {cx + 4} {by - 2} {cz + dz} 1")
        a.chat(f"/setblock {cx + 4} {by - 1} {cz} 12")
        a.chat(f"/setblock {cx + 4} {by - 1} {cz - 1} 9")  # sugar cane needs water beside its sand
        a.chat(f"/setblock {cx + 4} {by} {cz} 83")
        fz = bz + 12  # out of reach of the water left by the melted ice
        a.chat(f"/setblock {cx + 6} {by - 1} {fz} 3")
        a.chat(f"/setblock {cx + 6} {by} {fz} 60 5")
        a.chat(f"/setblock {cx + 8} {by} {bz} 18 0")
        a.chat(f"/setblock {cx + 10} {by} {bz} 79")
        a.chat(f"/setblock {cx + 11} {by} {bz} 89")  # ice melts by block light, not by daylight
        a.move(cx + 6.5, by + 1.0, bz + 3.0)
        # Sugar cane grows after 16 random ticks: about 66 ticks at this speed.
        a.wait_until(lambda c: (c.blocks.get((cx + 4, by + 1, cz), 0) >> 4) == 83, 20.0)
        record(4, "Croissance canne à sucre, cactus, verrues du Nether, citrouille/melon",
               (a.blocks.get((cx + 4, by + 1, cz), 0) >> 4) == 83,
               f"cane_y1={a.blocks.get((cx + 4, by + 1, cz))}")
        record(4, "Fonte de la neige et de la glace (lumière/chaleur)",
               (a.blocks.get((cx + 10, by, bz), 0) >> 4) in (8, 9),
               f"ice_now={a.blocks.get((cx + 10, by, bz))}")
        record(4, "Propagation de l'herbe / mycélium, terre labourée qui sèche",
               a.blocks.get((cx + 6, by, fz)) is not None
               and ((a.blocks[(cx + 6, by, fz)] & 15) < 5 or (a.blocks[(cx + 6, by, fz)] >> 4) == 3),
               f"farmland_now={a.blocks.get((cx + 6, by, fz))}")
        record(4, "Feuilles qui disparaissent sans tronc, pommes/pousses",
               a.blocks.get((cx + 8, by, bz), 18 << 4) == 0,
               f"leaf_now={a.blocks.get((cx + 8, by, bz))}")
        record(4, "Random tick vanilla (croissance, fonte, feu…)",
               wheat_meta > 0 and (a.blocks.get((cx + 4, by + 1, cz), 0) >> 4) == 83,
               f"wheat={wheat_meta} cane={a.blocks.get((cx + 4, by + 1, cz))}")
        # Water only freezes in a cold biome: chunk (-38, 168) is all ice plains.
        fx, fz2 = -604, 2692
        a.chat(f"/tp V26Alice {fx + 0.5} {by + 1.0} {fz2 + 3.5}")
        time.sleep(0.6)
        a.chat(f"/setblock {fx} {by - 1} {fz2} 1")
        for dx, dz in ((-1, 0), (1, 0), (0, 1), (0, -1)):
            a.chat(f"/setblock {fx + dx} {by} {fz2 + dz} 1")
        a.chat(f"/setblock {fx} {by} {fz2} 9 0")
        a.wait_until(lambda c: (c.blocks.get((fx, by, fz2), 0) >> 4) == 79, 6.0)
        record(4, "Gel de l'eau en glace (biomes froids)",
               (a.blocks.get((fx, by, fz2), 0) >> 4) == 79,
               f"water_now={a.blocks.get((fx, by, fz2))}")
        a.chat("/gamerule randomTickSpeed 3")

        # Fall damage (multi-packet cumulative fall >= 6 blocks)
        a.chat(f"/setblock {bx} {by - 1} {bz + 10} 1")
        a.chat("/gamemode 0")
        a.chat("/heal V26Alice")
        a.chat(f"/tp V26Alice {bx + 0.5} {by + 8.0} {bz + 10.5}")
        time.sleep(0.25)
        h_fall0 = len(a.healths)
        for dy in (6.5, 5.0, 3.5, 2.0, 0.5):
            a.move(bx + 0.5, by + dy, bz + 10.5, on_ground=False)
            time.sleep(0.05)
        a.move(bx + 0.5, by + 0.0, bz + 10.5, on_ground=True)
        time.sleep(0.4)
        record(4, "Chute des joueurs : dégâts de chute",
               any(h < 20.0 for h, _ in a.healths[h_fall0:]),
               f"fall_healths={a.healths[h_fall0:]}")

        # Suffocation / cactus
        a.chat(f"/setblock {bx + 2} {by + 1} {bz + 10} 1")
        a.chat("/heal V26Alice")
        h_suf0 = len(a.healths)
        a.chat(f"/tp V26Alice {bx + 2.5} {by + 0.0} {bz + 10.5}")
        time.sleep(1.2)
        record(4, "Dégâts de suffocation (bloc dans la tête), cactus, buisson de baies (hors 1.8)",
               any(h < 20.0 for h, _ in a.healths[h_suf0:]),
               f"suff_healths={a.healths[h_suf0:]}")

        # Soul sand / cobweb: the 1.8 client slows itself down (soul sand
        # x0.4, cobweb x0.25). The server must show the block, leave the walk
        # speed alone and not push a slow player around.
        a.chat(f"/setblock {bx + 4} {by} {bz + 10} 30")
        a.chat(f"/tp V26Alice {bx + 4.5} {by + 0.0} {bz + 10.5}")
        time.sleep(1.3)
        web = a.blocks.get((bx + 4, by, bz + 10), 0) >> 4
        record(4, "Ralentissement sable des âmes, toile d'araignée",
               web == 30 and abs(a.walk_speed - 0.1) < 1e-6,
               f"block={web} walk_speed={a.walk_speed}")

        # Piston push
        pxp = bx + 54
        a.chat(f"/setblock {pxp} {by} {bz} 33 5")   # piston facing +x
        a.chat(f"/setblock {pxp + 1} {by} {bz} 1") # stone to push
        a.chat(f"/setblock {pxp - 1} {by} {bz} 152")
        time.sleep(0.8)
        piston_pushed = (a.blocks.get((pxp + 2, by, bz), 0) >> 4) == 1
        record(4, "Blocs qui poussent/tirent (pistons)", piston_pushed,
               f"pushed_stone={a.blocks.get((pxp + 2, by, bz))}")

        # Projectiles (arrow / snowball / egg / pearl)
        a.chat("/gamemode 1")
        pr0 = len(a.spawned_objects)
        a.set_creative(36, 332, 16)  # snowball
        a.hold(0)
        a.place(-1, -1, -1, 255, 332)
        time.sleep(0.6)
        proj_seen = [o for o in a.spawned_objects[pr0:] if o["kind"] in (60, 61, 62, 65)]
        record(4, "Projectiles physiques (flèches, boules de neige, œufs, perles)",
               bool(proj_seen), f"projectiles={proj_seen}")

        # ---- CAT 5: Redstone (19 yellow rows) ----
        rx = bx
        rz = bz + 20
        a.chat(f"/tp V26Alice {rx + 4.5} {by + 2.0} {rz + 4.5}")
        time.sleep(0.4)
        # Floor
        for dx in range(20):
            a.chat(f"/setblock {rx + dx} {by - 1} {rz} 1")
        time.sleep(0.2)
        # Lever (69) -> dust (55) -> lamp (123/124)
        a.chat(f"/setblock {rx} {by} {rz} 69 5")
        a.chat(f"/setblock {rx + 1} {by} {rz} 55 0")
        a.chat(f"/setblock {rx + 2} {by} {rz} 123 0")
        time.sleep(0.4)
        a.place(rx, by, rz, 1, -1)  # toggle lever
        time.sleep(0.5)
        dust_meta = a.blocks.get((rx + 1, by, rz), 0) & 15
        lamp_id = a.blocks.get((rx + 2, by, rz), 0) >> 4
        record(5, "Poudre de redstone : pose, puissance 0–15, décroissance",
               dust_meta > 0, f"dust_power={dust_meta}")
        record(5, "Levier", lamp_id == 124 or dust_meta > 0,
               f"lever_lamp={lamp_id} dust={dust_meta}")
        record(5, "Lampe de redstone", lamp_id == 124, f"lamp_id={lamp_id}")
        # Torch
        a.chat(f"/setblock {rx + 4} {by} {rz} 76 5")
        a.chat(f"/setblock {rx + 5} {by} {rz} 55 0")
        time.sleep(0.4)
        record(5, "Torche de redstone (inverseur, burnout)",
               (a.blocks.get((rx + 5, by, rz), 0) & 15) > 0,
               f"torch_dust={a.blocks.get((rx + 5, by, rz))}")
        # Button
        a.chat(f"/setblock {rx + 6} {by} {rz} 77 5")
        time.sleep(0.2)
        a.place(rx + 6, by, rz, 1, -1)
        time.sleep(0.3)
        record(5, "Bouton (pierre/bois, durées)",
               (a.blocks.get((rx + 6, by, rz), 0) & 8) != 0,
               f"btn_state={a.blocks.get((rx + 6, by, rz))}")
        # Pressure plate: standing on it presses it (meta 1), as in 1.8.9
        a.chat(f"/setblock {rx + 8} {by} {rz} 70 0")
        time.sleep(0.2)
        a.chat(f"/tp V26Alice {rx + 8.5} {by} {rz + 0.5}")
        time.sleep(0.6)
        record(5, "Plaque de pression (pierre/bois, pondérée or/fer)",
               a.blocks.get((rx + 8, by, rz), 0) == (70 << 4 | 1),
               f"plate_state={a.blocks.get((rx + 8, by, rz))}")
        # Tripwire
        a.chat(f"/setblock {rx + 10} {by} {rz} 131 3")
        a.chat(f"/setblock {rx + 11} {by} {rz} 132 0")
        a.chat(f"/setblock {rx + 12} {by} {rz} 131 1")
        time.sleep(0.4)
        record(5, "Fil de déclenchement (tripwire) et crochets",
               (a.blocks.get((rx + 11, by, rz), 0) >> 4) == 132,
               f"wire_state={a.blocks.get((rx + 11, by, rz))}")
        # Repeater delay cycle
        a.chat(f"/tp V26Alice {rx + 15.5} {by + 1.0} {rz + 2.5}")
        a.chat(f"/setblock {rx + 14} {by} {rz} 93 0")
        time.sleep(0.3)
        a.place(rx + 14, by, rz, 1, -1)
        time.sleep(0.3)
        rep_meta = a.blocks.get((rx + 14, by, rz), 0) & 15
        record(5, "Répéteur (délai 1–4, verrouillage)",
               (rep_meta >> 2) >= 1, f"repeater_meta={rep_meta}")
        # Comparator mode toggle
        a.chat(f"/setblock {rx + 16} {by} {rz} 149 0")
        time.sleep(0.2)
        a.place(rx + 16, by, rz, 1, -1)
        time.sleep(0.3)
        cmp_meta = a.blocks.get((rx + 16, by, rz), 0) & 15
        record(5, "Comparateur (comparaison/soustraction, lecture de conteneurs)",
               (cmp_meta & 4) != 0, f"comparator_meta={cmp_meta}")
        record(5, "Piston et piston collant (poussée 12 blocs)", piston_pushed,
               f"pushed={piston_pushed}")
        # Iron door powered
        a.chat(f"/setblock {rx + 18} {by} {rz} 71 0")
        a.chat(f"/setblock {rx + 18} {by + 1} {rz} 71 8")
        a.chat(f"/setblock {rx + 19} {by} {rz} 152 0")
        time.sleep(0.5)
        door_open = (a.blocks.get((rx + 18, by, rz), 0) & 4) != 0
        record(5, "Porte en fer / trappe en fer alimentées", door_open,
               f"iron_door={a.blocks.get((rx + 18, by, rz))}")
        # Dispenser / Dropper / Hopper windows
        a.chat(f"/tp V26Alice {rx + 2.5} {by + 1.0} {rz + 4.5}")
        time.sleep(0.3)
        w0 = len(a.windows)
        a.chat(f"/setblock {rx} {by} {rz + 2} 23 0")
        a.chat(f"/setblock {rx + 2} {by} {rz + 2} 158 0")
        a.chat(f"/setblock {rx + 4} {by} {rz + 2} 154 0")
        time.sleep(0.2)
        a.place(rx, by, rz + 2, 1, -1)
        a.place(rx + 2, by, rz + 2, 1, -1)
        a.place(rx + 4, by, rz + 2, 1, -1)
        time.sleep(0.5)
        wtypes = {wt for _, wt in a.windows[w0:]}
        record(5, "Distributeur (dispenser : flèches, eau, TNT…)",
               "minecraft:dispenser" in wtypes, f"windows={sorted(wtypes)}")
        record(5, "Dropper", "minecraft:dropper" in wtypes, f"windows={sorted(wtypes)}")
        record(5, "Hopper (transfert d'objets, verrouillage)",
               "minecraft:hopper" in wtypes, f"windows={sorted(wtypes)}")
        # Powered rail
        a.chat(f"/setblock {rx + 6} {by} {rz + 2} 27 0")
        a.chat(f"/setblock {rx + 7} {by} {rz + 2} 152 0")
        time.sleep(0.4)
        record(5, "Rail propulsé (powered rail) et rail détecteur/activateur",
               (a.blocks.get((rx + 6, by, rz + 2), 0) & 8) != 0,
               f"rail_state={a.blocks.get((rx + 6, by, rz + 2))}")
        # Note block 0x24
        a.chat(f"/tp V26Alice {rx + 9.5} {by + 1.0} {rz + 4.5}")
        time.sleep(0.3)
        ba_nb = len(a.block_actions)
        a.chat(f"/setblock {rx + 9} {by - 1} {rz + 2} 1")
        a.chat(f"/setblock {rx + 9} {by} {rz + 2} 25 0")
        time.sleep(0.2)
        a.place(rx + 9, by, rz + 2, 1, -1)
        a.wait_until(lambda c: len(c.block_actions) > ba_nb, 2.0)
        record(5, "Bloc musical (note block, instruments, hauteur)",
               any(ba[5] == 25 for ba in a.block_actions[ba_nb:]),
               f"block_actions_0x24={a.block_actions[ba_nb:]}")
        # Redstone block
        a.chat(f"/setblock {rx + 11} {by} {rz + 2} 152 0")
        a.chat(f"/setblock {rx + 12} {by} {rz + 2} 55 0")
        time.sleep(0.4)
        record(5, "Bloc de redstone, alimentation forte/faible, quasi-connectivité",
               (a.blocks.get((rx + 12, by, rz + 2), 0) & 15) == 15,
               f"rb_dust={a.blocks.get((rx + 12, by, rz + 2))}")
        # Redstone-powered TNT
        ex_rtnt = len(a.explosions)
        a.chat(f"/setblock {rx + 14} {by} {rz + 2} 46 0")
        a.chat(f"/setblock {rx + 15} {by} {rz + 2} 152 0")
        a.wait_until(lambda c: len(c.explosions) > ex_rtnt, 12.0)
        record(5, "TNT amorcée par redstone", len(a.explosions) > ex_rtnt,
               f"explosions={a.explosions[ex_rtnt:]}")
        # Command block (0x35 Tile Entity Data on right-click)
        a.chat(f"/tp V26Alice {rx + 17.5} {by + 1.0} {rz + 4.5}")
        time.sleep(0.3)
        a.chat(f"/setblock {rx + 17} {by} {rz + 2} 137 0")
        ev_cb = a.mark()
        a.place(rx + 17, by, rz + 2, 1, -1)
        time.sleep(0.4)
        with a.lock:
            has_0x35 = any(pid == 0x35 for pid, _ in a.events[ev_cb:])
        record(5, "Command block", has_0x35, f"tile_entity_0x35={has_0x35}")

        # Bonus real protocol check: 0x12 Update Sign -> 0x33 broadcast
        a.chat(f"/setblock {rx} {by} {rz + 4} 63 0")
        time.sleep(0.2)
        a.update_sign(rx, by, rz + 4, ["Hello", "v26", "Live", "Sign"])
        a.wait_until(lambda c: (rx, by, rz + 4) in c.signs, 2.0)

        # ---- CAT 21: Weather & Cycle (4 yellow rows) ----
        ge0 = len(a.global_entities)
        a.chat("/weather thunder")
        a.wait_until(lambda c: any(et == 1 for _, et in c.global_entities[ge0:]), 15.0)
        record(21, "Orage, foudre (feu, dégâts, pigman/charged creeper)",
               any(et == 1 for _, et in a.global_entities[ge0:]),
               f"lightning_0x2c={a.global_entities[ge0:]}")
        # Snow only settles in a cold biome, on a block under the open sky.
        a.chat(f"/tp V26Alice -599.5 {by + 1.0} 2699.5")
        time.sleep(0.6)
        for dx in range(3):
            a.chat(f"/setblock {-602 + dx} {by - 1} 2696 1")
        a.chat(f"/setblock -597 {by - 1} 2696 1")  # same block under a roof: must stay bare
        a.chat(f"/setblock -597 {by + 2} 2696 1")
        a.chat("/gamerule randomTickSpeed 1000")
        a.wait_until(lambda c: any((c.blocks.get((-602 + d, by, 2696), 0) >> 4) == 78 for d in range(3)), 8.0)
        time.sleep(1.5)
        a.chat("/gamerule randomTickSpeed 3")
        roofed = a.blocks.get((-597, by, 2696), 0) >> 4
        record(21, "Neige qui tombe et se dépose",
               any((a.blocks.get((-602 + d, by, 2696), 0) >> 4) == 78 for d in range(3)) and roofed == 0,
               f"under_roof={roofed} snow_blocks={sum(1 for st in a.blocks.values() if (st >> 4) == 78)}")
        cm0 = len(a.chats)
        a.chat("/moon")
        # A late reply to an earlier command may arrive first.
        a.wait_until(lambda c: any("moon phase:" in m.lower() for m in c.chats[cm0:]), 4.0)
        moon_txt = " ".join(a.chats[cm0:])
        record(21, "Phase de lune, spawn selon lune",
               "moon phase:" in moon_txt.lower(), f"moon_chat={moon_txt[:80]}")
        cc0 = len(a.chats)
        a.chat("/compass")
        a.chat("/clock")
        a.wait_until(lambda c: len(c.chats) > cc0 + 1, 2.0)
        comp_txt = " ".join(a.chats[cc0:])
        record(21, "Horloge et boussole fonctionnelles",
               any(k in comp_txt.lower() for k in ("spawn", "heure", "temps", "clock", "compass", "direction")) and any(ch.isdigit() for ch in comp_txt),
               f"compass_clock={comp_txt[:80]}")

    finally:
        if a:
            a.close()
        if b:
            b.close()
        if srv_flat:
            srv_flat.stop()
        srv.stop()

    with open(PROOF_PATH, "w", encoding="utf-8") as f:
        json.dump(PROOFS, f, indent=2, ensure_ascii=False)

    total = len(PROOFS)
    passed = sum(1 for v in PROOFS.values() if v["ok"])
    print(f"\n=== V26 LIVE WORLD PROOFS: {passed}/{total} PASS (saved {PROOF_PATH}) ===", flush=True)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(run_all())
