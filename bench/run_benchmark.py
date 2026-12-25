#!/usr/bin/env python3
"""Reproducible protocol-47 benchmark harness for RattleCraft (RC-40).

Uses Python 3 stdlib only. Spawns the server on an ephemeral localhost port
inside a temporary directory, optionally generates a deterministic
`aura-rattle-state.txt` with N distinct block edits, connects offline
protocol-47 bot clients, measures tick times (via opt-in server telemetry
`RATTLECRAFT_BENCH_TICKS=1`), memory (VmRSS / VmHWM), login latency, chunk
delivery, and wire bandwidth.

Example:
    python3 bench/run_benchmark.py \
        --out-json docs/benchmarks/v26-baseline.json \
        --out-md docs/benchmarks/v26-baseline.md
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import platform
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Protocol 47 (Minecraft 1.8.9) encoding / decoding helpers
# ---------------------------------------------------------------------------

def encode_varint(value: int) -> bytes:
    out = bytearray()
    value &= 0xFFFFFFFF
    while True:
        b = value & 0x7F
        value >>= 7
        if value:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def decode_varint(data: bytes, offset: int = 0) -> Tuple[int, int]:
    num = 0
    for i in range(5):
        if offset >= len(data):
            raise EOFError("truncated varint")
        b = data[offset]
        offset += 1
        num |= (b & 0x7F) << (7 * i)
        if not (b & 0x80):
            return num, offset
    raise ValueError("varint too long")


def encode_string(text: str) -> bytes:
    raw = text.encode("utf-8")
    return encode_varint(len(raw)) + raw


def decode_string(data: bytes, offset: int = 0) -> Tuple[str, int]:
    length, offset = decode_varint(data, offset)
    end = offset + length
    if end > len(data):
        raise EOFError("truncated string")
    return data[offset:end].decode("utf-8", errors="replace"), end


class WireCounter:
    """Thread-safe raw TCP byte counter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.rx_bytes = 0
        self.tx_bytes = 0

    def add_rx(self, n: int) -> None:
        with self._lock:
            self.rx_bytes += n

    def add_tx(self, n: int) -> None:
        with self._lock:
            self.tx_bytes += n

    def snapshot(self) -> Tuple[int, int]:
        with self._lock:
            return self.rx_bytes, self.tx_bytes


class Proto47Conn:
    """Minimal raw-socket protocol-47 packet reader/writer with compression."""

    def __init__(self, sock: socket.socket, counter: WireCounter) -> None:
        self.sock = sock
        self.counter = counter
        self.compression_threshold: Optional[int] = None

    def _recv_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise EOFError("socket closed")
            self.counter.add_rx(len(chunk))
            buf.extend(chunk)
        return bytes(buf)

    def _read_varint_sock(self) -> int:
        num = 0
        for i in range(5):
            b = self._recv_exact(1)[0]
            num |= (b & 0x7F) << (7 * i)
            if not (b & 0x80):
                return num
        raise ValueError("varint too long on wire")

    def send_packet(self, packet_id: int, payload: bytes = b"") -> None:
        body = encode_varint(packet_id) + payload
        if self.compression_threshold is not None:
            if len(body) >= self.compression_threshold:
                compressed = zlib.compress(body)
                inner = encode_varint(len(body)) + compressed
            else:
                inner = encode_varint(0) + body
        else:
            inner = body
        frame = encode_varint(len(inner)) + inner
        self.sock.sendall(frame)
        self.counter.add_tx(len(frame))

    def read_packet(self) -> Tuple[int, bytes]:
        frame_len = self._read_varint_sock()
        if frame_len <= 0 or frame_len > 8 * 1024 * 1024:
            raise ValueError(f"invalid frame length {frame_len}")
        raw = self._recv_exact(frame_len)
        if self.compression_threshold is not None:
            data_len, off = decode_varint(raw, 0)
            if data_len == 0:
                body = raw[off:]
            else:
                if data_len > 8 * 1024 * 1024:
                    raise ValueError(f"invalid uncompressed length {data_len}")
                body = zlib.decompress(raw[off:])
        else:
            body = raw
        pkt_id, off = decode_varint(body, 0)
        return pkt_id, body[off:]


def parse_map_chunk_bulk_count(payload: bytes) -> int:
    """Parse chunk column count from 0x26 Map Chunk Bulk payload."""
    # sky_light_sent: bool (1 byte), chunk_column_count: varint
    if len(payload) < 2:
        return 0
    try:
        count, _ = decode_varint(payload, 1)
        return max(0, count)
    except Exception:
        return 0


# ---------------------------------------------------------------------------
# Bot client
# ---------------------------------------------------------------------------

class BotResult:
    def __init__(self, name: str) -> None:
        self.name = name
        self.lock = threading.Lock()
        self.connected = False
        self.join_game_ok = False
        self.login_complete = False
        self.error: Optional[str] = None
        self.join_game_ms: Optional[float] = None
        self.login_ms: Optional[float] = None
        self.first_chunk_ms: Optional[float] = None
        self.initial_chunks = 0
        self.total_chunks = 0
        self.keepalives_replied = 0
        self.teleports_confirmed = 0
        self.counter = WireCounter()


