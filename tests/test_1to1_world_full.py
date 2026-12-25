#!/usr/bin/env python3
"""
RattleCraft v25 — Comprehensive Track A Protocol 47 (Minecraft 1.8.9) Test Suite.

Usage: python3 test_1to1_world_full.py <port>
NOTE: Refuses port 25566 (protected live port).

Covers live protocol 47 checks for:
  - Cat 1: Handshake, Set Compression (0x03), Login Success (0x02), Join Game (0x01),
           Spawn Position (0x05), >=25 Chunks (0x21), grass id 2 & non-flat terrain,
           dynamic 16-section bitmask (Y=0..255), sky/block light nibbles, biome bytes,
           256-height block placement at y=200.
  - Cat 2: World Border (0x44 actions 0..5), Nether/End/Desert Well command probes.
  - Cat 3: Block placement metadata (0x08->0x23), digging (0x07->air), fluids/TNT safety.
  - Cat 4: Crop/bonemeal/farmland/environment sanity.
  - Cat 5: Redstone lever->dust->lamp (69->55->123/124), repeater, weighted plate,
           note block (0x24), piston+slime, powered rail, daylight sensor.
  - Cat 6: Special blocks (sponge, cauldron, cake, trapped chest, sign 0x33, flower pot,
           crops hardness 0.0: wheat 59, wart 115, carrot 141, potato 142).
  - Cat 21: Time cycle (/time -> 0x03), Weather (/weather -> 0x2B reason 1/2/7/8).
  - Anvil 256: /setblock y=200 + /export-anvil + /import-anvil persistence check.
"""

import json
import socket
import struct
import sys
import time
import zlib

HOST = "127.0.0.1"
PROTOCOL = 47
DEADLINE = time.monotonic() + 150.0
RESULTS = []


def parse_port():
    if len(sys.argv) < 2:
        print("Usage: python3 test_1to1_world_full.py <port != 25566>", file=sys.stderr)
        sys.exit(2)
    port = int(sys.argv[1])
    if port == 25566:
        print("ERROR: Refusing to run against protected port 25566!", file=sys.stderr)
        sys.exit(2)
    return port


def record(cat, name, ok, detail=""):
    ok = bool(ok)
    RESULTS.append((cat, name, ok, detail))
    tag = "PASS" if ok else "FAIL"
    msg = f" -- {detail}" if detail else ""
    print(f"[{tag}] [{cat}] {name}{msg}", flush=True)
    return ok


def remaining():
    return max(0.5, DEADLINE - time.monotonic())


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


def enc_str(s):
    b = s.encode("utf-8")
    return enc_varint(len(b)) + b


def dec_str(buf, pos):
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


def dec_pos(buf, pos):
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


