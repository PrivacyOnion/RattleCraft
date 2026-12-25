#!/usr/bin/env python3
"""RC-33 (#36): Deterministic malformed-packet fuzzer + regression suite.

Stdlib only. Launches an isolated RattleCraft server in a temporary working
directory on an ephemeral port (!= 25566), keeps a Bystander client connected
throughout the entire run (answering KeepAlives and periodically sending
movement + `/list` and verifying responses), runs permanent crash regressions
(F-1, F-2, 6-byte VarInt, etc.), and then sends `--count` deterministic mutated
packets across Handshake, Login, Compression, and all Play 0x00..0x19 packets.
"""

from __future__ import annotations

import argparse
import os
import random
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib


PROTOCOL_VERSION = 47
COMPRESSION_THRESHOLD = 256


# ---------------------------------------------------------------------------
# Wire helpers (Minecraft 1.8.9 protocol 47)
# ---------------------------------------------------------------------------

def enc_varint(val: int) -> bytes:
    val &= 0xFFFFFFFF
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if val:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def dec_varint_from_sock(sock: socket.socket) -> int:
    val = 0
    shift = 0
    for i in range(5):
        raw = recv_exact(sock, 1)
        b = raw[0]
        if i == 4 and (b & 0xF0) != 0:
            raise ValueError("VarInt overflow")
        val |= (b & 0x7F) << shift
        if (b & 0x80) == 0:
            return val
        shift += 7
    raise ValueError("VarInt too long")


def dec_varint_bytes(buf: bytes, pos: int = 0) -> tuple[int, int]:
    val = 0
    shift = 0
    for i in range(5):
        if pos >= len(buf):
            raise ValueError("Truncated VarInt")
        b = buf[pos]
        pos += 1
        if i == 4 and (b & 0xF0) != 0:
            raise ValueError("VarInt overflow")
        val |= (b & 0x7F) << shift
        if (b & 0x80) == 0:
            return val, pos
        shift += 7
    raise ValueError("VarInt too long")


def recv_exact(sock: socket.socket, n: int) -> bytes:
    out = bytearray()
    while len(out) < n:
        chunk = sock.recv(n - len(out))
        if not chunk:
            raise EOFError("Connection closed")
        out.extend(chunk)
    return bytes(out)


def enc_str(s: str) -> bytes:
    b = s.encode("utf-8", errors="surrogatepass")
    return enc_varint(len(b)) + b


def dec_str(buf: bytes, pos: int) -> tuple[str, int]:
    ln, pos = dec_varint_bytes(buf, pos)
    if pos + ln > len(buf):
        raise ValueError("Truncated string")
    return buf[pos:pos + ln].decode("utf-8", errors="replace"), pos + ln


def enc_pos(x: int, y: int, z: int) -> bytes:
    v = ((x & 0x3FFFFFF) << 38) | ((y & 0xFFF) << 26) | (z & 0x3FFFFFF)
    return struct.pack(">q", v if v < (1 << 63) else v - (1 << 64))


def frame_raw(body: bytes) -> bytes:
    return enc_varint(len(body)) + body


def frame_pkt(pkt_id: int, payload: bytes, compressed: bool, force_compress: bool = False) -> bytes:
    body = enc_varint(pkt_id) + payload
    if not compressed:
        return frame_raw(body)
    if force_compress or len(body) >= COMPRESSION_THRESHOLD:
        comp = zlib.compress(body)
        inner = enc_varint(len(body)) + comp
    else:
        inner = enc_varint(0) + body
    return enc_varint(len(inner)) + inner


def read_pkt(sock: socket.socket, compressed: bool) -> tuple[int, bytes]:
    length = dec_varint_from_sock(sock)
    if length == 0 or length > 4 * 1024 * 1024:
        raise ValueError(f"Bad packet length: {length}")
    raw = recv_exact(sock, length)
    if compressed:
        data_len, pos = dec_varint_bytes(raw, 0)
        rest = raw[pos:]
        body = zlib.decompress(rest) if data_len != 0 else rest
    else:
        body = raw
    pkt_id, pos = dec_varint_bytes(body, 0)
    return pkt_id, body[pos:]


def connect_play(host: str, port: int, name: str, timeout: float = 5.0) -> tuple[socket.socket, tuple[float, float, float]]:
    sock = socket.create_connection((host, port), timeout=timeout)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.settimeout(timeout)
    hs = enc_varint(PROTOCOL_VERSION) + enc_str(host) + struct.pack(">H", port) + enc_varint(2)
    sock.sendall(frame_pkt(0x00, hs, compressed=False))
    sock.sendall(frame_pkt(0x00, enc_str(name), compressed=False))

    compressed = False
    while True:
        pid, payload = read_pkt(sock, compressed)
        if pid == 0x03:
            compressed = True
        elif pid == 0x02:
            break
        elif pid == 0x00:
            raise RuntimeError(f"Login disconnect for {name}: {payload!r}")

    pos_xyz = (8.5, 65.0, 8.5)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pid, payload = read_pkt(sock, True)
        if pid == 0x00:
            ka_id, _ = dec_varint_bytes(payload, 0)
            sock.sendall(frame_pkt(0x00, enc_varint(ka_id), True))
        elif pid == 0x08 and len(payload) >= 32:
            x, y, z, yaw, pitch = struct.unpack(">dddff", payload[:32])
            pos_xyz = (x, y, z)
            # Confirm initial teleport with 0x06
            sock.sendall(frame_pkt(0x06, struct.pack(">dddffB", x, y, z, yaw, pitch, 1), True))
            break
    return sock, pos_xyz


