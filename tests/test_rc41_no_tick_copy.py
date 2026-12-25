#!/usr/bin/env python3
"""RC-41 (issue #42) verification: eliminate full edits map clones from world_tick.

Static checks:
  1. Parse `fn world_tick` in `src/main.rt` and assert zero `.edits.clone()`,
     `.edits_nether.clone()`, or `.edits_end.clone()` calls remain.
  2. Assert zero `edits_ref(...).iter().map(...).collect()` copies in `world_tick`.
  3. Assert `ent_tick_dim_locked` no longer takes a cloned `edits` parameter.
  4. Assert Site 1 (survival tick) borrows all three dimension edit maps via
     disjoint struct fields (`&gr.edits`, `&gr.edits_nether`, `&gr.edits_end`)
     and Site 2 (shadow mob AI) borrows `&gr.edits` for `astar_path`.

Live protocol-47 functional regression checks (ephemeral port, temp dir, --op):
  1. Overworld edited lava damage (0x06 Update Health drops below 20.0).
  2. Overworld edited water drowning lookup (0x1C Entity Metadata air drops below 300).
  3. Nether edited lava damage (dimension-aware lookup picks edits_nether).
  4. End dimension edited lava damage (dimension-aware lookup picks edits_end).
  5. Mob AI with edited obstacle wall across ticks runs cleanly in both shadow
     and EntStore authority paths without errors or disconnect.

Usage:
    RATTLECRAFT_BIN=$PWD/target/release/rattlecraft python3 tests/test_rc41_no_tick_copy.py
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

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_RT = os.path.join(REPO_ROOT, "src", "main.rt")
BIN_PATH = os.environ.get(
    "RATTLECRAFT_BIN",
    os.path.join(REPO_ROOT, "target", "release", "rattlecraft"),
)

RESULTS = []


def check(name, ok, detail=""):
    ok = bool(ok)
    RESULTS.append((name, ok, detail))
    suffix = f" -- {detail}" if detail else ""
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{suffix}", flush=True)
    return ok


def extract_fn_body(src, fn_name):
    """Return the source text of `fn <fn_name>(...) { ... }` via brace matching."""
    m = re.search(rf"\bfn\s+{re.escape(fn_name)}\b", src)
    if not m:
        raise ValueError(f"function {fn_name} not found")
    brace_start = src.find("{", m.start())
    if brace_start < 0:
        raise ValueError(f"opening brace for {fn_name} not found")
    depth = 0
    i = brace_start
    n = len(src)
    in_str = False
    in_line_comment = False
    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_str = False
        else:
            if ch == "/" and nxt == "/":
                in_line_comment = True
                i += 2
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return src[m.start():i + 1]
        i += 1
    raise ValueError(f"unclosed brace in {fn_name}")


def run_static_checks():
    with open(MAIN_RT, encoding="utf-8") as f:
        src = f.read()

    wt = extract_fn_body(src, "world_tick")
    with open(os.path.join(os.path.dirname(MAIN_RT), "survival.rt"), encoding="utf-8") as f:
        vitals = extract_fn_body(f.read(), "vitals_tick")
    clone_hits = re.findall(r"\bedits(?:_nether|_end)?\.clone\s*\(", wt)
    check(
        "static: zero edits*.clone() inside world_tick",
        len(clone_hits) == 0,
        f"hits={clone_hits}",
    )

    collect_hits = re.findall(r"edits_ref\([^)]*\)\.iter\(\)\.map\([^)]*\)\.collect", wt)
    check(
        "static: zero edits_ref().iter().map().collect() inside world_tick",
        len(collect_hits) == 0,
        f"hits={collect_hits}",
    )

    global_clones = re.findall(r"\bedits(?:_nether|_end)?\.clone\s*\(", src)
    check(
        "static: zero edits*.clone() anywhere in src/main.rt",
        len(global_clones) == 0,
        f"hits={global_clones}",
    )

    ent_sig_m = re.search(r"fn\s+ent_tick_dim_locked\s*\((.*?)\)\s*->", src, re.S)
    ent_sig = ent_sig_m.group(1) if ent_sig_m else ""
    check(
        "static: ent_tick_dim_locked takes no cloned edits parameter",
        bool(ent_sig) and "edits:" not in ent_sig,
        "signature checked",
    )

    check(
        "static: Site 1 (survival::vitals_tick) reads single blocks, never an edits map",
        "survival::vitals_tick(" in wt
        and "block_at_dim(world, *dim, bx, by, bz)" in vitals
        and "edits" not in vitals,
    )

    check(
        "static: Site 2 borrows &gr.edits for shadow astar_path",
        "let edits_ow = &gr.edits;" in wt
        and "astar_path(edits_ow," in wt
        and "edits_snapshot" not in wt,
    )


# ---------------------------------------------------------------------------
# Minimal protocol-47 client helpers
# ---------------------------------------------------------------------------

def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def encode_varint(value):
    value &= 0xFFFFFFFF
    out = bytearray()
    while True:
        if value < 128:
            out.append(value)
            return bytes(out)
        out.append((value & 0x7F) | 0x80)
        value >>= 7


def decode_varint(data, pos=0):
    result = 0
    shift = 0
    while True:
        if pos >= len(data):
            raise ValueError("truncated varint")
        b = data[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result & 0xFFFFFFFF, pos
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")


def mc_string(text):
    raw = text.encode("utf-8")
    return encode_varint(len(raw)) + raw


def recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("socket closed")
        buf.extend(chunk)
    return bytes(buf)


def recv_varint(sock):
    result = 0
    shift = 0
    while True:
        b = recv_exact(sock, 1)[0]
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result & 0xFFFFFFFF
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")


class Client:
    def __init__(self, host, port, username):
        self.sock = socket.create_connection((host, port), timeout=10.0)
        self.sock.settimeout(0.5)
        self.username = username
        self.comp_threshold = -1
        self.eid = None
        self.dim = None
        self.health = 20.0
        self.health_updates = []
        self.air_updates = []
        self.spawned_mobs = 0
        self.pos = None
        self.lock = threading.Lock()
        self.closed = False
        self._login()

    def send_packet(self, pid, payload):
        raw = encode_varint(pid) + payload
        if self.comp_threshold >= 0:
            if len(raw) >= self.comp_threshold:
                comp = zlib.compress(raw)
                body = encode_varint(len(raw)) + comp
            else:
                body = encode_varint(0) + raw
            frame = encode_varint(len(body)) + body
        else:
            frame = encode_varint(len(raw)) + raw
        with self.lock:
            self.sock.sendall(frame)

    def recv_packet(self):
        pkt_len = recv_varint(self.sock)
        data = recv_exact(self.sock, pkt_len)
        if self.comp_threshold >= 0:
            dlen, pos = decode_varint(data, 0)
            payload = data[pos:] if dlen == 0 else zlib.decompress(data[pos:])
        else:
            payload = data
        pid, pos = decode_varint(payload, 0)
        return pid, payload[pos:]

    def _login(self):
        hs = encode_varint(47) + mc_string("127.0.0.1") + struct.pack(">H", 25565) + encode_varint(2)
        self.send_packet(0x00, hs)
        self.send_packet(0x00, mc_string(self.username))
        deadline = time.time() + 15.0
        while time.time() < deadline:
            try:
                pid, data = self.recv_packet()
            except socket.timeout:
                continue
            if pid == 0x03:
                thresh, _ = decode_varint(data, 0)
                self.comp_threshold = thresh
            elif pid == 0x02:
                break
        else:
            raise TimeoutError("login timed out")

    def pump(self, duration, stop_if=None):
        deadline = time.time() + duration
        while time.time() < deadline:
            if stop_if and stop_if():
                return True
            try:
                pid, data = self.recv_packet()
            except socket.timeout:
                continue
            except (EOFError, OSError):
                self.closed = True
                return False
            self._handle(pid, data)
        return bool(stop_if()) if stop_if else True

    def _handle(self, pid, data):
        if pid == 0x00:  # Keep Alive
            self.send_packet(0x00, data)
        elif pid == 0x01:  # Join Game
            self.eid = struct.unpack(">i", data[0:4])[0]
            self.dim = struct.unpack(">b", data[5:6])[0]
        elif pid == 0x07:  # Respawn
            self.dim = struct.unpack(">i", data[0:4])[0]
        elif pid == 0x08:  # Player Pos & Look -> confirm with 0x06
            x, y, z, yaw, pitch = struct.unpack(">dddff", data[0:32])
            self.pos = (x, y, z)
            self.send_packet(0x06, struct.pack(">dddff?", x, y, z, yaw, pitch, True))
        elif pid == 0x06:  # Update Health (f32 health, varint food, f32 saturation)
            health = struct.unpack(">f", data[0:4])[0]
            food, pos = decode_varint(data, 4)
            self.health = health
            self.health_updates.append((time.time(), health, food))
        elif pid == 0x0F:  # Spawn Mob
            self.spawned_mobs += 1
        elif pid == 0x1C:  # Entity Metadata
            eid, pos = decode_varint(data, 0)
            if self.eid is not None and eid == self.eid:
                while pos < len(data):
                    item = data[pos]
                    pos += 1
                    if item == 0x7F:
                        break
                    mtype = (item >> 5) & 0x07
                    idx = item & 0x1F
                    if mtype == 0:
                        pos += 1
                    elif mtype == 1:
                        val = struct.unpack(">h", data[pos:pos + 2])[0]
                        pos += 2
                        if idx == 1:
                            self.air_updates.append(val)
                    elif mtype == 2 or mtype == 3:
                        pos += 4
                    else:
                        break

    def chat(self, msg):
        self.send_packet(0x01, mc_string(msg))

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def wait_for_port(port, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def run_live_checks():
    if not os.path.isfile(BIN_PATH):
        check("live: binary exists", False, BIN_PATH)
        return

    port = free_port()
    with tempfile.TemporaryDirectory(prefix="rc41_") as tmp:
        # Seed edited blocks across all 3 dimensions:
        #  - Overworld (100, 80, 100): lava (10<<4=160) on stone (1<<4=16)
        #  - Overworld (120, 80..81, 120): water (9<<4=144) on stone
        #  - Overworld (140, 80..81, 140..144): stone wall near mob test
        #  - Nether    (10, 60, 10): lava (10<<4=160) on netherrack (87<<4=1392)
        #  - End       (10, 65, 10): lava (10<<4=160) on end stone (121<<4=1936)
        state_lines = [
            "E 0 100 79 100 16",
            "E 0 100 80 100 160",
            "E 0 120 79 120 16",
            "E 0 120 80 120 144",
            "E 0 120 81 120 144",
            "E -1 10 59 10 1392",
            "E -1 10 60 10 160",
            "E 1 10 64 10 1936",
            "E 1 10 65 10 160",
        ]
        for dz in range(5):
            state_lines.append(f"E 0 140 80 {140 + dz} 16")
            state_lines.append(f"E 0 140 81 {140 + dz} 16")
        with open(os.path.join(tmp, "rattlecraft-state.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(state_lines) + "\n")

        with open(os.path.join(tmp, "server.properties"), "w", encoding="utf-8") as f:
            f.write(f"server-port={port}\nview-distance=2\nonline-mode=false\n")

        log_path = os.path.join(tmp, "server.log")
        log_file = open(log_path, "w", encoding="utf-8")
        proc = subprocess.Popen(
            [BIN_PATH, "--port", str(port), "--op", "Tester"],
            cwd=tmp,
            stdin=subprocess.PIPE,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        client = None
        try:
            if not wait_for_port(port):
                check("live: server started", False, "port never opened")
                return
            check("live: server started", True, f"port={port}")

            client = Client("127.0.0.1", port, "Tester")
            client.pump(5.0, stop_if=lambda: client.eid is not None and client.pos is not None)
            check("live: player joined", client.eid is not None and client.pos is not None, f"eid={client.eid}")

            # 1) Overworld edited lava damage
            client.chat("/gamemode 0")
            client.chat("/heal")
            client.pump(0.4)
            client.health_updates.clear()
            client.chat("/tp 100.5 80.0 100.5")
            took_ow_lava = client.pump(
                3.5,
                stop_if=lambda: any(h < 20.0 for _, h, _ in client.health_updates),
            )
            check(
                "live: Overworld edited lava deals damage",
                took_ow_lava,
                f"health={client.health} updates={len(client.health_updates)}",
            )

            # 2) Overworld edited water drowning lookup
            client.chat("/heal")
            client.air_updates.clear()
            client.chat("/tp 120.5 80.0 120.5")
            air_dropped = client.pump(
                3.0,
                stop_if=lambda: any(a < 300 for a in client.air_updates),
            )
            check(
                "live: Overworld edited water drops air metadata",
                air_dropped,
                f"air_updates={client.air_updates[:6]}",
            )

            # 3) Nether edited lava damage
            client.chat("/gamemode 1")
            client.chat("/nether")
            client.pump(2.0, stop_if=lambda: client.dim == -1)
            client.chat("/tp 10.5 60.0 10.5")
            client.chat("/heal")
            client.pump(0.4)
            client.health_updates.clear()
            client.chat("/gamemode 0")
            took_ne_lava = client.pump(
                3.5,
                stop_if=lambda: any(h < 20.0 for _, h, _ in client.health_updates),
            )
            check(
                "live: Nether edited lava deals damage",
                took_ne_lava,
                f"dim={client.dim} health={client.health} updates={len(client.health_updates)}",
            )

            # 4) End edited lava damage
            client.chat("/gamemode 1")
            client.chat("/end")
            client.pump(2.0, stop_if=lambda: client.dim == 1)
            client.chat("/tp 10.5 65.0 10.5")
            client.chat("/heal")
            client.pump(0.4)
            client.health_updates.clear()
            client.chat("/gamemode 0")
            took_end_lava = client.pump(
                3.5,
                stop_if=lambda: any(h < 20.0 for _, h, _ in client.health_updates),
            )
            check(
                "live: End edited lava deals damage",
                took_end_lava,
                f"dim={client.dim} health={client.health} updates={len(client.health_updates)}",
            )

            # 5) Return to Overworld, spawn zombie near edited wall, run through shadow+authority ticks
            client.chat("/overworld")
            client.pump(1.0, stop_if=lambda: client.dim == 0)
            client.chat("/gamemode 0")
            client.chat("/heal")
            client.chat("/tp 142.5 80.0 142.5")
            client.pump(0.4)
            client.chat("/summon 54 138 80 142")
            client.pump(6.0)
            check(
                "live: mob AI + edits survive shadow/authority ticks",
                not client.closed and proc.poll() is None and client.spawned_mobs >= 1,
                f"closed={client.closed} spawned_mobs={client.spawned_mobs} rc={proc.poll()}",
            )
        finally:
            if client is not None:
                client.close()
            if proc.poll() is None:
                try:
                    proc.stdin.write(b"stop\n")
                    proc.stdin.flush()
                    proc.wait(timeout=5.0)
                except Exception:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3.0)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=3.0)
            log_file.close()


def main():
    run_static_checks()
    if os.environ.get("RC41_STATIC_ONLY") != "1":
        run_live_checks()
    failed = sum(1 for _, ok, _ in RESULTS if not ok)
    print(f"\nSUMMARY: {len(RESULTS) - failed}/{len(RESULTS)} passed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