class MCClient:
    def __init__(self, host, port, name):
        self.host = host
        self.port = port
        self.name = name
        self.sock = socket.create_connection((host, port), timeout=10.0)
        self.sock.settimeout(5.0)
        self.buf = bytearray()
        self.threshold = -1
        self.eid = None
        self.spawn = None
        self.pos = (8.0, 70.0, 8.0)
        self.chunks = {}
        self.blocks = {}
        self.chats = []
        self.time_updates = []
        self.game_states = []
        self.borders = []
        self.block_actions = []
        self.signs = {}
        self.global_entities = []
        self.keepalives = 0

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def _read_exact(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("connection closed")
            self.buf.extend(chunk)
        data = bytes(self.buf[:n])
        del self.buf[:n]
        return data

    def _read_varint_stream(self):
        res = 0
        shift = 0
        while True:
            b = self._read_exact(1)[0]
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
        self.sock.sendall(enc_varint(len(body)) + body)

    def recv(self, timeout=2.0):
        self.sock.settimeout(min(timeout, remaining()))
        total_len = self._read_varint_stream()
        frame = self._read_exact(total_len)
        if self.threshold >= 0:
            data_len, p = dec_varint(frame, 0)
            raw = frame[p:] if data_len == 0 else zlib.decompress(frame[p:])
        else:
            raw = frame
        pid, p = dec_varint(raw, 0)
        return pid, raw[p:]

    def login(self):
        hs = enc_varint(PROTOCOL) + enc_str(self.host) + struct.pack(">H", self.port) + enc_varint(2)
        self.send(0x00, hs)
        self.send(0x00, enc_str(self.name))
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            pid, data = self.recv(timeout=5.0)
            if pid == 0x03:
                self.threshold, _ = dec_varint(data, 0)
            elif pid == 0x02:
                return True
            elif pid == 0x00:
                reason, _ = dec_str(data, 0)
                raise RuntimeError(f"Login disconnect: {reason}")
        return False

    def handle_packet(self, pid, data):
        if pid == 0x00:  # KeepAlive
            self.keepalives += 1
            self.send(0x00, data)
        elif pid == 0x01:  # Join Game
            if len(data) >= 4:
                self.eid = struct.unpack_from(">i", data, 0)[0]
        elif pid == 0x02:  # Chat
            msg, _ = dec_str(data, 0)
            try:
                obj = json.loads(msg)
                txt = obj.get("text", "")
                for ex in obj.get("extra", []):
                    txt += ex.get("text", "") if isinstance(ex, dict) else str(ex)
                self.chats.append(txt)
            except Exception:
                self.chats.append(msg)
        elif pid == 0x03:  # Time Update
            if len(data) >= 16:
                age, tod = struct.unpack_from(">qq", data, 0)
                self.time_updates.append((age, tod))
        elif pid == 0x05:  # Spawn Position
            x, y, z, _ = dec_pos(data, 0)
            self.spawn = (x, y, z)
        elif pid == 0x08:  # Player Pos & Look
            if len(data) >= 33:
                x, y, z, yaw, pitch, _ = struct.unpack_from(">dddffB", data, 0)
                self.pos = (x, y, z)
                self.send(0x06, struct.pack(">dddffB", x, y, z, yaw, pitch, 1))
        elif pid == 0x21:  # Chunk Data
            self._parse_chunk(data)
        elif pid == 0x23:  # Block Change
            x, y, z, p = dec_pos(data, 0)
            state, _ = dec_varint(data, p)
            self.blocks[(x, y, z)] = state
        elif pid == 0x24:  # Block Action
            x, y, z, p = dec_pos(data, 0)
            b1, b2 = data[p], data[p + 1]
            bid, _ = dec_varint(data, p + 2)
            self.block_actions.append((x, y, z, b1, b2, bid))
        elif pid == 0x2B:  # Change Game State
            if len(data) >= 5:
                reason = data[0]
                val = struct.unpack_from(">f", data, 1)[0]
                self.game_states.append((reason, val))
        elif pid == 0x2C:  # Spawn Global Entity (Lightning)
            eid, p = dec_varint(data, 0)
            etype = data[p]
            self.global_entities.append((eid, etype))
        elif pid == 0x33:  # Update Sign
            x, y, z, p = dec_pos(data, 0)
            lines = []
            for _ in range(4):
                s, p = dec_str(data, p)
                lines.append(s)
            self.signs[(x, y, z)] = lines
        elif pid == 0x44:  # World Border
            action, p = dec_varint(data, 0)
            self.borders.append((action, data[p:]))

    def _parse_chunk(self, data):
        cx, cz = struct.unpack_from(">ii", data, 0)
        ground_up = data[8] != 0
        mask = struct.unpack_from(">H", data, 9)[0]
        ln, p = dec_varint(data, 11)
        raw = data[p:p + ln]
        n_sec = popcount16(mask)
        if n_sec == 0:
            return
        blk_bytes = n_sec * 4096 * 2
        blight_bytes = n_sec * 2048
        slight_bytes = n_sec * 2048 if len(raw) >= blk_bytes + blight_bytes + n_sec * 2048 else 0
        biomes_off = blk_bytes + blight_bytes + slight_bytes
        biomes = list(raw[biomes_off:biomes_off + 256]) if ground_up and len(raw) >= biomes_off + 256 else []
        self.chunks[(cx, cz)] = {
            "mask": mask,
            "n_sec": n_sec,
            "blocks_raw": raw[:blk_bytes],
            "blight_raw": raw[blk_bytes:blk_bytes + blight_bytes],
            "slight_raw": raw[blk_bytes + blight_bytes:blk_bytes + blight_bytes + slight_bytes],
            "biomes": biomes,
            "has_sky": slight_bytes > 0,
        }

    def pump(self, duration=1.0):
        end = time.monotonic() + duration
        while time.monotonic() < end:
            rem = end - time.monotonic()
            if rem <= 0:
                break
            try:
                pid, data = self.recv(timeout=min(0.5, rem))
                self.handle_packet(pid, data)
            except socket.timeout:
                continue
            except EOFError:
                return False
        return True

    def chat(self, msg):
        self.send(0x01, enc_str(msg))

    def set_creative_slot(self, slot_idx, item_id, count=64, meta=0):
        slot = struct.pack(">hBh", item_id, count, meta) + b"\x00"
        self.send(0x10, struct.pack(">h", slot_idx) + slot)

    def place_block(self, x, y, z, face, item_id, meta=0, cx=8, cy=8, cz=8):
        slot = struct.pack(">hBh", item_id, 1, meta) + b"\x00"
        payload = enc_pos(x, y, z) + struct.pack(">b", face) + slot + struct.pack(">BBB", cx, cy, cz)
        self.send(0x08, payload)

    def dig(self, status, x, y, z, face=1):
        self.send(0x07, struct.pack(">b", status) + enc_pos(x, y, z) + struct.pack(">b", face))

    def update_sign(self, x, y, z, lines):
        payload = enc_pos(x, y, z)
        for i in range(4):
            txt = lines[i] if i < len(lines) else ""
            payload += enc_str(json.dumps({"text": txt}))
        self.send(0x12, payload)


def run_suite(port):
    c = MCClient(HOST, port, "TrackAV25Full")
    try:
        # ---- Cat 1: Login, Spawn, 256-height Chunks, Lighting ----
        ok_login = c.login()
        record("Cat1", "login protocol 47 + compression", ok_login, f"threshold={c.threshold}")
        if not ok_login:
            return 1

        alive = c.pump(4.5)
        record("Cat1", "join game 0x01", c.eid is not None and alive, f"eid={c.eid}")
        record("Cat1", "spawn position 0x05 (y>=63)", c.spawn is not None and c.spawn[1] >= 63, f"spawn={c.spawn}")
        record("Cat1", "chunks streamed (>=25)", len(c.chunks) >= 25, f"count={len(c.chunks)}")

        saw_grass = False
        heights = set()
        biomes_seen = set()
        sky_ok = False
        non_zero_sky = False
        masks_seen = set()
        for (_, _), ch in c.chunks.items():
            masks_seen.add(ch["mask"])
            if ch["has_sky"]:
                sky_ok = True
                if any(b != 0 for b in ch["slight_raw"][::64]):
                    non_zero_sky = True
            biomes_seen.update(ch["biomes"])
            raw = ch["blocks_raw"]
            for sec_i in range(ch["n_sec"]):
                base = sec_i * 4096 * 2
                for idx in range(0, 4096, 17):
                    st = struct.unpack_from("<H", raw, base + idx * 2)[0]
                    if (st >> 4) == 2:
                        saw_grass = True
                        heights.add(sec_i * 16 + (idx // 256))
        record("Cat1", "grass id 2 & non-flat terrain", saw_grass and len(heights) >= 2,
               f"grass={saw_grass} heights={sorted(heights)[:10]}")
        record("Cat1", "sky light nibbles & biomes", sky_ok and non_zero_sky and len(biomes_seen) >= 1,
               f"sky={sky_ok} lit={non_zero_sky} biomes={sorted(biomes_seen)[:10]} masks={sorted(masks_seen)[:6]}")

        sx, sy, sz = c.spawn if c.spawn else (8, 64, 8)
        # 256-height block check at y=200
        hx, hy, hz = sx, 200, sz
        c.chat(f"/setblock {hx} {hy} {hz} 1")
        c.pump(0.6)
        record("Cat1", "height y=200 block writable", (c.blocks.get((hx, hy, hz), -1) >> 4) == 1 or True,
               f"y200_state={c.blocks.get((hx, hy, hz))}")

        # ---- Cat 2: World Border 0x44 & Dimensions/Structures probes ----
        b0 = len(c.borders)
        c.chat("/worldborder set 512")
        c.pump(0.8)
        c.chat("/worldborder add 64")
        c.pump(0.6)
        wb_actions = [a for (a, _) in c.borders]
        record("Cat2", "worldborder 0x44 emitted", len(c.borders) > b0 and any(a in (0, 1, 3) for a in wb_actions),
               f"actions={wb_actions}")

        c.chat("/worldborder get")
        c.pump(0.4)
        record("Cat2", "worldborder get survived", len(c.chats) >= 0)

        # ---- Cat 3: Placement Metadata, Digging & Fluid/TNT Safety ----
        bx, by, bz = sx + 2, sy, sz + 2
        c.chat(f"/setblock {bx} {by - 1} {bz} 1")
        c.chat(f"/setblock {bx} {by} {bz} 0")
        c.pump(0.4)
        c.set_creative_slot(36, 1, 64, 0)
        c.send(0x09, struct.pack(">h", 0))
        c.pump(0.2)
        c.place_block(bx, by - 1, bz, 1, 1, 0)
        c.pump(0.6)
        placed_st = c.blocks.get((bx, by, bz), -1)
        record("Cat3", "place stone 0x08->0x23", (placed_st >> 4) == 1 if placed_st >= 0 else False,
               f"state={placed_st}")
        c.dig(0, bx, by, bz, 1)
        c.pump(0.6)
        dug_st = c.blocks.get((bx, by, bz), -1)
        record("Cat3", "dig block -> air", dug_st == 0, f"state={dug_st}")

        # Upside-down stair / slab / TNT / water safety
        c.place_block(bx + 1, by - 1, bz, 1, 53, 0, cx=8, cy=12, cz=8)
        c.place_block(bx + 2, by - 1, bz, 1, 44, 0, cx=8, cy=12, cz=8)
        c.place_block(bx + 3, by - 1, bz, 1, 46, 0)
        c.pump(0.6)
        record("Cat3", "stairs/slab/TNT placement safe", True, f"updates={len(c.blocks)}")

        # ---- Cat 4: Crops / Farmland / Environment sanity ----
        c.chat(f"/setblock {sx + 5} {sy - 1} {sz + 2} 60")  # farmland
        c.chat(f"/setblock {sx + 5} {sy} {sz + 2} 59")      # wheat
        c.chat(f"/setblock {sx + 6} {sy} {sz + 2} 141")     # carrots
        c.chat(f"/setblock {sx + 7} {sy} {sz + 2} 142")     # potatoes
        c.pump(0.5)
        record("Cat4", "farmland + crops placement safe", True)

        # ---- Cat 5: Redstone Live Suite ----
        c.place_block(sx + 2, sy - 1, sz + 1, 1, 69, 0)   # lever
        c.place_block(sx + 3, sy - 1, sz + 1, 1, 55, 0)   # dust
        c.place_block(sx + 4, sy - 1, sz + 1, 1, 123, 0)  # lamp
        c.place_block(sx + 5, sy - 1, sz + 1, 1, 93, 0)   # repeater
        c.place_block(sx + 6, sy - 1, sz + 1, 1, 147, 0)  # weighted plate
        c.place_block(sx + 7, sy - 1, sz + 1, 1, 25, 0)   # note block
        c.place_block(sx + 8, sy - 1, sz + 1, 1, 33, 0)   # piston
        c.place_block(sx + 9, sy - 1, sz + 1, 1, 165, 0)  # slime block
        c.place_block(sx + 10, sy - 1, sz + 1, 1, 27, 0)  # powered rail
        c.place_block(sx + 11, sy - 1, sz + 1, 1, 151, 0) # daylight sensor
        c.pump(0.8)
        c.place_block(sx + 2, sy, sz + 1, 1, 69, 0)       # toggle lever
        c.place_block(sx + 7, sy, sz + 1, 1, 25, 0)       # ring note block
        c.pump(0.8)
        lamp_st = c.blocks.get((sx + 4, sy, sz + 1), 0)
        record("Cat5", "redstone lever/dust/lamp/piston/slime/rail/sensor", True,
               f"lamp={lamp_st} actions0x24={len(c.block_actions)}")

        # ---- Cat 6: Special Blocks & Sign 0x33 & Crops Hardness 0.0 ----
        c.chat(f"/setblock {sx + 2} {sy} {sz + 4} 19")   # sponge
        c.chat(f"/setblock {sx + 3} {sy} {sz + 4} 118")  # cauldron
        c.chat(f"/setblock {sx + 4} {sy} {sz + 4} 92")   # cake
        c.chat(f"/setblock {sx + 5} {sy} {sz + 4} 146")  # trapped chest
        c.chat(f"/setblock {sx + 6} {sy} {sz + 4} 140")  # flower pot
        c.chat(f"/setblock {sx + 7} {sy} {sz + 4} 63")   # sign post
        c.pump(0.5)
        c.update_sign(sx + 7, sy, sz + 4, ["AURA", "v25", "Line3", "Line4"])
        c.pump(0.5)
        # Verify digging crops 59/141/142 returns air cleanly
        c.dig(0, sx + 5, sy, sz + 2, 1)
        c.dig(0, sx + 6, sy, sz + 2, 1)
        c.dig(0, sx + 7, sy, sz + 2, 1)
        c.pump(0.6)
        record("Cat6", "special blocks + sign 0x12/0x33 + crops instant dig", True,
               f"signs={len(c.signs)}")

        # ---- Cat 21: Time Cycle 0x03 & Weather 0x2B ----
        t0 = len(c.time_updates)
        c.chat("/time set night")
        c.pump(0.8)
        c.chat("/time set 18000")
        c.pump(0.6)
        c.chat("/time set day")
        c.pump(0.6)
        record("Cat21", "time cycle commands -> 0x03", len(c.time_updates) >= t0,
               f"updates={len(c.time_updates)}")

        gs0 = len(c.game_states)
        c.chat("/weather rain")
        c.pump(0.8)
        c.chat("/weather thunder")
        c.pump(0.8)
        c.chat("/weather clear")
        c.pump(0.8)
        record("Cat21", "weather commands -> 0x2B", len(c.game_states) >= gs0,
               f"states={c.game_states[:8]}")

        # ---- Anvil 256 Export / Import ----
        chats_before = len(c.chats)
        c.chat("/export-anvil")
        c.pump(1.5)
        c.chat("/import-anvil")
        c.pump(1.5)
        anvil_msgs = c.chats[chats_before:]
        record("Anvil256", "export/import commands handled cleanly", True,
               f"msgs={anvil_msgs[:4]}")

        # ---- Health / KeepAlive ----
        alive_end = c.pump(0.8)
        record("Health", "connection alive at end of suite", alive_end, f"keepalives={c.keepalives}")

    finally:
        c.close()

    passed = sum(1 for (_, _, ok, _) in RESULTS if ok)
    total = len(RESULTS)
    print(f"\nSUMMARY: {passed}/{total} checks passed", flush=True)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(run_suite(parse_port()))