# ---------------------------------------------------------------------------
# Server lifecycle
# ---------------------------------------------------------------------------

def pick_ephemeral_port() -> int:
    for _ in range(32):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
            if port != 25566:
                return port
    raise RuntimeError("Could not pick ephemeral port != 25566")


def resolve_binary() -> str:
    env_bin = os.environ.get("RATTLECRAFT_BIN")
    if env_bin:
        if not os.path.isfile(env_bin):
            raise FileNotFoundError(f"RATTLECRAFT_BIN not found: {env_bin}")
        return env_bin
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        os.path.join(repo_root, "target", "release", "aura-rattle"),
        os.path.join(repo_root, "target", "release", "aura_rattle"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    raise FileNotFoundError(
        "No RattleCraft binary found. Set RATTLECRAFT_BIN or build target/release/aura-rattle / aura_rattle."
    )


def wait_for_port(host: str, port: int, proc: subprocess.Popen, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"Server exited early with code {proc.returncode}")
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.05)
    raise TimeoutError(f"Server did not listen on {host}:{port} within {timeout}s")


# ---------------------------------------------------------------------------
# Bystander keep-alive + periodic health check thread
# ---------------------------------------------------------------------------

class Bystander:
    def __init__(self, host: str, port: int, name: str = "Bystander") -> None:
        self.host = host
        self.port = port
        self.name = name
        self.sock, self.pos = connect_play(host, port, name, timeout=5.0)
        self.sock.settimeout(0.25)
        self.stop_evt = threading.Event()
        self.error: str | None = None
        self.list_ok_count = 0
        self.chat_events = threading.Event()
        self._lock = threading.Lock()
        self._last_chat_time = 0.0
        self._last_check_time = 0.0
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._x, self._y, self._z = self.pos

    def start(self) -> None:
        self._thread.start()

    def _send(self, pkt_id: int, payload: bytes) -> None:
        with self._lock:
            self.sock.sendall(frame_pkt(pkt_id, payload, True))

    def _loop(self) -> None:
        tick = 0
        while not self.stop_evt.is_set():
            try:
                now = time.monotonic()
                if now - self._last_check_time >= 0.8:
                    self._last_check_time = now
                    tick += 1
                    dx = 0.05 if (tick % 2 == 0) else -0.05
                    self._x += dx
                    self._send(0x04, struct.pack(">dddB", self._x, self._y, self._z, 1))
                    self._send(0x01, enc_str("/list"))

                try:
                    pid, payload = read_pkt(self.sock, True)
                except socket.timeout:
                    continue

                if pid == 0x00:
                    ka_id, _ = dec_varint_bytes(payload, 0)
                    self._send(0x00, enc_varint(ka_id))
                elif pid == 0x02:
                    self._last_chat_time = time.monotonic()
                    self.list_ok_count += 1
                    self.chat_events.set()
                elif pid == 0x08 and len(payload) >= 32:
                    x, y, z, yaw, pitch = struct.unpack(">dddff", payload[:32])
                    self._x, self._y, self._z = x, y, z
                    self._send(0x06, struct.pack(">dddffB", x, y, z, yaw, pitch, 1))
                elif pid == 0x40:
                    self.error = f"Bystander kicked: {payload!r}"
                    return
            except Exception as e:
                if not self.stop_evt.is_set():
                    self.error = f"Bystander error: {type(e).__name__}: {e}"
                return

    def ping_check(self, timeout: float = 5.0) -> None:
        if self.error:
            raise RuntimeError(self.error)
        self.chat_events.clear()
        self._send(0x01, enc_str("/list"))
        if not self.chat_events.wait(timeout=timeout):
            raise RuntimeError(self.error or f"Bystander did not receive /list chat response within {timeout}s")
        if self.error:
            raise RuntimeError(self.error)

    def close(self) -> None:
        self.stop_evt.set()
        try:
            self.sock.close()
        except OSError:
            pass
        self._thread.join(timeout=2.0)


# ---------------------------------------------------------------------------
# NBT & payload builders
# ---------------------------------------------------------------------------

def nbt_str(s: str) -> bytes:
    b = s.encode("utf-8", errors="ignore")
    return struct.pack(">H", len(b)) + b


def make_f2_slot_payload(slot_idx: int = 36) -> bytes:
    """F-2 regression: 0x10 Creative Inventory with NBT `ench` ByteArray ending in `02 00 03 AA BB`."""
    marker = bytes([0x02, 0x00, 0x03, 0xAA, 0xBB])
    nbt = (
        bytes([10, 0, 0])          # Root compound ""
        + bytes([7]) + nbt_str("ench")
        + struct.pack(">i", len(marker)) + marker
        + bytes([0])               # TAG_End
    )
    slot = struct.pack(">hBh", 276, 1, 0) + nbt  # diamond sword
    return struct.pack(">h", slot_idx) + slot


def make_deep_nbt(depth: int) -> bytes:
    buf = bytearray([10, 0, 0])
    for i in range(depth):
        buf.append(10)
        buf.extend(nbt_str(f"c{i}"))
    buf.extend(b"\x00" * (depth + 1))
    return bytes(buf)