class BotThread(threading.Thread):
    def __init__(
        self,
        idx: int,
        host: str,
        port: int,
        start_delay_s: float,
        stop_event: threading.Event,
        ready_event: threading.Event,
        login_timeout_s: float,
    ) -> None:
        super().__init__(daemon=True)
        self.idx = idx
        self.name_str = f"BenchBot{idx:03d}"
        self.host = host
        self.port = port
        self.start_delay_s = start_delay_s
        self.stop_event = stop_event
        self.ready_event = ready_event
        self.login_timeout_s = login_timeout_s
        self.result = BotResult(self.name_str)
        self._sock: Optional[socket.socket] = None
        self._sock_lock = threading.Lock()

    def close_socket(self) -> None:
        with self._sock_lock:
            if self._sock is not None:
                try:
                    self._sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    self._sock.close()
                except OSError:
                    pass
                self._sock = None

    def run(self) -> None:
        if self.start_delay_s > 0:
            if self.stop_event.wait(self.start_delay_s):
                self.ready_event.set()
                return

        t0 = time.monotonic()
        sock: Optional[socket.socket] = None
        try:
            sock = socket.create_connection((self.host, self.port), timeout=self.login_timeout_s)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.settimeout(1.0)
            with self._sock_lock:
                self._sock = sock
            self.result.connected = True
            conn = Proto47Conn(sock, self.result.counter)

            # Handshake (state=2: login, protocol=47)
            hs = (
                encode_varint(47)
                + encode_string(self.host)
                + struct.pack(">H", self.port)
                + encode_varint(2)
            )
            conn.send_packet(0x00, hs)
            # Login Start (0x00)
            conn.send_packet(0x00, encode_string(self.name_str))

            # Login state loop
            login_deadline = t0 + self.login_timeout_s
            in_play = False
            while not self.stop_event.is_set() and not in_play:
                if time.monotonic() > login_deadline:
                    self.result.error = "login timeout (waiting for Login Success)"
                    return
                try:
                    pkt_id, payload = conn.read_packet()
                except socket.timeout:
                    continue
                if pkt_id == 0x03:  # Set Compression
                    threshold, _ = decode_varint(payload, 0)
                    conn.compression_threshold = threshold if threshold >= 0 else None
                elif pkt_id == 0x02:  # Login Success
                    in_play = True
                elif pkt_id == 0x00:  # Login Disconnect
                    try:
                        reason, _ = decode_string(payload, 0)
                    except Exception:
                        reason = payload.decode("utf-8", errors="replace")
                    self.result.error = f"login disconnect: {reason}"
                    return
                else:
                    # Ignore unexpected login packets (e.g. encryption should not happen offline)
                    if pkt_id == 0x01:
                        self.result.error = "unexpected encryption request (server online-mode?)"
                        return

            # Play state loop
            pos_x = 0.0
            pos_y = 64.0
            pos_z = 0.0
            yaw = 0.0
            pitch = 0.0
            got_join = False
            got_initial_tp = False
            initial_chunks_done = False

            while not self.stop_event.is_set():
                if not got_initial_tp and time.monotonic() > login_deadline:
                    self.result.error = (
                        f"play login timeout (join={got_join}, chunks={self.result.total_chunks})"
                    )
                    return
                try:
                    pkt_id, payload = conn.read_packet()
                except socket.timeout:
                    continue

                now = time.monotonic()
                if pkt_id == 0x01:  # Join Game
                    if not got_join:
                        got_join = True
                        with self.result.lock:
                            self.result.join_game_ok = True
                            self.result.join_game_ms = (now - t0) * 1000.0
                elif pkt_id == 0x21:  # Chunk Data
                    with self.result.lock:
                        if self.result.first_chunk_ms is None:
                            self.result.first_chunk_ms = (now - t0) * 1000.0
                        self.result.total_chunks += 1
                        if not initial_chunks_done:
                            self.result.initial_chunks += 1
                elif pkt_id == 0x26:  # Map Chunk Bulk
                    n_chunks = parse_map_chunk_bulk_count(payload)
                    with self.result.lock:
                        if n_chunks > 0 and self.result.first_chunk_ms is None:
                            self.result.first_chunk_ms = (now - t0) * 1000.0
                        self.result.total_chunks += n_chunks
                        if not initial_chunks_done:
                            self.result.initial_chunks += n_chunks
                elif pkt_id == 0x00:  # Keep Alive
                    conn.send_packet(0x00, payload)
                    with self.result.lock:
                        self.result.keepalives_replied += 1
                elif pkt_id == 0x08:  # Player Position And Look
                    if len(payload) >= 33:
                        dx, dy, dz, dyaw, dpitch, flags = struct.unpack(">dddffB", payload[:33])
                        pos_x = (pos_x + dx) if (flags & 0x01) else dx
                        pos_y = (pos_y + dy) if (flags & 0x02) else dy
                        pos_z = (pos_z + dz) if (flags & 0x04) else dz
                        yaw = (yaw + dyaw) if (flags & 0x08) else dyaw
                        pitch = (pitch + dpitch) if (flags & 0x10) else dpitch
                        confirm = struct.pack(">dddffB", pos_x, pos_y, pos_z, yaw, pitch, 1)
                        conn.send_packet(0x06, confirm)
                        with self.result.lock:
                            self.result.teleports_confirmed += 1
                            if not got_initial_tp:
                                got_initial_tp = True
                                initial_chunks_done = True
                                self.result.login_complete = True
                                self.result.login_ms = (now - t0) * 1000.0
                        self.ready_event.set()
                elif pkt_id == 0x40:  # Disconnect (play)
                    try:
                        reason, _ = decode_string(payload, 0)
                    except Exception:
                        reason = payload.decode("utf-8", errors="replace")
                    if not self.result.login_complete:
                        self.result.error = f"play disconnect before login complete: {reason}"
                    else:
                        self.result.error = f"play disconnect: {reason}"
                    return
        except Exception as exc:
            if not self.stop_event.is_set():
                self.result.error = f"{type(exc).__name__}: {exc}"
        finally:
            self.ready_event.set()
            self.close_socket()


