#!/usr/bin/env python3
"""Live verification test for RC-13 (issue #20): vanilla per-chunk-section random ticking.

Covers:
1. Wheat growth rate vs vanilla 1.8.9 formula on hydrated alternating rows:
   f = 10.0, bound = int(25.0 / f) + 1 = 3, p_wheat = 1/3.
   Per-tick probability = (randomTickSpeed / 4096) * (1 / 3).
   Mean ticks per stage = 4096 * 3 / randomTickSpeed.
   Also verifies randomTickSpeed = 0 produces 0 growth over >=120 ticks
   (proving legacy 100-tick forced wheat growth timer is removed).
2. Active area edge: crops at +80 blocks (5 chunks away, far outside old +/-16 box)
   grow when view-distance = 6; crops at +160 blocks (10 chunks away, outside vd=6) do not.
3. Chunk deduplication: 2 players standing in the same chunk do NOT double the crop
   growth rate compared to 1 player (rate ratio ~1.0, asserted in [0.55, 1.45]).
4. Tick time check: /tps MSPT stays well under 50ms at default randomTickSpeed = 3.

Usage:
    python3 tests/test_rc13_random_tick.py
    RATTLECRAFT_BIN=/path/to/rattlecraft python3 tests/test_rc13_random_tick.py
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


def resolve_bin():
    for candidate in (
        os.environ.get("RATTLECRAFT_BIN"),
        os.path.join(REPO_ROOT, "tests", "_server_bin"),
        os.path.join(REPO_ROOT, "target", "release", "rattlecraft"),
    ):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise RuntimeError("No executable RattleCraft binary found (set RATTLECRAFT_BIN or build release).")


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
            return res, pos
        shift += 7


def enc_str(s):
    b = s.encode("utf-8")
    return enc_varint(len(b)) + b


def dec_pos(val):
    x = val >> 38
    y = (val >> 26) & 0xFFF
    z = val & 0x3FFFFFF
    if x >= (1 << 25):
        x -= (1 << 26)
    if y >= (1 << 11):
        y -= (1 << 12)
    if z >= (1 << 25):
        z -= (1 << 26)
    return x, y, z


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class MCClient:
    def __init__(self, port, name):
        self.port = port
        self.name = name
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=15.0)
        self.sock.settimeout(0.2)
        self.buf = bytearray()
        self.threshold = -1
        self.lock = threading.Lock()
        self.stop = False
        self.thread = None
        self.pos = None
        self.chunks = 0
        self.world_age = None
        self.time_seq = 0
        self.chats = []
        self.block_changes = []  # (time_seq, world_age, x, y, z, state)
        self.disconnected = None

    def send_pkt(self, pid, payload):
        raw = enc_varint(pid) + payload
        if self.threshold >= 0:
            if len(raw) >= self.threshold:
                comp = zlib.compress(raw)
                inner = enc_varint(len(raw)) + comp
            else:
                inner = enc_varint(0) + raw
            frame = enc_varint(len(inner)) + inner
        else:
            frame = enc_varint(len(raw)) + raw
        with self.lock:
            self.sock.sendall(frame)

    def _recv_one(self):
        while not self.stop:
            try:
                length, p = dec_varint(self.buf, 0)
            except (IndexError, ValueError):
                length = None
            if length is not None and len(self.buf) >= p + length:
                body = bytes(self.buf[p:p + length])
                del self.buf[:p + length]
                if self.threshold >= 0:
                    ulen, bp = dec_varint(body, 0)
                    raw = body[bp:] if ulen == 0 else zlib.decompress(body[bp:])
                else:
                    raw = body
                pid, rp = dec_varint(raw, 0)
                return pid, raw[rp:]
            try:
                chunk = self.sock.recv(65536)
                if not chunk:
                    return None
                self.buf.extend(chunk)
            except socket.timeout:
                continue
        return None

    def login(self):
        self.send_pkt(
            0x00,
            enc_varint(47) + enc_str("127.0.0.1") + struct.pack(">H", self.port) + enc_varint(2),
        )
        self.send_pkt(0x00, enc_str(self.name))
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            pkt = self._recv_one()
            if pkt is None:
                return False
            pid, pl = pkt
            if pid == 0x03:
                t, _ = dec_varint(pl, 0)
                self.threshold = t
            elif pid == 0x02:
                self.thread = threading.Thread(target=self._loop, daemon=True)
                self.thread.start()
                return True
            elif pid == 0x40:
                self.disconnected = pl.decode("utf-8", errors="replace")
                return False
        return False

    def _loop(self):
        while not self.stop:
            try:
                pkt = self._recv_one()
            except Exception as e:
                self.disconnected = str(e)
                return
            if pkt is None:
                return
            pid, pl = pkt
            if pid == 0x00:
                try:
                    self.send_pkt(0x00, pl)
                except Exception:
                    return
            elif pid == 0x02:
                try:
                    slen, sp = dec_varint(pl, 0)
                    self.chats.append(pl[sp:sp + slen].decode("utf-8", errors="replace"))
                except Exception:
                    pass
            elif pid == 0x03 and len(pl) >= 16:
                wa, _tod = struct.unpack(">qq", pl[:16])
                with self.lock:
                    self.world_age = wa
                    self.time_seq += 1
            elif pid == 0x08 and len(pl) >= 32:
                x, y, z, yaw, pitch = struct.unpack(">dddff", pl[:32])
                with self.lock:
                    self.pos = (x, y, z)
                try:
                    self.send_pkt(0x06, struct.pack(">dddff?", x, y, z, yaw, pitch, True))
                except Exception:
                    return
            elif pid in (0x21, 0x26):
                self.chunks += 1
            elif pid == 0x23 and len(pl) >= 9:
                pos_val = struct.unpack(">q", pl[:8])[0]
                state, _ = dec_varint(pl, 8)
                bx, by, bz = dec_pos(pos_val)
                with self.lock:
                    self.block_changes.append((self.time_seq, self.world_age, bx, by, bz, state))
            elif pid == 0x40:
                self.disconnected = pl.decode("utf-8", errors="replace")
                return

    def chat(self, msg):
        self.send_pkt(0x01, enc_str(msg))

    def move_to(self, x, y, z):
        self.send_pkt(0x04, struct.pack(">ddd?", x, y, z, True))

    def wait_for(self, pred, timeout=15.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if pred():
                return True
            time.sleep(0.05)
        return False

    def wait_next_time_packet(self, timeout=10.0):
        with self.lock:
            seq = self.time_seq
        ok = self.wait_for(lambda: self.time_seq > seq, timeout=timeout)
        with self.lock:
            return ok, self.time_seq, self.world_age

    def wait_changes_quiet(self, quiet_s=0.6, max_s=8.0):
        t0 = time.monotonic()
        last = len(self.block_changes)
        last_t = t0
        while time.monotonic() - t0 < max_s:
            cur = len(self.block_changes)
            if cur != last:
                last = cur
                last_t = time.monotonic()
            elif time.monotonic() - last_t >= quiet_s:
                return
            time.sleep(0.05)

    def mark_changes(self):
        with self.lock:
            return len(self.block_changes)

    def changes_since(self, mark):
        with self.lock:
            return list(self.block_changes[mark:])

    def query_tps(self, timeout=5.0):
        mark = len(self.chats)
        self.chat("/tps")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for ch in self.chats[mark:]:
                m = re.search(r"TPS:\s*([0-9.]+)\s*\|\s*MSPT:\s*([0-9.]+)ms", ch)
                if m:
                    return float(m.group(1)), float(m.group(2))
            time.sleep(0.05)
        return None, None

    def close(self):
        self.stop = True
        try:
            self.sock.close()
        except Exception:
            pass
        if self.thread:
            self.thread.join(timeout=1.0)


def start_server(binary, td, port, vd=6, level_type="FLAT", ops=("Alice",)):
    with open(os.path.join(td, "server.properties"), "w") as f:
        f.write(
            f"server-port={port}\n"
            f"view-distance={vd}\n"
            f"level-type={level_type}\n"
            f"online-mode=false\n"
            f"gamemode=1\n"
        )
    cmd = [binary, str(port)]
    for name in ops:
        cmd.extend(["--op", name])
    proc = subprocess.Popen(cmd, cwd=td, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return proc
        except OSError:
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError("Server did not start listening in time")


def expected_capped_advances(n_plants, n_ticks, speed, bound=3, max_age=7):
    """Exact E[min(max_age, Binomial(n_ticks, p))] per plant * n_plants."""
    p = (speed / 4096.0) * (1.0 / bound)
    if n_ticks <= 0 or p <= 0.0:
        return 0.0
    probs = [0.0] * (max_age + 1)
    probs[0] = 1.0
    for _ in range(n_ticks):
        nxt = [0.0] * (max_age + 1)
        for a in range(max_age):
            nxt[a] += probs[a] * (1.0 - p)
            nxt[a + 1] += probs[a] * p
        nxt[max_age] += probs[max_age]
        probs = nxt
    mean_per_plant = sum(a * probs[a] for a in range(max_age + 1))
    return n_plants * mean_per_plant


def build_hydrated_alternating_wheat(c, bx, by, bz, cols=8, rows=4):
    """Build rows of hydrated wheat (f=10.0 -> bound=3) with water channels 2 blocks outside."""
    max_dz = (rows - 1) * 2
    for x in range(bx - 1, bx + cols + 1):
        c.chat(f"/setblock {x} {by} {bz - 2} 9 0")
        c.chat(f"/setblock {x} {by} {bz + max_dz + 2} 9 0")
        for z in range(bz - 1, bz + max_dz + 2):
            c.chat(f"/setblock {x} {by} {z} 60 7")
            c.chat(f"/setblock {x} {by + 1} {z} 0 0")
    plots = set()
    for r in range(rows):
        z = bz + r * 2
        for dx in range(cols):
            x = bx + dx
            c.chat(f"/setblock {x} {by + 1} {z} 59 0")
            plots.add((x, by + 1, z))
    return plots


def reset_wheat_age0(c, plots):
    for (x, y, z) in plots:
        c.chat(f"/setblock {x} {y} {z} 59 0")


def count_advances(events, plots):
    ages = {p: 0 for p in plots}
    advances = 0
    for (_seq, _wa, x, y, z, st) in events:
        pos = (x, y, z)
        if pos in ages and (st >> 4) == 59:
            new_age = st & 15
            if new_age > ages[pos]:
                advances += new_age - ages[pos]
                ages[pos] = new_age
    return advances, ages


def measure_exact_ticks(c, plots, target_ticks=160, timeout=30.0):
    """Measure wheat advances between two exact 0x03 Time Update boundaries."""
    ok, start_seq, start_wa = c.wait_next_time_packet(timeout=10.0)
    assert ok and start_wa is not None, "Did not receive starting 0x03 Time Update"
    mark = c.mark_changes()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ok2, end_seq, end_wa = c.wait_next_time_packet(timeout=10.0)
        if not ok2 or end_wa is None:
            break
        if end_wa - start_wa >= target_ticks:
            ev = [e for e in c.changes_since(mark) if start_seq <= e[0] < end_seq]
            adv, ages = count_advances(ev, plots)
            return end_wa - start_wa, adv, ages
    raise RuntimeError(f"Did not advance {target_ticks} ticks within {timeout}s (last wa={c.world_age}, start={start_wa})")


def main():
    binary = resolve_bin()
    print(f"Binary: {binary}")
    results = []

    def check(name, ok, detail=""):
        results.append((name, ok, detail))
        print(f"{'PASS' if ok else 'FAIL'}: {name}" + (f" ({detail})" if detail else ""))

    port = free_port()
    with tempfile.TemporaryDirectory() as td:
        proc = start_server(binary, td, port, vd=6, level_type="FLAT", ops=("Alice",))
        a = None
        b = None
        try:
            a = MCClient(port, "Alice")
            assert a.login(), f"Alice login failed: {a.disconnected}"
            assert a.wait_for(lambda: a.pos is not None and a.world_age is not None, 45.0), f"Alice did not receive spawn/time (pos={a.pos} wa={a.world_age} chunks={a.chunks} disc={a.disconnected})"
            a.chat("/time set 1000")
            a.chat("/weather clear")
            a.chat("/gamerule randomTickSpeed 0")
            time.sleep(0.5)

            bx, by, bz = 2, 63, 2
            a.move_to(bx + 4.5, by + 2.0, bz + 3.5)
            time.sleep(0.4)

            # --- Test 4: baseline MSPT at default speed=3 ---
            a.chat("/gamerule randomTickSpeed 3")
            time.sleep(1.5)
            tps_3, mspt_3 = a.query_tps()
            check(
                "mspt_default_rts3_flat_vd6",
                mspt_3 is not None and mspt_3 < 50.0,
                f"TPS={tps_3} MSPT={mspt_3}ms",
            )

            # --- Test 1a: randomTickSpeed=0 must produce 0 wheat growth over >=120t (> old 100t timer) ---
            a.chat("/gamerule randomTickSpeed 0")
            plots = build_hydrated_alternating_wheat(a, bx, by, bz, cols=8, rows=4)  # 32 plots
            a.wait_changes_quiet(quiet_s=0.6, max_s=10.0)
            dt0, adv0, _ = measure_exact_ticks(a, plots, target_ticks=120, timeout=25.0)
            check(
                "wheat_zero_growth_at_rts0",
                adv0 == 0,
                f"advances={adv0} over exact {dt0}t (legacy 100t timer would have grown all 32)",
            )

            # --- Test 1b: wheat growth rate vs vanilla (alternating rows, f=10.0, bound=3, rts=200) ---
            speed = 200
            reset_wheat_age0(a, plots)
            a.wait_changes_quiet(quiet_s=0.5, max_s=6.0)
            a.chat(f"/gamerule randomTickSpeed {speed}")
            dt1, adv1, _ = measure_exact_ticks(a, plots, target_ticks=160, timeout=30.0)
            expected1 = expected_capped_advances(len(plots), dt1, speed, bound=3, max_age=7)
            margin = 0.30
            lo = expected1 * (1.0 - margin)
            hi = expected1 * (1.0 + margin)
            mean_obs = adv1 / len(plots)
            mean_exp = expected1 / len(plots)
            pct_err = ((adv1 - expected1) / expected1 * 100.0) if expected1 > 0 else 0.0
            check(
                "wheat_growth_rate_matches_vanilla",
                lo <= adv1 <= hi,
                f"rts={speed} plots={len(plots)} dt={dt1}t obs={adv1} ({mean_obs:.2f}/plant) "
                f"vanilla_exp={expected1:.1f} ({mean_exp:.2f}/plant) err={pct_err:+.1f}% margin=+/-30%",
            )

            # --- Test 2: active area edge (+80 = 5 chunks away inside vd=6) & outside (+160 = 10 chunks away) ---
            a.chat("/gamerule randomTickSpeed 0")
            edge_bx, edge_bz = bx + 80, bz  # chunk (5, 0), 5 chunks away from chunk (0, 0)
            out_bx, out_bz = bx + 160, bz   # chunk (10, 0), outside vd=6
            edge_plots = build_hydrated_alternating_wheat(a, edge_bx, by, edge_bz, cols=6, rows=2)  # 12 plots
            out_plots = build_hydrated_alternating_wheat(a, out_bx, by, out_bz, cols=6, rows=2)    # 12 plots
            a.wait_changes_quiet(quiet_s=0.6, max_s=10.0)
            a.move_to(bx + 4.5, by + 2.0, bz + 3.5)
            a.chat("/gamerule randomTickSpeed 200")
            ok_s, s_seq, s_wa = a.wait_next_time_packet(timeout=10.0)
            assert ok_s
            mark_eo = a.mark_changes()
            while True:
                ok_e, e_seq, e_wa = a.wait_next_time_packet(timeout=10.0)
                assert ok_e
                if e_wa - s_wa >= 160:
                    ev_eo = [e for e in a.changes_since(mark_eo) if s_seq <= e[0] < e_seq]
                    break
            edge_adv, _ = count_advances(ev_eo, edge_plots)
            out_adv, _ = count_advances(ev_eo, out_plots)
            check(
                "crops_grow_at_active_edge_5chunks",
                edge_adv >= 1,
                f"edge(+80, chunk 5,0) advances={edge_adv} over 12 plots in {e_wa - s_wa}t (old +/-16 box could never reach)",
            )
            check(
                "crops_do_not_grow_outside_active_10chunks",
                out_adv == 0,
                f"outside(+160, chunk 10,0) advances={out_adv} over 12 plots in {e_wa - s_wa}t (outside vd=6)",
            )

            # --- Test 3: chunk deduplication (1 player vs 2 players in same chunk) ---
            a.chat("/gamerule randomTickSpeed 0")
            reset_wheat_age0(a, plots)
            a.wait_changes_quiet(quiet_s=0.5, max_s=6.0)
            a.chat("/gamerule randomTickSpeed 200")
            dt_1p, adv_1p, _ = measure_exact_ticks(a, plots, target_ticks=140, timeout=30.0)
            rate_1p = adv_1p / max(dt_1p, 1)

            a.chat("/gamerule randomTickSpeed 0")
            reset_wheat_age0(a, plots)
            a.wait_changes_quiet(quiet_s=0.5, max_s=6.0)

            b = MCClient(port, "Bob")
            assert b.login(), f"Bob login failed: {b.disconnected}"
            assert b.wait_for(lambda: b.pos is not None, 45.0), f"Bob did not spawn (chunks={b.chunks} disc={b.disconnected})"
            b.move_to(bx + 4.5, by + 2.0, bz + 3.5)
            time.sleep(0.5)

            a.chat("/gamerule randomTickSpeed 200")
            dt_2p, adv_2p, _ = measure_exact_ticks(a, plots, target_ticks=140, timeout=30.0)
            rate_2p = adv_2p / max(dt_2p, 1)
            ratio = (rate_2p / rate_1p) if rate_1p > 0 else 999.0
            check(
                "chunk_deduplicated_2_players_same_chunk",
                0.55 <= ratio <= 1.45,
                f"1p={adv_1p}/{dt_1p}t ({rate_1p:.3f}/t) 2p={adv_2p}/{dt_2p}t ({rate_2p:.3f}/t) ratio={ratio:.2f} (expected ~1.0, not ~2.0)",
            )
        finally:
            if b:
                b.close()
            if a:
                a.close()
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n{passed}/{len(results)} PASS")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