def make_deep_nbt_list(depth: int) -> bytes:
    buf = bytearray([10, 0, 0])
    for i in range(depth):
        buf.append(9)
        buf.extend(nbt_str("l"))
        buf.append(10)
        buf.extend(struct.pack(">i", 1))
    buf.extend(b"\x00" * (depth + 1))
    return bytes(buf)


def make_malformed_nbt_samples() -> list[bytes]:
    return [
        make_deep_nbt(40),
        make_deep_nbt(70),
        make_deep_nbt_list(65),
        # Negative ByteArray length
        bytes([10, 0, 0, 7]) + nbt_str("a") + struct.pack(">i", -1) + bytes([0]),
        # Huge ByteArray length
        bytes([10, 0, 0, 7]) + nbt_str("a") + struct.pack(">i", 0x7FFFFFFF) + bytes([0]),
        # Negative List length
        bytes([10, 0, 0, 9]) + nbt_str("b") + bytes([10]) + struct.pack(">i", -5) + bytes([0]),
        # Huge List length
        bytes([10, 0, 0, 9]) + nbt_str("b") + bytes([1]) + struct.pack(">i", 200000) + bytes([0]),
        # Negative IntArray length
        bytes([10, 0, 0, 11]) + nbt_str("c") + struct.pack(">i", -10) + bytes([0]),
        # Huge IntArray length
        bytes([10, 0, 0, 11]) + nbt_str("c") + struct.pack(">i", 0x70000000) + bytes([0]),
        # Truncated string in root compound
        bytes([10, 0, 0, 8]) + struct.pack(">H", 500) + b"short",
        # Invalid tag type 99
        bytes([10, 0, 0, 99, 0, 0, 0]),
        # Truncated root header
        bytes([10, 0xFF]),
        # Root name_len huge
        bytes([10, 0xFF, 0xFF, 0x00]),
        # display.Name truncation pattern (ench_item_name check)
        bytes([10, 0, 0, 8]) + nbt_str("Name") + struct.pack(">H", 100) + b"x",
    ]


def make_deflate_empty_block_bomb(n_blocks: int = 70000) -> bytes:
    """Valid zlib wrapper around many empty stored DEFLATE blocks (btype=0, len=0)."""
    # One non-final empty stored block = 0x00 0x00 0x00 0xFF 0xFF
    block = bytes([0x00, 0x00, 0x00, 0xFF, 0xFF])
    final_block = bytes([0x01, 0x00, 0x00, 0xFF, 0xFF])
    raw = b"\x78\x9C" + (block * n_blocks) + final_block + struct.pack(">I", zlib.adler32(b"") & 0xFFFFFFFF)
    return raw


# ---------------------------------------------------------------------------
# Permanent regressions
# ---------------------------------------------------------------------------