# ---------------------------------------------------------------------------
# Helpers: stats, hardware metadata, procfs, state generation
# ---------------------------------------------------------------------------

def percentile(sorted_vals: List[float], p: float) -> Optional[float]:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    rank = (p / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    frac = rank - lo
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac


def summarize_ms(values: List[float]) -> Dict[str, Any]:
    if not values:
        return {"p50": None, "p99": None, "max": None, "mean": None, "samples": 0}
    sv = sorted(values)
    return {
        "p50": round(percentile(sv, 50.0) or 0.0, 3),
        "p99": round(percentile(sv, 99.0) or 0.0, 3),
        "max": round(sv[-1], 3),
        "mean": round(sum(sv) / len(sv), 3),
        "samples": len(sv),
    }


def summarize_ticks_us(values_us: List[int]) -> Dict[str, Any]:
    values_ms = [v / 1000.0 for v in values_us]
    summary = summarize_ms(values_ms)
    summary["over_50ms"] = sum(1 for v in values_us if v > 50000)
    return summary


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def read_proc_memory_mb(pid: int) -> Tuple[Optional[float], Optional[float]]:
    """Return (VmRSS_MB, VmHWM_MB) from /proc/<pid>/status."""
    rss_kb: Optional[int] = None
    hwm_kb: Optional[int] = None
    try:
        with open(f"/proc/{pid}/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        rss_kb = int(parts[1])
                elif line.startswith("VmHWM:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        hwm_kb = int(parts[1])
    except OSError:
        return None, None
    rss_mb = round(rss_kb / 1024.0, 2) if rss_kb is not None else None
    hwm_mb = round(hwm_kb / 1024.0, 2) if hwm_kb is not None else None
    return rss_mb, hwm_mb


def collect_metadata(repo_root: Path, binary_path: Path) -> Dict[str, Any]:
    cpu_model = "unknown"
    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("model name") or line.startswith("Hardware"):
                    cpu_model = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass

    total_ram_mb: Optional[float] = None
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    total_ram_mb = round(kb / 1024.0, 1)
                    break
    except OSError:
        pass

    def run_cmd(cmd: List[str]) -> str:
        try:
            r = subprocess.run(
                cmd, cwd=str(repo_root), capture_output=True, text=True, timeout=5
            )
            if r.returncode == 0:
                return r.stdout.strip()
        except Exception:
            pass
        return "unavailable"

    git_sha = run_cmd(["git", "rev-parse", "HEAD"])
    git_short = git_sha[:12] if git_sha != "unavailable" else "unavailable"
    git_dirty = False
    try:
        r = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=5,
        )
        git_dirty = bool(r.stdout.strip())
    except Exception:
        pass

    cargo_rattle_ver = run_cmd(["cargo-rattle", "--version"])
    if cargo_rattle_ver == "unavailable":
        alt = Path.home() / "workspace/rattle-exp/rattle-home/bin/cargo-rattle"
        if alt.exists():
            cargo_rattle_ver = run_cmd([str(alt), "--version"])

    bin_size_bytes: Optional[int] = None
    try:
        bin_size_bytes = binary_path.stat().st_size
    except OSError:
        pass

    return {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cpu_model": cpu_model,
        "logical_cores": os.cpu_count(),
        "total_ram_mb": total_ram_mb,
        "os_kernel": platform.platform(),
        "python_version": platform.python_version(),
        "git_commit": git_sha,
        "git_commit_short": git_short,
        "git_dirty": git_dirty,
        "cargo_rattle_version": cargo_rattle_ver,
        "binary_path": str(binary_path),
        "binary_size_bytes": bin_size_bytes,
    }


def generate_edits_state_file(state_path: Path, edit_count: int) -> Dict[str, Any]:
    """Deterministically generate `aura-rattle-state.txt` matching `load_state`.

    Format verified against `src/main.rt` (`load_state`):
        E <dim> <x> <y> <z> <state>
    Uses benign solid block states (stone, cobblestone, planks, gold, bricks)
    and guarantees mathematically unique `(x, y, z)` coordinates spread across
    both near-spawn chunks and far chunks (`x, z` spanning `-2000..1980`).
    """
    if edit_count <= 0:
        return {"requested": 0, "written": 0, "unique_chunks": 0}

    palette = (1 << 4, 4 << 4, 5 << 4, 41 << 4, 45 << 4)  # stone, cobble, planks, gold, bricks
    near_target = min(500, edit_count)
    chunks_seen = set()
    written = 0

    with open(state_path, "w", encoding="utf-8", buffering=1024 * 1024) as f:
        f.write("WORLDGEN 2\n")
        # 1) Near-spawn edits in y=80..84 (disjoint from far y=60..63), x/z in -32..31
        for i in range(near_target):
            lx = (i % 16) * 4 - 30
            lz = ((i // 16) % 16) * 4 - 30
            y = 80 + (i // 256)
            state = palette[i % len(palette)]
            f.write(f"E 0 {lx} {y} {lz} {state}\n")
            chunks_seen.add((lx >> 4, lz >> 4))
            written += 1

        # 2) Far/wide-spread edits across -2000..1980 (step 20 blocks -> distinct chunks)
        far_target = edit_count - near_target
        for i in range(far_target):
            ix = i % 200
            iz = (i // 200) % 200
            iy = i // 40000
            x = (ix - 100) * 20
            z = (iz - 100) * 20
            y = 60 + iy
            state = palette[(i + 1) % len(palette)]
            f.write(f"E 0 {x} {y} {z} {state}\n")
            chunks_seen.add((x >> 4, z >> 4))
            written += 1

    return {
        "requested": edit_count,
        "written": written,
        "unique_chunks": len(chunks_seen),
        "file_bytes": state_path.stat().st_size,
    }


BENCH_TICK_RE = re.compile(r"\[bench_tick\]\s+tick=(\d+)\s+us=(\d+)")
BENCH_STATE_RE = re.compile(
    r"\[bench_state\]\s+edits_ow=(\d+)\s+edits_nether=(\d+)\s+edits_end=(\d+)"
)


def parse_tick_log(log_path: Path, start_offset: int = 0) -> Tuple[List[int], int]:
    """Read tick microseconds from `log_path` starting at byte offset."""
    if not log_path.exists():
        return [], start_offset
    vals: List[int] = []
    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        f.seek(start_offset)
        for line in f:
            m = BENCH_TICK_RE.search(line)
            if m:
                vals.append(int(m.group(2)))
        end_offset = f.tell()
    return vals, end_offset


def wait_for_server_ready(
    proc: subprocess.Popen[str], port: int, stderr_lines: List[str], timeout_s: float = 120.0
) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                # Also wait briefly for load_state -> [bench_state] line to appear
                if any(BENCH_STATE_RE.search(ln) for ln in stderr_lines):
                    return True
                # Give server a moment to flush stderr
                time.sleep(0.1)
                if any(BENCH_STATE_RE.search(ln) for ln in stderr_lines):
                    return True
                return True
        except OSError:
            time.sleep(0.1)
    return False


def wait_for_bench_state(
    stderr_lines: List[str], stderr_lock: threading.Lock, timeout_s: float = 5.0
) -> Optional[Dict[str, int]]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        with stderr_lock:
            for ln in stderr_lines:
                m = BENCH_STATE_RE.search(ln)
                if m:
                    return {
                        "edits_ow": int(m.group(1)),
                        "edits_nether": int(m.group(2)),
                        "edits_end": int(m.group(3)),
                    }
        time.sleep(0.05)
    return None


# ---------------------------------------------------------------------------
# Scenario runner
# ---------------------------------------------------------------------------

def run_scenario(
    binary_path: Path,
    players: int,
    edits: int,
    duration_s: float,
    login_timeout_s: float,
    login_stagger_ms: float,
    view_distance: int,
) -> Dict[str, Any]:
    label = f"{players}p_{edits}e"
    print(f"\n=== Scenario {label}: players={players}, edits={edits}, duration={duration_s}s ===", flush=True)

    with tempfile.TemporaryDirectory(prefix=f"rc40_{label}_") as tmp:
        tmp_path = Path(tmp)
        port = find_free_port()
        tick_log = tmp_path / "bench_ticks.log"

        props = (
            f"server-port={port}\n"
            f"max-players={max(200, players + 10)}\n"
            f"view-distance={view_distance}\n"
            f"online-mode=false\n"
            f"pvp=true\n"
            f"spawn-monsters=true\n"
            f"level-seed=12345\n"
        )
        (tmp_path / "server.properties").write_text(props, encoding="utf-8")

        gen_t0 = time.monotonic()
        state_gen = generate_edits_state_file(tmp_path / "aura-rattle-state.txt", edits)
        gen_s = time.monotonic() - gen_t0
        if edits > 0:
            print(
                f"  generated {state_gen['written']} edits across {state_gen['unique_chunks']} chunks "
                f"({state_gen.get('file_bytes', 0) / 1024:.1f} KiB) in {gen_s:.2f}s",
                flush=True,
            )

        env = os.environ.copy()
        env["RATTLECRAFT_BENCH_TICKS"] = "1"
        env["RATTLECRAFT_BENCH_LOG"] = str(tick_log)

        proc: Optional[subprocess.Popen[str]] = None
        stderr_lines: List[str] = []
        stderr_lock = threading.Lock()
        bots: List[BotThread] = []
        stop_event = threading.Event()

        def drain_stderr(p: subprocess.Popen[str]) -> None:
            assert p.stderr is not None
            for line in p.stderr:
                with stderr_lock:
                    if len(stderr_lines) < 500:
                        stderr_lines.append(line.rstrip("\n"))

        try:
            start_t0 = time.monotonic()
            proc = subprocess.Popen(
                [str(binary_path), str(port)],
                cwd=str(tmp_path),
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
            drain_thread = threading.Thread(target=drain_stderr, args=(proc,), daemon=True)
            drain_thread.start()

            if not wait_for_server_ready(proc, port, stderr_lines, timeout_s=120.0):
                rc = proc.poll()
                with stderr_lock:
                    tail = stderr_lines[-10:]
                return {
                    "players": players,
                    "edits": edits,
                    "status": "server_start_failed",
                    "exit_code": rc,
                    "stderr_tail": tail,
                }

            startup_s = time.monotonic() - start_t0
            loaded_state = wait_for_bench_state(stderr_lines, stderr_lock, timeout_s=10.0)
            idle_rss_mb, idle_hwm_mb = read_proc_memory_mb(proc.pid)
            print(
                f"  server ready in {startup_s:.2f}s (pid={proc.pid}, port={port}, "
                f"loaded_edits={loaded_state}, idle_rss={idle_rss_mb} MiB)",
                flush=True,
            )

            # Launch bot clients
            ready_events = [threading.Event() for _ in range(players)]
            login_phase_start = time.monotonic()
            for i in range(players):
                bot = BotThread(
                    idx=i,
                    host="127.0.0.1",
                    port=port,
                    start_delay_s=(i * login_stagger_ms) / 1000.0,
                    stop_event=stop_event,
                    ready_event=ready_events[i],
                    login_timeout_s=login_timeout_s,
                )
                bots.append(bot)
                bot.start()

            # Wait for all bots to finish login (or hit timeout/error)
            wait_deadline = login_phase_start + login_timeout_s + (players * login_stagger_ms / 1000.0) + 5.0
            for ev in ready_events:
                rem = max(0.0, wait_deadline - time.monotonic())
                ev.wait(timeout=rem)

            login_phase_end = time.monotonic()
            login_phase_s = max(0.001, login_phase_end - login_phase_start)

            # Snapshot at start of steady-state window
            steady_start = time.monotonic()
            tick_offset_steady_start = tick_log.stat().st_size if tick_log.exists() else 0
            bot_snaps_start = [b.result.counter.snapshot() for b in bots]
            chunks_at_steady_start = sum(b.result.total_chunks for b in bots)

            # Steady-state measurement with memory sampling
            rss_samples: List[float] = []
            hwm_max: Optional[float] = None
            steady_deadline = steady_start + duration_s
            while time.monotonic() < steady_deadline:
                if proc.poll() is not None:
                    break
                r_mb, h_mb = read_proc_memory_mb(proc.pid)
                if r_mb is not None:
                    rss_samples.append(r_mb)
                if h_mb is not None and (hwm_max is None or h_mb > hwm_max):
                    hwm_max = h_mb
                sleep_s = min(0.5, max(0.0, steady_deadline - time.monotonic()))
                if sleep_s > 0:
                    time.sleep(sleep_s)

            steady_end = time.monotonic()
            steady_s = max(0.001, steady_end - steady_start)
            total_session_s = max(0.001, steady_end - login_phase_start)

            bot_snaps_end = [b.result.counter.snapshot() for b in bots]
            end_rss_mb, end_hwm_mb = read_proc_memory_mb(proc.pid)
            if end_rss_mb is not None:
                rss_samples.append(end_rss_mb)
            if end_hwm_mb is not None and (hwm_max is None or end_hwm_mb > hwm_max):
                hwm_max = end_hwm_mb

            # Give tick logger up to 1.2s to flush buffered lines (flushes every 20 ticks = 1s)
            time.sleep(1.2)
            all_ticks_us, _ = parse_tick_log(tick_log, 0)
            steady_ticks_us, _ = parse_tick_log(tick_log, tick_offset_steady_start)

            # Stop bots cleanly
            stop_event.set()
            for b in bots:
                b.close_socket()
            for b in bots:
                b.join(timeout=2.0)

            # Collect bot stats
            login_ok = [b.result for b in bots if b.result.login_complete]
            login_fail = [b.result for b in bots if not b.result.login_complete]
            errors: Dict[str, int] = {}
            for r in login_fail:
                key = r.error or "unknown error"
                errors[key] = errors.get(key, 0) + 1
            post_login_errors = [r.error for r in login_ok if r.error]

            login_ms_vals = [r.login_ms for r in login_ok if r.login_ms is not None]
            join_ms_vals = [r.join_game_ms for r in login_ok if r.join_game_ms is not None]
            first_chunk_vals = [r.first_chunk_ms for r in login_ok if r.first_chunk_ms is not None]
            initial_chunks_vals = [r.initial_chunks for r in login_ok]
            total_chunks_all = sum(b.result.total_chunks for b in bots)
            steady_chunks = total_chunks_all - chunks_at_steady_start

            steady_rx = sum(e[0] - s[0] for s, e in zip(bot_snaps_start, bot_snaps_end))
            steady_tx = sum(e[1] - s[1] for s, e in zip(bot_snaps_start, bot_snaps_end))
            login_rx = sum(s[0] for s in bot_snaps_start)
            login_tx = sum(s[1] for s in bot_snaps_start)
            total_rx = sum(e[0] for e in bot_snaps_end)
            total_tx = sum(e[1] for e in bot_snaps_end)

            active_clients = max(1, len(login_ok))
            s2c_kbps_total = (steady_rx * 8.0 / 1000.0) / steady_s
            c2s_kbps_total = (steady_tx * 8.0 / 1000.0) / steady_s
            total_session_s2c_kbps = (total_rx * 8.0 / 1000.0) / total_session_s
            login_burst_s2c_kbps = (login_rx * 8.0 / 1000.0) / login_phase_s

            tick_summary_all = summarize_ticks_us(all_ticks_us)
            tick_summary_steady = summarize_ticks_us(steady_ticks_us)
            login_summary = summarize_ms(login_ms_vals)
            login_summary["ok_count"] = len(login_ok)
            login_summary["fail_count"] = len(login_fail)
            if errors:
                login_summary["errors"] = errors
            if post_login_errors:
                login_summary["post_login_disconnects"] = len(post_login_errors)

            result: Dict[str, Any] = {
                "players": players,
                "edits": edits,
                "status": "ok" if len(login_fail) == 0 else "partial",
                "startup_s": round(startup_s, 3),
                "state_gen": state_gen,
                "loaded_state": loaded_state,
                "login_phase_s": round(login_phase_s, 3),
                "steady_state_s": round(steady_s, 3),
                "server_exit_during_run": proc.poll(),
                "tick_ms": tick_summary_steady if tick_summary_steady["samples"] > 0 else tick_summary_all,
                "tick_ms_all": tick_summary_all,
                "memory_mb": {
                    "idle_rss_mb": idle_rss_mb,
                    "rss_mb": end_rss_mb,
                    "rss_avg_mb": round(sum(rss_samples) / len(rss_samples), 2) if rss_samples else None,
                    "hwm_peak_mb": hwm_max,
                },
                "login_ms": login_summary,
                "join_game_ms": summarize_ms(join_ms_vals),
                "chunks": {
                    "avg_initial_chunks_per_client": round(
                        sum(initial_chunks_vals) / len(initial_chunks_vals), 2
                    ) if initial_chunks_vals else 0.0,
                    "total_chunks": total_chunks_all,
                    "steady_state_chunks": steady_chunks,
                    "chunks_per_sec": round(total_chunks_all / total_session_s, 2),
                    "login_chunks_per_sec": round(chunks_at_steady_start / login_phase_s, 2),
                    "avg_time_to_first_chunk_ms": round(
                        sum(first_chunk_vals) / len(first_chunk_vals), 2
                    ) if first_chunk_vals else None,
                },
                "bandwidth": {
                    "server_to_client_kbps_total": round(s2c_kbps_total, 2),
                    "server_to_client_kbps_per_client": round(s2c_kbps_total / active_clients, 2),
                    "client_to_server_kbps_total": round(c2s_kbps_total, 2),
                    "login_burst_s2c_kbps_total": round(login_burst_s2c_kbps, 2),
                    "total_session_s2c_kbps_total": round(total_session_s2c_kbps, 2),
                    "steady_rx_bytes": steady_rx,
                    "steady_tx_bytes": steady_tx,
                    "login_rx_bytes": login_rx,
                    "login_tx_bytes": login_tx,
                    "total_rx_bytes": total_rx,
                    "total_tx_bytes": total_tx,
                },
                "keepalives_replied": sum(b.result.keepalives_replied for b in bots),
                "teleports_confirmed": sum(b.result.teleports_confirmed for b in bots),
            }

            t_m = result["tick_ms"]
            print(
                f"  done: login={len(login_ok)}/{players} (p50={login_summary['p50']}ms, max={login_summary['max']}ms) "
                f"| tick p50={t_m['p50']}ms p99={t_m['p99']}ms max={t_m['max']}ms (>50ms={t_m['over_50ms']}, n={t_m['samples']}) "
                f"| rss={end_rss_mb}MiB hwm={hwm_max}MiB "
                f"| chunks={total_chunks_all} ({result['chunks']['login_chunks_per_sec']}/s login) "
                f"| bw steady s2c={result['bandwidth']['server_to_client_kbps_total']}kbps "
                f"(login burst={result['bandwidth']['login_burst_s2c_kbps_total']}kbps)",
                flush=True,
            )
            if errors:
                print(f"  login errors: {errors}", flush=True)
            return result

        finally:
            stop_event.set()
            for b in bots:
                b.close_socket()
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=3.0)
                except OSError:
                    pass


# ---------------------------------------------------------------------------
# Report formatting
# ---------------------------------------------------------------------------

def fmt(val: Any, suffix: str = "") -> str:
    if val is None:
        return "n/a"
    return f"{val}{suffix}"


def render_markdown(report: Dict[str, Any]) -> str:
    meta = report["metadata"]
    cfg = report["config"]
    lines: List[str] = []
    lines.append("# RattleCraft v26 Benchmark Baseline (RC-40)")
    lines.append("")
    lines.append(f"- **Commit**: `{meta['git_commit']}` (dirty: `{meta['git_dirty']}`)")
    lines.append(f"- **Timestamp (UTC)**: `{meta['timestamp_utc']}`")
    lines.append(f"- **CPU**: {meta['cpu_model']} ({meta['logical_cores']} logical cores)")
    lines.append(f"- **RAM**: {fmt(meta['total_ram_mb'], ' MiB')}")
    lines.append(f"- **OS/Kernel**: `{meta['os_kernel']}`")
    lines.append(f"- **Python**: `{meta['python_version']}`")
    lines.append(f"- **Toolchain**: `{meta['cargo_rattle_version']}`")
    lines.append(f"- **Binary**: `{meta['binary_path']}` ({fmt(meta['binary_size_bytes'], ' bytes')})")
    lines.append(
        f"- **Config**: players=`{cfg['players']}`, edits=`{cfg['edits']}`, "
        f"steady_duration=`{cfg['duration_s']}s`, login_timeout=`{cfg['login_timeout_s']}s`, "
        f"login_stagger=`{cfg['login_stagger_ms']}ms`, view_distance=`{cfg['view_distance']}`"
    )
    lines.append("")
    lines.append("## Reproduce")
    lines.append("")
    lines.append("```bash")
    lines.append(
        "python3 bench/run_benchmark.py "
        "--out-json docs/benchmarks/v26-baseline.json "
        "--out-md docs/benchmarks/v26-baseline.md"
    )
    lines.append("```")
    lines.append("")
    lines.append("## Summary Table")
    lines.append("")
    lines.append(
        "| Players | Edits (loaded) | Login OK | Login p50/p99/max (ms) | "
        "Tick p50/p99/max (ms) | >50ms | RSS / Peak HWM (MiB) | "
        "Avg Init Chunks | First Chunk (ms) | Login Chunks/s | "
        "Steady S2C kbps (total/cli) | Steady C2S kbps | Login Burst S2C kbps |"
    )
    lines.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")

    notes: List[str] = []
    for sc in report["scenarios"]:
        if sc.get("status") == "server_start_failed":
            lines.append(
                f"| {sc['players']} | {sc['edits']} | FAIL (server start) | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |"
            )
            notes.append(f"- `{sc['players']}p / {sc['edits']}e`: server failed to start (exit={sc.get('exit_code')})")
            continue
        ls = sc["login_ms"]
        ts = sc["tick_ms"]
        ms = sc["memory_mb"]
        cs = sc["chunks"]
        bw = sc["bandwidth"]
        loaded_ow = sc["loaded_state"]["edits_ow"] if sc.get("loaded_state") else "n/a"
        lines.append(
            f"| {sc['players']} "
            f"| {sc['edits']} ({loaded_ow}) "
            f"| {ls['ok_count']}/{sc['players']} "
            f"| {fmt(ls['p50'])} / {fmt(ls['p99'])} / {fmt(ls['max'])} "
            f"| {fmt(ts['p50'])} / {fmt(ts['p99'])} / {fmt(ts['max'])} "
            f"| {ts['over_50ms']}/{ts['samples']} "
            f"| {fmt(ms['rss_mb'])} / {fmt(ms['hwm_peak_mb'])} "
            f"| {cs['avg_initial_chunks_per_client']} "
            f"| {fmt(cs['avg_time_to_first_chunk_ms'])} "
            f"| {cs['login_chunks_per_sec']} "
            f"| {bw['server_to_client_kbps_total']} / {bw['server_to_client_kbps_per_client']} "
            f"| {bw['client_to_server_kbps_total']} "
            f"| {bw['login_burst_s2c_kbps_total']} |"
        )
        if ls.get("errors"):
            notes.append(f"- `{sc['players']}p / {sc['edits']}e` login errors: `{ls['errors']}`")
        if ls.get("post_login_disconnects"):
            notes.append(f"- `{sc['players']}p / {sc['edits']}e` post-login disconnects: {ls['post_login_disconnects']}")
        if sc.get("server_exit_during_run") is not None:
            notes.append(f"- `{sc['players']}p / {sc['edits']}e` server exited during run with code `{sc['server_exit_during_run']}`")

    lines.append("")
    lines.append("## Methodology Notes")
    lines.append("")
    lines.append("- **Tick timing**: Opt-in telemetry inside `world_tick` enabled via `RATTLECRAFT_BENCH_TICKS=1` and written to `RATTLECRAFT_BENCH_LOG`. Measures full tick body before the 50 ms sleep (`tick_start.elapsed().as_micros()`). Table shows steady-state window ticks (after login burst). Full run including login burst is stored under `tick_ms_all` in JSON.")
    lines.append("- **Edits generation**: Deterministic `aura-rattle-state.txt` (`E 0 x y z state`) with 500 edits near spawn (`y=80..84`) and remaining edits spread across `-2000..1980` (`step=20`, `y=60..62`) using benign solid blocks (stone, cobblestone, planks, gold, bricks). Verified end-to-end via `[bench_state] edits_ow=<n>` logged immediately after `load_state`.")
    lines.append("- **Login latency**: Measured from TCP connect start to receipt of `0x08` Player Position And Look (after `0x01` Join Game and the initial 5×5 chunk burst at `view-distance=2`). Bots respond to `0x00` Keep Alive and confirm `0x08` with `0x06`.")
    lines.append("- **Bandwidth**: Real TCP wire bytes (including VarInt framing and zlib compression). Steady-state columns cover the quiet post-login window; `Login Burst S2C kbps` covers the login + initial chunk burst window.")
    lines.append("- **Memory**: `VmRSS` (end of steady state) and `VmHWM` (kernel peak RSS) from `/proc/<pid>/status`.")
    if notes:
        lines.append("")
        lines.append("## Failures / Anomalies")
        lines.append("")
        lines.extend(notes)
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def parse_int_list(raw: str) -> List[int]:
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="RattleCraft protocol-47 benchmark harness (RC-40)")
    parser.add_argument(
        "--bin",
        default=os.environ.get("RATTLECRAFT_BIN", str(repo_root / "target/release/aura_rattle")),
        help="Path to aura_rattle server binary",
    )
    parser.add_argument("--players", default=None, help="Comma-separated player counts (default: 1,25,50,100)")
    parser.add_argument("--edits", default=None, help="Comma-separated edit counts (default: 0,100000)")
    parser.add_argument("--duration", type=float, default=None, help="Steady-state duration in seconds (default: 10)")
    parser.add_argument("--login-timeout", type=float, default=90.0, help="Per-bot login timeout in seconds (default: 90)")
    parser.add_argument("--login-stagger-ms", type=float, default=10.0, help="Stagger between bot connection starts in ms (default: 10)")
    parser.add_argument("--view-distance", type=int, default=2, help="server.properties view-distance (default: 2)")
    parser.add_argument("--quick", action="store_true", help="Fast mode: players=1,25 edits=0,100000 duration=5")
    parser.add_argument("--out-json", default=None, help="Write JSON report to PATH")
    parser.add_argument("--out-md", default=None, help="Write Markdown report to PATH")
    args = parser.parse_args()

    binary_path = Path(args.bin).resolve()
    if not binary_path.exists():
        print(f"ERROR: server binary not found at {binary_path}", file=sys.stderr)
        return 2

    if args.quick:
        players_list = parse_int_list(args.players) if args.players else [1, 25]
        edits_list = parse_int_list(args.edits) if args.edits else [0, 100000]
        duration_s = args.duration if args.duration is not None else 5.0
    else:
        players_list = parse_int_list(args.players) if args.players else [1, 25, 50, 100]
        edits_list = parse_int_list(args.edits) if args.edits else [0, 100000]
        duration_s = args.duration if args.duration is not None else 10.0

    metadata = collect_metadata(repo_root, binary_path)
    print(
        f"RattleCraft Benchmark (commit={metadata['git_commit_short']}, "
        f"cpu={metadata['cpu_model']}, cores={metadata['logical_cores']}, ram={metadata['total_ram_mb']} MiB)",
        flush=True,
    )

    scenarios: List[Dict[str, Any]] = []
    for edits in edits_list:
        for players in players_list:
            sc = run_scenario(
                binary_path=binary_path,
                players=players,
                edits=edits,
                duration_s=duration_s,
                login_timeout_s=args.login_timeout,
                login_stagger_ms=args.login_stagger_ms,
                view_distance=args.view_distance,
            )
            scenarios.append(sc)

    report: Dict[str, Any] = {
        "metadata": metadata,
        "config": {
            "players": players_list,
            "edits": edits_list,
            "duration_s": duration_s,
            "login_timeout_s": args.login_timeout,
            "login_stagger_ms": args.login_stagger_ms,
            "view_distance": args.view_distance,
        },
        "scenarios": scenarios,
    }

    md = render_markdown(report)
    if args.out_json:
        out_json = Path(args.out_json)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"\nWrote JSON report: {out_json}", flush=True)
    if args.out_md:
        out_md = Path(args.out_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(md, encoding="utf-8")
        print(f"Wrote Markdown report: {out_md}", flush=True)
    if not args.out_json and not args.out_md:
        print("\n" + md)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