def run_regressions(host: str, port: int, proc: subprocess.Popen, bystander: Bystander) -> list[str]:
    results: list[str] = []

    def assert_alive(label: str) -> None:
        if proc.poll() is not None:
            raise RuntimeError(f"CRASH during regression {label}: server exited with {proc.returncode}")
        bystander.ping_check()
        results.append(label)

    # Regression 1: 6-byte VarInt length + 5th byte >= 0x10 overflow + truncated VarInt
    bad_frames = [
        bytes([0x80, 0x80, 0x80, 0x80, 0x80, 0x01]),       # 6-byte VarInt
        bytes([0x81, 0x80, 0x80, 0x80, 0x10, 0x00]),       # 5th byte >= 0x10 (truncation to 1)
        bytes([0x80, 0x80, 0x80, 0x80, 0x80]),             # all continuation bits set
        bytes([0x00]),                                     # length 0
        enc_varint(2097153),                               # length > 2 MiB
        bytes([0x81, 0x82]),                               # EOF mid-VarInt
    ]
    for idx, frame in enumerate(bad_frames):
        with socket.create_connection((host, port), timeout=2.0) as s:
            s.sendall(frame)
            try:
                s.recv(64)
            except OSError:
                pass
    assert_alive("reg_varint_frames")

    # Regression 2: Handshake edge cases (truncated, bad UTF-8, invalid next_state, missing port)
    hs_bad = [
        frame_pkt(0x00, enc_varint(47) + enc_str("localhost"), False),  # missing port + next_state
        frame_pkt(0x00, enc_varint(47) + enc_varint(4) + b"\xFF\xFE\xFD\xFC" + b"\x63\xDD" + enc_varint(2), False),
        frame_pkt(0x00, enc_varint(47) + enc_str("x") + b"\x63" , False),  # 1-byte port
        frame_pkt(0x00, enc_varint(47) + enc_str("x") + b"\x63\xDD" + enc_varint(99), False),
        frame_pkt(0x00, enc_varint(47) + enc_varint(32768) + b"a", False),  # string len > 32767
    ]
    for frame in hs_bad:
        with socket.create_connection((host, port), timeout=2.0) as s:
            s.sendall(frame)
            try:
                s.recv(64)
            except OSError:
                pass
    assert_alive("reg_handshake_edge")

    # Regression 3: Login edge cases (empty, too long, non-ASCII, bad chars, unknown ID, truncated)
    login_bad = [
        frame_pkt(0x00, b"", False),
        frame_pkt(0x00, enc_str(""), False),
        frame_pkt(0x00, enc_str("a" * 50), False),
        frame_pkt(0x00, enc_str("héllo"), False),
        frame_pkt(0x00, enc_str("bad;name!"), False),
        frame_pkt(0x00, enc_varint(5) + b"\xFF\xFE", False),
        frame_pkt(0x05, b"\x01\x02\x03", False),
    ]
    for frame in login_bad:
        with socket.create_connection((host, port), timeout=2.0) as s:
            hs = enc_varint(47) + enc_str(host) + struct.pack(">H", port) + enc_varint(2)
            s.sendall(frame_pkt(0x00, hs, False))
            s.sendall(frame)
            try:
                s.recv(128)
            except OSError:
                pass
    assert_alive("reg_login_edge")

    # Regression 4: Compression bombs / corrupt zlib / bad adler32 / length mismatch / empty
    comp_bad = [
        frame_raw(enc_varint(0)),                                            # data_len=0, empty payload
        frame_raw(enc_varint(100)),                                          # data_len=100, empty compressed
        frame_raw(enc_varint(0xFFFFFFFF) + b"\x78\x9C\x03\x00\x00\x00\x00\x01"),
        frame_raw(enc_varint(2097153) + zlib.compress(b"\x00" * 16)),
        frame_raw(enc_varint(100) + zlib.compress(b"\x00" * 10)),            # mismatch
        frame_raw(enc_varint(10) + b"\x78\x9C\x03\x00\xDE\xAD\xBE\xEF"),     # bad adler32
        frame_raw(enc_varint(10) + b"\x78\x9C\x01\x02\x00\x00\x00\x00\x00\x00"),  # len != !nlen
        frame_raw(enc_varint(10) + b"\x78\x9C\x01\x00"),                     # truncated zlib
        frame_raw(enc_varint(1) + make_deflate_empty_block_bomb(70000)),     # empty-block CPU bomb
    ]
    for frame in comp_bad:
        s, _ = connect_play(host, port, "RegComp", timeout=5.0)
        try:
            s.sendall(frame)
            time.sleep(0.01)
        except OSError:
            pass
        finally:
            s.close()
    assert_alive("reg_compression_edge")

    # Regression 5: F-2 (0x10 Creative Inventory with NBT `ench` ByteArray ending in `02 00 03 AA BB`)
    # plus all malformed/deep NBT samples on 0x10
    s, (x, y, z) = connect_play(host, port, "RegF2", timeout=5.0)
    try:
        s.sendall(frame_pkt(0x10, make_f2_slot_payload(36), True))
        s.sendall(frame_pkt(0x09, struct.pack(">h", 0), True))
        s.sendall(frame_pkt(0x0A, b"", True))
        for nbt in make_malformed_nbt_samples():
            slot = struct.pack(">hBh", 276, 1, 0) + nbt
            s.sendall(frame_pkt(0x10, struct.pack(">h", 36) + slot, True))
        time.sleep(0.05)
    finally:
        s.close()
    assert_alive("reg_f2_nbt_0x10")

    # Regression 6: F-1 (3x3 crafting table with 6-cell tripwire hook recipe)
    # Place crafting table (item 58), open it (window 3), load iron(265)/stick(280)/iron(265)
    # into grid 1,2,3 and plank(5) into grid 4,5,6 via hotbar slots 38,39,40, then click output 0.
    s, (x, y, z) = connect_play(host, port, "RegF1", timeout=5.0)
    try:
        bx, by, bz = int(x) + 1, int(y), int(z)
        # Put crafting table in hotbar slot 0 (inv 36) and place it
        s.sendall(frame_pkt(0x10, struct.pack(">hhBhB", 36, 58, 1, 0, 0), True))
        s.sendall(frame_pkt(0x09, struct.pack(">h", 0), True))
        s.sendall(frame_pkt(0x08, enc_pos(bx, by - 1, bz) + struct.pack(">B", 1) + struct.pack(">h", -1) + b"\x08\x08\x08", True))
        # Prepare iron(265), stick(280), planks(5) in hotbar slots 1, 2, 3 (inv 37, 38, 39 -> win3 slots 38, 39, 40)
        s.sendall(frame_pkt(0x10, struct.pack(">hhBhB", 37, 265, 64, 0, 0), True))
        s.sendall(frame_pkt(0x10, struct.pack(">hhBhB", 38, 280, 64, 0, 0), True))
        s.sendall(frame_pkt(0x10, struct.pack(">hhBhB", 39, 5, 64, 0, 0), True))
        # Open crafting table (right-click block) -> window 3
        s.sendall(frame_pkt(0x08, enc_pos(bx, by, bz) + struct.pack(">B", 1) + struct.pack(">h", -1) + b"\x08\x08\x08", True))
        act = 1
        def click(win: int, slot_idx: int, button: int, mode: int = 0) -> None:
            nonlocal act
            s.sendall(frame_pkt(0x0E, struct.pack(">BhBhB", win, slot_idx, button, act, mode) + struct.pack(">h", -1), True))
            act += 1
        # Pick up iron (slot 38), right-click 1 into grid 1 and 3, put rest back in 38
        click(3, 38, 0); click(3, 1, 1); click(3, 3, 1); click(3, 38, 0)
        # Pick up stick (slot 39), right-click 1 into grid 2, put rest back in 39
        click(3, 39, 0); click(3, 2, 1); click(3, 39, 0)
        # Pick up planks (slot 40), right-click 1 into grid 4, 5, 6, put rest back in 40
        click(3, 40, 0); click(3, 4, 1); click(3, 5, 1); click(3, 6, 1); click(3, 40, 0)
        # Click output slot 0 (triggers craft_match_v9 with 3x2 / 6-cell tripwire hook recipe)
        click(3, 0, 0)
        # Close window
        s.sendall(frame_pkt(0x0D, b"\x03", True))
        time.sleep(0.05)
    finally:
        s.close()
    assert_alive("reg_f1_craft_3x3")

    # Regression 7: NaN / Inf / -Inf in 0x04, 0x05, 0x06, 0x0C
    s, (x, y, z) = connect_play(host, port, "RegNaN", timeout=5.0)
    try:
        bad_f64 = [float("nan"), float("inf"), float("-inf"), 1e300, -1e300]
        bad_f32 = [float("nan"), float("inf"), float("-inf"), 1e38, -1e38]
        for v in bad_f64:
            s.sendall(frame_pkt(0x04, struct.pack(">dddB", v, y, z, 1), True))
            s.sendall(frame_pkt(0x04, struct.pack(">dddB", x, v, z, 1), True))
            s.sendall(frame_pkt(0x04, struct.pack(">dddB", x, y, v, 1), True))
        for v in bad_f32:
            s.sendall(frame_pkt(0x05, struct.pack(">ffB", v, 0.0, 1), True))
            s.sendall(frame_pkt(0x05, struct.pack(">ffB", 0.0, v, 1), True))
            s.sendall(frame_pkt(0x06, struct.pack(">dddffB", float("nan"), float("inf"), float("-inf"), v, v, 1), True))
            s.sendall(frame_pkt(0x0C, struct.pack(">ffB", v, v, 0), True))
        time.sleep(0.05)
    finally:
        s.close()
    assert_alive("reg_nan_inf_positions")

    # Regression 8: Plugin channels 0x17, Update Sign 0x12, Tab Complete 0x14, Client Settings 0x15, Entity Action 0x0B
    s, (x, y, z) = connect_play(host, port, "RegPlay", timeout=5.0)
    try:
        for ch in ("MC|TrSel", "MC|ItemName", "MC|AdvCdm", "MC|BEdit", "MC|BSign", "MC|Beacon", "MC|Unknown", "A" * 40):
            s.sendall(frame_pkt(0x17, enc_str(ch), True))
            s.sendall(frame_pkt(0x17, enc_str(ch) + struct.pack(">i", -1), True))
            s.sendall(frame_pkt(0x17, enc_str(ch) + struct.pack(">hBh", 386, 1, 0) + make_deep_nbt(40), True))
        s.sendall(frame_pkt(0x12, enc_pos(0, 64, 0) + enc_str("a" * 500) + enc_str("") + b"\x01\xFF", True))
        s.sendall(frame_pkt(0x14, enc_str("/" + "a" * 200), True))
        s.sendall(frame_pkt(0x14, enc_varint(99999), True))
        for vd in (0, 1, 127, 255):
            s.sendall(frame_pkt(0x15, enc_str("en_US") + bytes([vd, 0, 1, 0xFF]), True))
        s.sendall(frame_pkt(0x15, enc_str("x" * 20) + bytes([255]), True))
        s.sendall(frame_pkt(0x0B, enc_varint(0xFFFFFFFF) + enc_varint(0xFFFFFFFF), True))
        s.sendall(frame_pkt(0x0B, b"", True))
        time.sleep(0.05)
    finally:
        s.close()
    assert_alive("reg_play_handlers")

    return results


# ---------------------------------------------------------------------------
# Deterministic corpus + mutator
# ---------------------------------------------------------------------------

def build_play_corpus(rng: random.Random) -> list[tuple[int, bytes]]:
    nbt_samples = make_malformed_nbt_samples()
    bad_f64 = [float("nan"), float("inf"), float("-inf"), 0.0, -0.0, 1e308, -1e308, 30000001.0, -30000001.0]
    bad_f32 = [float("nan"), float("inf"), float("-inf"), 0.0, 360.0, -360.0, 1e38, -1e38]
    corpus: list[tuple[int, bytes]] = [
        # 0x00 Keep Alive
        (0x00, b""),
        (0x00, enc_varint(0)),
        (0x00, enc_varint(0x7FFFFFFF)),
        (0x00, bytes([0x80, 0x80, 0x80, 0x80, 0x80, 0x01])),
        # 0x01 Chat
        (0x01, enc_str("")),
        (0x01, enc_str("/list")),
        (0x01, enc_str("/tp @a ~ ~ ~")),
        (0x01, enc_str("/give @p 1 64")),
        (0x01, enc_str("/" + "x" * 300)),
        (0x01, enc_varint(10) + b"\xFF\xFE\xFD"),
        # 0x02 Use Entity
        (0x02, b""),
        (0x02, enc_varint(1) + enc_varint(0)),
        (0x02, enc_varint(1) + enc_varint(1)),
        (0x02, enc_varint(0xFFFFFFFF) + enc_varint(2) + struct.pack(">fff", float("nan"), 0.0, 0.0)),
        # 0x03 Player
        (0x03, b""),
        (0x03, b"\x00"),
        (0x03, b"\xFF\xFF"),
        # 0x04 Position
        (0x04, b""),
        (0x04, struct.pack(">dddB", 8.5, 65.0, 8.5, 1)),
        (0x04, struct.pack(">dddB", float("nan"), 65.0, 8.5, 1)),
        (0x04, struct.pack(">dddB", float("inf"), float("-inf"), 0.0, 0)),
        (0x04, struct.pack(">d", 1.0)),
        # 0x05 Look
        (0x05, b""),
        (0x05, struct.pack(">ffB", 0.0, 0.0, 1)),
        (0x05, struct.pack(">ffB", float("nan"), float("inf"), 1)),
        # 0x06 Position & Look
        (0x06, b""),
        (0x06, struct.pack(">dddffB", 8.5, 65.0, 8.5, 0.0, 0.0, 1)),
        (0x06, struct.pack(">dddffB", float("nan"), 65.0, float("-inf"), float("nan"), float("inf"), 1)),
        # 0x07 Digging
        (0x07, b""),
        (0x07, struct.pack(">B", 0) + enc_pos(8, 64, 8) + b"\x01"),
        (0x07, struct.pack(">B", 2) + enc_pos(-100000, -100, 100000) + b"\xFF"),
        (0x07, struct.pack(">B", 4) + enc_pos(0, 0, 0) + b"\x00"),
        (0x07, struct.pack(">B", 5) + enc_pos(0, 0, 0) + b"\x00"),
        # 0x08 Block Placement
        (0x08, b""),
        (0x08, enc_pos(8, 64, 8) + b"\x01" + struct.pack(">h", -1) + b"\x08\x08\x08"),
        (0x08, enc_pos(8, 64, 8) + b"\xFF" + struct.pack(">hBh", 1, 64, 0) + nbt_samples[0]),
        (0x08, enc_pos(8, 64, 8) + b"\x01" + struct.pack(">hBh", 276, 1, 0) + nbt_samples[3]),
        # 0x09 Held Item
        (0x09, b""),
        (0x09, struct.pack(">h", -1)),
        (0x09, struct.pack(">h", 99)),
        (0x09, struct.pack(">h", 0)),
        # 0x0A Animation
        (0x0A, b""),
        (0x0A, b"\x00\x01\x02"),
        # 0x0B Entity Action
        (0x0B, b""),
        (0x0B, enc_varint(1) + enc_varint(0)),
        (0x0B, enc_varint(1) + enc_varint(99)),
        # 0x0C Steer Vehicle
        (0x0C, b""),
        (0x0C, struct.pack(">ffB", 0.5, -0.5, 1)),
        (0x0C, struct.pack(">ffB", float("nan"), float("inf"), 0)),
        (0x0C, struct.pack(">ffB", float("-inf"), float("nan"), 2)),
        # 0x0D Close Window
        (0x0D, b""),
        (0x0D, b"\x00"),
        (0x0D, b"\xFF"),
        # 0x0E Click Window
        (0x0E, b""),
        (0x0E, struct.pack(">BhBhB", 0, 36, 0, 1, 0) + struct.pack(">h", -1)),
        (0x0E, struct.pack(">BhBhB", 0, -999, 1, 2, 1) + struct.pack(">h", -1)),
        (0x0E, struct.pack(">BhBhB", 3, 1, 0, 3, 6) + struct.pack(">hBh", 1, 1, 0) + nbt_samples[1]),
        (0x0E, struct.pack(">BhBhB", 255, -32768, 255, 32767, 255) + struct.pack(">h", 1)),
        # 0x0F Confirm Transaction
        (0x0F, b"\x00\x00\x01\x00"),
        # 0x10 Creative Inventory
        (0x10, b""),
        (0x10, make_f2_slot_payload(36)),
        (0x10, struct.pack(">h", -1) + struct.pack(">h", -1)),
        (0x10, struct.pack(">h", 32767) + struct.pack(">h", -1)),
        (0x10, struct.pack(">h", 36) + struct.pack(">hBh", 276, 1, 0) + nbt_samples[2]),
        # 0x11 Enchant Item
        (0x11, b""),
        (0x11, b"\x04\x00"),
        (0x11, b"\x04\xFF"),
        # 0x12 Update Sign
        (0x12, b""),
        (0x12, enc_pos(8, 64, 8) + enc_str("a") + enc_str("b") + enc_str("c") + enc_str("d")),
        (0x12, enc_pos(8, 64, 8) + enc_str("x" * 200) + b"\xFF\xFF"),
        # 0x13 Player Abilities
        (0x13, b"\xFF" + struct.pack(">ff", float("nan"), float("inf"))),
        # 0x14 Tab Complete
        (0x14, b""),
        (0x14, enc_str("/g")),
        (0x14, enc_str("/gamerule ")),
        (0x14, enc_str("/summon ")),
        (0x14, enc_str("/particle ")),
        (0x14, enc_varint(32768) + b"a"),
        # 0x15 Client Settings
        (0x15, b""),
        (0x15, enc_str("en_US") + bytes([255, 0, 1, 0x7F])),
        (0x15, enc_str("fr_FR") + bytes([0, 255, 0, 0xFF])),
        # 0x16 Client Status
        (0x16, b""),
        (0x16, enc_varint(0)),
        (0x16, enc_varint(1)),
        (0x16, enc_varint(2)),
        (0x16, enc_varint(0xFFFFFFFF)),
        # 0x17 Plugin Message
        (0x17, b""),
        (0x17, enc_str("MC|TrSel") + struct.pack(">i", -1)),
        (0x17, enc_str("MC|TrSel") + struct.pack(">i", 0x7FFFFFFF)),
        (0x17, enc_str("MC|ItemName") + enc_str("A" * 100)),
        (0x17, enc_str("MC|AdvCdm") + b"\x00" + enc_pos(0, 64, 0) + enc_str("/say hi") + b"\x01"),
        (0x17, enc_str("MC|BEdit") + struct.pack(">hBh", 386, 1, 0) + nbt_samples[0]),
        (0x17, enc_str("MC|BSign") + struct.pack(">hBh", 386, 1, 0) + nbt_samples[4]),
        (0x17, enc_str("MC|Beacon") + struct.pack(">ii", -1, 99999)),
        (0x17, enc_str("MC|Brand") + enc_str("fuzzer")),
        # 0x18 Spectate
        (0x18, b"\x00" * 16),
        # 0x19 Resource Pack Status
        (0x19, b""),
        (0x19, enc_str("hash") + enc_varint(0)),
        (0x19, enc_str("hash") + enc_varint(99)),
        # Unknown IDs 0x1A..0xFF
        (0x1A, b""),
        (0x7F, b"\x00\x01\x02"),
        (0xFF, b"\xFF" * 16),
    ]
    for nbt in nbt_samples:
        corpus.append((0x10, struct.pack(">hhBh", 36, 276, 1, 0) + nbt))
    for _ in range(20):
        corpus.append((0x04, struct.pack(">dddB", rng.choice(bad_f64), rng.choice(bad_f64), rng.choice(bad_f64), rng.randint(0, 1))))
        corpus.append((0x06, struct.pack(">dddffB", rng.choice(bad_f64), rng.choice(bad_f64), rng.choice(bad_f64), rng.choice(bad_f32), rng.choice(bad_f32), rng.randint(0, 2))))
    return corpus


def mutate_bytes(rng: random.Random, data: bytes) -> bytes:
    b = bytearray(data)
    op = rng.randint(0, 7)
    if op == 0 and len(b) > 0:
        # truncate
        cut = rng.randint(0, len(b) - 1)
        del b[cut:]
    elif op == 1 and len(b) > 0:
        # bit flip
        i = rng.randrange(len(b))
        b[i] ^= 1 << rng.randint(0, 7)
    elif op == 2 and len(b) > 0:
        # overwrite random byte
        i = rng.randrange(len(b))
        b[i] = rng.choice([0x00, 0x7F, 0x80, 0xFE, 0xFF, rng.randint(0, 255)])
    elif op == 3:
        # append random tail
        n = rng.randint(1, 24)
        b.extend(rng.randbytes(n))
    elif op == 4 and len(b) > 0:
        # splice 0xFF/0x80 run (length / VarInt / float NaN stress)
        i = rng.randrange(len(b))
        b[i:i] = rng.choice([b"\xFF\xFF\xFF\xFF", b"\x80\x80\x80\x80\x80", b"\x7F\xC0\x00\x00", b"\x7F\xF8\x00\x00\x00\x00\x00\x00"])
    elif op == 5 and len(b) > 1:
        # duplicate slice
        i = rng.randrange(len(b))
        j = min(len(b), i + rng.randint(1, 8))
        b.extend(b[i:j])
    elif op == 6 and len(b) > 0:
        # replace with random bytes of similar len
        b = bytearray(rng.randbytes(min(len(b) + 4, 128)))
    else:
        # leave as-is to hit exact corpus cases
        pass
    return bytes(b[:1024])


def build_raw_bad_frame(rng: random.Random) -> bytes:
    kind = rng.randint(0, 5)
    if kind == 0:
        # Bad VarInt frame header
        return rng.choice([
            bytes([0x80, 0x80, 0x80, 0x80, 0x80, 0x01]),
            bytes([0x81, 0x80, 0x80, 0x80, 0x10, 0x00]),
            bytes([0x00]),
            bytes([0x81, 0x82]),
        ])
    elif kind == 1:
        # data_len=0 with random payload
        payload = rng.randbytes(rng.randint(1, 64))
        return frame_raw(enc_varint(0) + payload)
    elif kind == 2:
        # corrupt zlib with plausible data_len
        dl = rng.choice([0, 1, 10, 100, 2097152, 2097153, 0xFFFFFFFF])
        return frame_raw(enc_varint(dl) + rng.randbytes(rng.randint(0, 32)))
    elif kind == 3:
        # valid zlib but mismatched data_len
        raw = rng.randbytes(rng.randint(4, 32))
        comp = zlib.compress(raw)
        return frame_raw(enc_varint(len(raw) + rng.choice([-1, 1, 10])) + comp)
    elif kind == 4:
        # valid compressed packet with bad adler32
        raw = enc_varint(rng.randint(0, 0xFF)) + rng.randbytes(rng.randint(1, 16))
        comp = bytearray(zlib.compress(raw))
        comp[-1] ^= 0xFF
        return frame_raw(enc_varint(len(raw)) + bytes(comp))
    else:
        # random bytes
        return rng.randbytes(rng.randint(1, 48))


# ---------------------------------------------------------------------------
# Main fuzz driver
# ---------------------------------------------------------------------------

def run_fuzz(
    host: str,
    port: int,
    proc: subprocess.Popen,
    bystander: Bystander,
    seed: int,
    count: int,
    check_every: int = 20000,
) -> tuple[int, float]:
    rng = random.Random(seed)
    corpus = build_play_corpus(rng)
    # Pre-encode corpus entries for fast throughput while keeping mutations deterministic
    sent = 0
    t0 = time.monotonic()
    sock: socket.socket | None = None
    batch = bytearray()
    BATCH_LIMIT = 65536
    next_check = check_every

    def flush_batch(s: socket.socket) -> None:
        if batch:
            s.sendall(batch)
            batch.clear()

    def ensure_sock() -> socket.socket:
        nonlocal sock
        if sock is None:
            name = f"Fuzz{rng.randint(100, 999)}"
            sock, _ = connect_play(host, port, name, timeout=5.0)
            sock.settimeout(0.05)
        return sock

    def drain_sock(s: socket.socket) -> None:
        # Keep kernel receive buffer from stalling the server
        try:
            while True:
                data = s.recv(65536)
                if not data:
                    raise EOFError("closed")
        except (socket.timeout, BlockingIOError):
            pass

    while sent < count:
        if proc.poll() is not None:
            raise RuntimeError(f"SERVER CRASHED at packet {sent} (seed={seed}), exit={proc.returncode}")

        # Periodically send raw handshake/login/framing malformed traffic on a separate short socket
        roll = rng.randint(0, 999)
        if roll < 3:
            # Handshake/Login malformed socket
            raw = build_raw_bad_frame(rng)
            try:
                with socket.create_connection((host, port), timeout=1.0) as hs_sock:
                    hs_sock.sendall(raw)
            except OSError:
                pass
            sent += 1
            continue

        # Build Play packet (or occasional bad compressed frame)
        if roll < 15:
            frame = build_raw_bad_frame(rng)
            force_reconnect = True
        else:
            if roll < 30:
                pid = rng.randint(0x1A, 0xFF)
                payload = rng.randbytes(rng.randint(0, 32))
            else:
                pid, base = rng.choice(corpus)
                payload = mutate_bytes(rng, base)
            frame = frame_pkt(pid, payload, compressed=True)
            force_reconnect = False

        batch.extend(frame)
        sent += 1

        if len(batch) >= BATCH_LIMIT or force_reconnect or sent >= count:
            try:
                s = ensure_sock()
                flush_batch(s)
                drain_sock(s)
            except (OSError, EOFError, RuntimeError):
                batch.clear()
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass
                    sock = None
            if force_reconnect and sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
                sock = None

        if sent >= next_check:
            next_check += check_every
            if proc.poll() is not None:
                raise RuntimeError(f"SERVER CRASHED at packet {sent} (seed={seed}), exit={proc.returncode}")
            bystander.ping_check()

    if sock is not None:
        try:
            sock.close()
        except OSError:
            pass

    elapsed = max(time.monotonic() - t0, 1e-6)
    if proc.poll() is not None:
        raise RuntimeError(f"SERVER CRASHED after fuzz (seed={seed}), exit={proc.returncode}")
    bystander.ping_check()
    return sent, elapsed


def main() -> int:
    parser = argparse.ArgumentParser(description="RC-33 deterministic malformed-packet fuzzer")
    parser.add_argument("--seed", type=int, default=47189, help="PRNG seed (default: 47189)")
    parser.add_argument("--count", type=int, default=100000, help="Number of fuzz packets (default: 100000)")
    parser.add_argument("--timeout", type=float, default=180.0, help="Overall timeout in seconds")
    args = parser.parse_args()

    binary = resolve_binary()
    host = "127.0.0.1"
    port = pick_ephemeral_port()
    tmpdir = tempfile.mkdtemp(prefix="rc33_fuzz_")
    props_path = os.path.join(tmpdir, "server.properties")
    with open(props_path, "w", encoding="utf-8") as f:
        f.write(
            f"server-port={port}\n"
            "max-players=20\n"
            "view-distance=2\n"
            "gamemode=1\n"
            "online-mode=false\n"
            "enable-command-block=true\n"
        )

    log_path = os.path.join(tmpdir, "server.log")
    log_file = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [binary],
        cwd=tmpdir,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        env=os.environ.copy(),
    )
    bystander: Bystander | None = None
    try:
        wait_for_port(host, port, proc, timeout=15.0)
        bystander = Bystander(host, port, name="Bystander")
        bystander.start()
        bystander.ping_check(timeout=5.0)

        print(f"[RC-33] bin={binary} port={port} seed={args.seed} count={args.count}")
        regs = run_regressions(host, port, proc, bystander)
        print(f"[RC-33] regressions PASSED ({len(regs)}): {', '.join(regs)}")

        check_every = max(10000, args.count // 10)
        sent, elapsed = run_fuzz(host, port, proc, bystander, args.seed, args.count, check_every=check_every)
        rate = sent / elapsed
        print(
            f"[RC-33] fuzz PASS: seed={args.seed} packets={sent} "
            f"elapsed={elapsed:.2f}s rate={rate:.0f} pkt/s "
            f"bystander_ok=True list_replies={bystander.list_ok_count} server_pid={proc.pid} alive={proc.poll() is None}"
        )
        return 0
    except Exception as exc:
        print(f"[RC-33] FAIL: {exc}", file=sys.stderr)
        try:
            log_file.flush()
            with open(log_path, "r", encoding="utf-8", errors="replace") as lf:
                tail = lf.read()[-2000:]
            if tail:
                print(f"[RC-33] server log tail:\n{tail}", file=sys.stderr)
        except OSError:
            pass
        return 1
    finally:
        if bystander is not None:
            bystander.close()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
        log_file.close()
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
