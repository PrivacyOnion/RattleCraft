#!/usr/bin/env python3
"""Live end-to-end tests for RC-24 (#31): vanilla 1.8.9 hostile mob spawning."""

import math
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from collections import Counter

DEFAULT_BIN = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "target", "release", "rattlestone",
)

HOSTILE_NAMES = {
    50: "Creeper",
    51: "Skeleton",
    52: "Spider",
    54: "Zombie",
    55: "Slime",
    56: "Ghast",
    57: "ZombiePigman",
    58: "Enderman",
    59: "CaveSpider",
    60: "Silverfish",
    61: "Blaze",
    62: "MagmaCube",
    66: "Witch",
    67: "Endermite",
    68: "Guardian",
}
CORE_OVERWORLD = {54, 51, 52, 50, 58}
NETHER_HOSTILES = {57, 56, 62}
ALL_MONSTERS = set(HOSTILE_NAMES.keys())


def enc_varint(v):
    v &= 0xFFFFFFFF
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def dec_varint(data, pos=0):
    val = 0
    shift = 0
    while True:
        b = data[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7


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
    val = 0
    shift = 0
    while True:
        b = read_exact(sock, 1)[0]
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val
        shift += 7


def parse_spawn_mob(pl):
    eid, pos = dec_varint(pl, 0)
    kind = pl[pos]
    pos += 1
    x, y, z = struct.unpack(">iii", pl[pos:pos + 12])
    return eid, kind, x / 32.0, y / 32.0, z / 32.0


def parse_destroy_entities(pl):
    count, pos = dec_varint(pl, 0)
    eids = []
    for _ in range(count):
        eid, pos = dec_varint(pl, pos)
        eids.append(eid)
    return eids


def parse_pos_look_0x08(pl):
    x, y, z, yaw, pitch, flags = struct.unpack(">dddffB", pl[:33])
    return x, y, z, yaw, pitch, flags


def parse_time_0x03(pl):
    world_age, time_of_day = struct.unpack(">qq", pl[:16])
    return world_age, time_of_day


def parse_respawn_0x07(pl):
    dim = struct.unpack(">i", pl[:4])[0]
    return dim


def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_port(port, timeout=12.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return True
        except OSError:
            time.sleep(0.05)
    return False


class Client:
    def __init__(self, port, name):
        self.port = port
        self.name = name
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=10.0)
        self.sock.settimeout(10.0)
        self.lock = threading.Lock()
        self.events = []
        self.stop = False
        self.thread = None
        self.x = 0.0
        self.y = 70.0
        self.z = 0.0
        self.dim = 0
        self.compressed = False

    def send_raw(self, pid, payload=b""):
        inner = enc_varint(pid) + payload
        frame = (enc_varint(0) + inner) if self.compressed else inner
        pkt = enc_varint(len(frame)) + frame
        with self.lock:
            self.sock.sendall(pkt)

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
                raise RuntimeError(f"disconnect during login: {pl!r}")
        self.sock.settimeout(0.5)
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        # Wait for initial 0x08 Player Position and confirm it
        deadline = time.time() + 5.0
        while time.time() < deadline:
            with self.lock:
                found = any(pid == 0x08 for _, pid, _ in self.events)
            if found:
                break
            time.sleep(0.05)

    def _loop(self):
        while not self.stop:
            try:
                pid, pl = self._recv_one()
            except socket.timeout:
                continue
            except Exception:
                break
            now = time.time()
            if pid == 0x00:
                try:
                    self.send_raw(0x00, pl)
                except Exception:
                    break
                continue
            if pid == 0x08 and len(pl) >= 33:
                x, y, z, yaw, pitch, _ = parse_pos_look_0x08(pl)
                self.x, self.y, self.z = x, y, z
                try:
                    self.move_pos(x, y, z, True)
                except Exception:
                    pass
            elif pid == 0x07 and len(pl) >= 4:
                self.dim = parse_respawn_0x07(pl)
            with self.lock:
                self.events.append((now, pid, pl))

    def mark(self):
        with self.lock:
            return len(self.events)

    def since(self, m):
        with self.lock:
            return list(self.events[m:])

    def chat(self, msg):
        self.send_raw(0x01, mc_str(msg))

    def move_pos(self, x, y, z, on_ground=True):
        self.x, self.y, self.z = x, y, z
        self.send_raw(0x04, struct.pack(">dddB", x, y, z, 1 if on_ground else 0))

    def wait_for(self, mark, pred, timeout=8.0):
        deadline = time.time() + timeout
        idx = mark
        while time.time() < deadline:
            with self.lock:
                evs = list(self.events[idx:])
                idx += len(evs)
            for ev in evs:
                if pred(ev[1], ev[2]):
                    return ev
            time.sleep(0.05)
        return None

    def tp(self, x, y, z, timeout=8.0):
        m = self.mark()
        self.chat(f"/tp {x} {y} {z}")
        ev = self.wait_for(
            m,
            lambda pid, pl: pid == 0x08 and len(pl) >= 33 and (
                abs(parse_pos_look_0x08(pl)[0] - float(x)) < 1.0
                and abs(parse_pos_look_0x08(pl)[2] - float(z)) < 1.0
            ),
            timeout=timeout,
        )
        self.move_pos(float(x), float(y), float(z), True)
        time.sleep(0.15)
        return ev is not None

    def set_time(self, t, timeout=8.0):
        m = self.mark()
        self.chat(f"/time set {t}")
        ev = self.wait_for(
            m,
            lambda pid, pl: (pid == 0x02 and f"Temps: {t}".encode() in pl)
            or (pid == 0x03 and len(pl) >= 16 and t <= (parse_time_0x03(pl)[1] % 24000) <= t + 200),
            timeout=timeout,
        )
        time.sleep(0.15)
        return ev is not None

    def set_difficulty(self, d, timeout=8.0):
        m = self.mark()
        self.chat(f"/difficulty {d}")
        ev = self.wait_for(
            m,
            lambda pid, pl: pid == 0x02 and f"Difficulte: {d}".encode() in pl,
            timeout=timeout,
        )
        time.sleep(0.15)
        return ev is not None

    def switch_dim(self, cmd, target_dim, timeout=10.0):
        m = self.mark()
        self.chat(cmd)
        ev = self.wait_for(
            m,
            lambda pid, pl: pid == 0x07 and len(pl) >= 4 and parse_respawn_0x07(pl) == target_dim,
            timeout=timeout,
        )
        time.sleep(0.3)
        return ev is not None

    def close(self):
        self.stop = True
        try:
            self.sock.close()
        except Exception:
            pass
        if self.thread:
            self.thread.join(timeout=1.0)


def start_server(bin_path, cwd, port, ops, props):
    with open(os.path.join(cwd, "server.properties"), "w", encoding="utf-8") as f:
        for k, v in props.items():
            f.write(f"{k}={v}\n")
    cmd = [bin_path, str(port)]
    for op in ops:
        cmd.extend(["--op", op])
    log_path = os.path.join(cwd, "server.log")
    log_f = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=log_f, stderr=subprocess.STDOUT)
    if not wait_port(port, timeout=15.0):
        proc.kill()
        log_f.close()
        raise RuntimeError(f"server failed to listen on port {port}")
    return proc, log_f, log_path


def stop_server(proc, log_f):
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3.0)
    if log_f is not None:
        log_f.close()


def collect_spawns_and_destroys(client, mark):
    spawns = []
    destroys = []
    times = []
    for ts, pid, pl in client.since(mark):
        if pid == 0x0F and len(pl) >= 14:
            spawns.append(parse_spawn_mob(pl))
        elif pid == 0x13:
            destroys.extend(parse_destroy_entities(pl))
        elif pid == 0x03 and len(pl) >= 16:
            times.append((ts, parse_time_0x03(pl)))
    return spawns, destroys, times


def dist3(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def run_all(bin_path):
    results = []

    def record(name, ok, detail=""):
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}" + (f" -- {detail}" if detail else ""), flush=True)
        results.append((name, ok, detail))

    # =========================================================================
    # Server A: Default world (tests 1, 2, 4, 5)
    # =========================================================================
    with tempfile.TemporaryDirectory() as tmp:
        port = find_free_port()
        props = {
            "difficulty": "2",
            "spawn-monsters": "true",
            "level-type": "DEFAULT",
            "level-seed": "424242",
        }
        proc, log_f, log_path = start_server(bin_path, tmp, port, ["Alice", "Bob"], props)
        c1 = None
        c2 = None
        try:
            # -----------------------------------------------------------------
            # Test 1: Overworld night diversity + 24..128 distance invariants
            # -----------------------------------------------------------------
            c1 = Client(port, "Alice")
            c1.login()
            c1.set_difficulty(2)
            c1.set_time(18000)

            seen_counts = Counter()
            dist_violations = []
            max_live_seen = 0
            live_mobs = {}

            # Cycle through fresh areas (>300 blocks apart) so we sample many spawns and
            # naturally verify >128 despawning between waves too. Endermen are only 2% of
            # vanilla spawns, so go on until one shows up: 6 areas missed it 1 time in 14.
            for wave in range(18):
                wx = wave * 350
                c1.tp(wx, 85, 0)
                px, py, pz = c1.x, c1.y, c1.z
                time.sleep(0.2)
                m = c1.mark()
                live_mobs.clear()
                wave_end = time.time() + 4.5
                while time.time() < wave_end:
                    time.sleep(0.25)
                    sp, ds, _ = collect_spawns_and_destroys(c1, m)
                    m = c1.mark()
                    for eid, kind, sx, sy, sz in sp:
                        if kind in ALL_MONSTERS:
                            seen_counts[kind] += 1
                            live_mobs[eid] = (kind, sx, sy, sz)
                            d = dist3((sx, sy, sz), (px, py, pz))
                            if d < 23.5 or d > 128.5:
                                dist_violations.append((kind, round(d, 2), (sx, sy, sz), (px, py, pz)))
                    for eid in ds:
                        live_mobs.pop(eid, None)
                    if len(live_mobs) > max_live_seen:
                        max_live_seen = len(live_mobs)
                if CORE_OVERWORLD.issubset(seen_counts.keys()) and sum(seen_counts.values()) >= 120:
                    break

            # Measure steady-state 1-player tick rate (no teleports during window)
            perf1_mark = c1.mark()
            time.sleep(4.2)
            _, _, t1_times = collect_spawns_and_destroys(c1, perf1_mark)
            t1_deltas = [t1_times[i][0] - t1_times[i - 1][0] for i in range(1, len(t1_times))]
            missing = CORE_OVERWORLD - set(seen_counts.keys())
            counts_str = ", ".join(f"{HOSTILE_NAMES.get(k, k)}({k})={v}" for k, v in sorted(seen_counts.items()))
            avg_20t = (sum(t1_deltas) / len(t1_deltas)) if t1_deltas else -1.0
            record(
                "T1a_overworld_diversity",
                len(missing) == 0,
                f"counts=[{counts_str}] missing={sorted(missing)}",
            )
            record(
                "T1b_spawn_distance_24_128",
                len(dist_violations) == 0 and sum(seen_counts.values()) > 0,
                f"total={sum(seen_counts.values())} violations={len(dist_violations)} sample={dist_violations[:3]}",
            )
            record(
                "T4a_cap_1player_le_70",
                max_live_seen > 0 and max_live_seen <= 70,
                f"max_live_hostiles={max_live_seen} (cap=70)",
            )

            # -----------------------------------------------------------------
            # Test 4b: Immediate despawn when player teleports > 128 blocks away
            # -----------------------------------------------------------------
            c1.set_time(18000)
            # Mark before the teleport: the cap fills within a few ticks of arriving,
            # often before the client has its new position.
            m = c1.mark()
            c1.tp(2400, 85, 0)
            active = {}
            deadline = time.time() + 15.0  # spawning is random: give it time
            while time.time() < deadline and len(active) < 10:
                time.sleep(0.25)
                sp, ds, _ = collect_spawns_and_destroys(c1, m)
                m = c1.mark()
                for eid, kind, sx, sy, sz in sp:
                    if kind in ALL_MONSTERS:
                        active[eid] = kind
                for eid in ds:
                    active.pop(eid, None)
            before_eids = set(active.keys())
            m_desp = c1.mark()
            c1.tp(2800, 85, 0)  # +400 blocks > 128
            destroyed = set()
            deadline = time.time() + 4.0
            while time.time() < deadline and not before_eids.issubset(destroyed):
                time.sleep(0.15)
                _, ds, _ = collect_spawns_and_destroys(c1, m_desp)
                destroyed.update(ds)
            still_alive = before_eids - destroyed
            record(
                "T4b_despawn_gt_128",
                len(before_eids) >= 5 and len(still_alive) == 0,
                f"before={len(before_eids)} destroyed={len(before_eids & destroyed)} remaining={len(still_alive)}",
            )

            # -----------------------------------------------------------------
            # Test 4c: Peaceful mode despawns hostiles and blocks spawning
            # -----------------------------------------------------------------
            c1.set_difficulty(0)
            m_peace = c1.mark()
            time.sleep(2.5)
            sp_p, _, _ = collect_spawns_and_destroys(c1, m_peace)
            peace_spawns = [s for s in sp_p if s[1] in ALL_MONSTERS]
            record(
                "T4c_peaceful_no_hostiles",
                len(peace_spawns) == 0,
                f"spawns_during_peaceful={len(peace_spawns)}",
            )
            c1.set_difficulty(2)

            # -----------------------------------------------------------------
            # Test 2: Multi-player far apart (after EntStore authority promotion!)
            # -----------------------------------------------------------------
            c2 = Client(port, "Bob")
            c2.login()
            c1.set_time(18000)
            m1 = c1.mark()
            m2 = c2.mark()
            c1.tp(3500, 85, 0)
            c2.tp(4100, 85, 0)  # 600 blocks apart!
            a_live = {}
            b_live = {}
            a_spawns = []
            b_spawns = []
            mp_time_mark = None
            settle_at = time.time() + 2.0
            deadline = time.time() + 8.0
            while time.time() < deadline:
                if mp_time_mark is None and time.time() >= settle_at:
                    mp_time_mark = c1.mark()
                time.sleep(0.25)
                sp1, ds1, _ = collect_spawns_and_destroys(c1, m1)
                m1 = c1.mark()
                for s in sp1:
                    if s[1] in ALL_MONSTERS:
                        d = dist3((s[2], s[3], s[4]), (3500.0, 85.0, 0.0))
                        if 23.5 <= d <= 128.5:
                            a_spawns.append((s[0], s[1], d))
                            a_live[s[0]] = (s[1], d)
                for eid in ds1:
                    a_live.pop(eid, None)
                sp2, ds2, _ = collect_spawns_and_destroys(c2, m2)
                m2 = c2.mark()
                for s in sp2:
                    if s[1] in ALL_MONSTERS:
                        d = dist3((s[2], s[3], s[4]), (4100.0, 85.0, 0.0))
                        if 23.5 <= d <= 128.5:
                            b_spawns.append((s[0], s[1], d))
                            b_live[s[0]] = (s[1], d)
                for eid in ds2:
                    b_live.pop(eid, None)
            _, _, mp_times = collect_spawns_and_destroys(c1, mp_time_mark if mp_time_mark is not None else c1.mark())
            mp_time_deltas = [mp_times[i][0] - mp_times[i - 1][0] for i in range(1, len(mp_times))]

            # Check server log for EntStore authority promotion
            with open(log_path, "r", encoding="utf-8", errors="replace") as lf:
                log_text = lf.read()
            ent_auth = "authoritative" in log_text
            record(
                "T2_multiplayer_both_get_spawns",
                len(a_spawns) >= 5 and len(b_spawns) >= 5 and len(a_live) >= 3 and len(b_live) >= 3,
                f"alice_spawns={len(a_spawns)} live={len(a_live)}, bob_spawns={len(b_spawns)} live={len(b_live)}, ent_authority={ent_auth}",
            )
            mp_20t = (sum(mp_time_deltas) / len(mp_time_deltas)) if mp_time_deltas else -1.0
            record(
                "T_perf_tick_rate",
                (avg_20t > 0 and avg_20t <= 1.25) and (mp_20t > 0 and mp_20t <= 1.25),
                f"1p_20tick={avg_20t:.3f}s ({avg_20t*50:.1f}ms/tick, n={len(t1_deltas)}) 2p_20tick={mp_20t:.3f}s ({mp_20t*50:.1f}ms/tick, n={len(mp_time_deltas)})",
            )

            # -----------------------------------------------------------------
            # Test 5: Nether (-1) and End (1) hostile spawning
            # -----------------------------------------------------------------
            c2.close()
            c2 = None
            time.sleep(0.3)

            c1.switch_dim("/nether", -1)
            m_ne = c1.mark()
            nether_counts = Counter()
            deadline = time.time() + 7.0
            while time.time() < deadline:
                time.sleep(0.25)
                sp, _, _ = collect_spawns_and_destroys(c1, m_ne)
                m_ne = c1.mark()
                for _, kind, _, _, _ in sp:
                    if kind in NETHER_HOSTILES:
                        nether_counts[kind] += 1
                if sum(nether_counts.values()) >= 15:
                    break
            ne_str = ", ".join(f"{HOSTILE_NAMES.get(k, k)}({k})={v}" for k, v in sorted(nether_counts.items()))
            record(
                "T5a_nether_spawns",
                c1.dim == -1 and sum(nether_counts.values()) >= 3,
                f"dim={c1.dim} counts=[{ne_str}]",
            )

            c1.switch_dim("/end", 1)
            m_en = c1.mark()
            end_counts = Counter()
            deadline = time.time() + 7.0
            while time.time() < deadline:
                time.sleep(0.25)
                sp, _, _ = collect_spawns_and_destroys(c1, m_en)
                m_en = c1.mark()
                for _, kind, _, _, _ in sp:
                    if kind == 58:
                        end_counts[kind] += 1
                if sum(end_counts.values()) >= 10:
                    break
            record(
                "T5b_end_enderman_spawns",
                c1.dim == 1 and end_counts[58] >= 3,
                f"dim={c1.dim} endermen={end_counts[58]}",
            )

        finally:
            if c1:
                c1.close()
            if c2:
                c2.close()
            stop_server(proc, log_f)

    # =========================================================================
    # Server B: FLAT world (surface is EXACT y=63, feet y=64 everywhere)
    # Test 3a: Torch-lit area at night stays safe
    # Test 3b: Daytime surface stays safe AND dark cave/room DOES spawn
    # =========================================================================
    with tempfile.TemporaryDirectory() as tmp:
        port = find_free_port()
        props = {
            "difficulty": "2",
            "spawn-monsters": "true",
            "level-type": "FLAT",
            "level-seed": "424242",
        }
        proc, log_f, log_path = start_server(bin_path, tmp, port, ["LightBot"], props)
        c = None
        try:
            c = Client(port, "LightBot")
            c.login()
            c.set_difficulty(2)
            c.set_time(18000)
            c.tp(0, 64, 0)

            # Place torches at (1000, 64, 1000) area first, then teleport there so cap starts fresh!
            torch_coords = []
            for tx in range(1024, 1057, 4):
                for tz in range(984, 1017, 4):
                    c.chat(f"/setblock {tx} 64 {tz} 50")
                    torch_coords.append((tx, tz))
            time.sleep(0.8)
            # Capture spawns starting BEFORE tp so mobs spawned immediately upon arrival at (1000,64,1000) are included
            m = c.mark()
            c.tp(1000, 64, 1000)

            # Wait for night spawns around (1000, 64, 1000) (filter to distance <= 128.5 of (1000,64,1000))
            torch_zone_spawns = []
            dark_outside_spawns = []
            deadline = time.time() + 8.0
            while time.time() < deadline:
                time.sleep(0.25)
                sp, _, _ = collect_spawns_and_destroys(c, m)
                m = c.mark()
                for _, kind, sx, sy, sz in sp:
                    if kind not in ALL_MONSTERS:
                        continue
                    if dist3((sx, sy, sz), (1000.0, 64.0, 1000.0)) > 128.5:
                        continue
                    if sy >= 63.5 and 1026.0 <= sx <= 1054.0 and 986.0 <= sz <= 1014.0:
                        torch_zone_spawns.append((kind, round(sx, 1), round(sy, 1), round(sz, 1)))
                    elif sy >= 63.5:
                        dark_outside_spawns.append((kind, round(sx, 1), round(sy, 1), round(sz, 1)))
                if len(dark_outside_spawns) >= 20:
                    break
            record(
                "T3a_torch_lit_night_safe",
                len(torch_zone_spawns) == 0 and len(dark_outside_spawns) >= 5,
                f"torches={len(torch_coords)} lit_zone_spawns={len(torch_zone_spawns)} dark_outside={len(dark_outside_spawns)} bad={torch_zone_spawns[:3]}",
            )

            # Test 3b: Daytime (time=6000) sunlit surface safe + dark underground room spawns
            c.set_time(6000)
            c.tp(600, 64, 600)  # > 128 away from all old night mobs
            time.sleep(0.4)

            # Build an enclosed dark underground room at x=626..642, y=20..24, z=600..616
            # Stone walls/floor/ceiling, hollow air inside y=20..23, zero torches!
            c.chat("/fill 626 19 600 642 24 616 1")
            time.sleep(0.2)
            c.chat("/fill 627 20 601 641 23 615 0")
            time.sleep(0.5)

            m_day = c.mark()
            day_surface_spawns = []
            day_cave_spawns = []
            deadline = time.time() + 10.0
            while time.time() < deadline:
                time.sleep(0.3)
                sp, _, _ = collect_spawns_and_destroys(c, m_day)
                m_day = c.mark()
                for _, kind, sx, sy, sz in sp:
                    if kind not in ALL_MONSTERS:
                        continue
                    if sy >= 63.5:
                        day_surface_spawns.append((kind, round(sx, 1), round(sy, 1), round(sz, 1)))
                    elif sy < 60.0:
                        day_cave_spawns.append((kind, round(sx, 1), round(sy, 1), round(sz, 1)))
                if len(day_cave_spawns) >= 5 and time.time() > deadline - 5.0:
                    break
            record(
                "T3b_daytime_surface_safe",
                len(day_surface_spawns) == 0,
                f"day_surface_spawns={len(day_surface_spawns)} bad={day_surface_spawns[:3]}",
            )
            record(
                "T3c_daytime_cave_spawns",
                len(day_cave_spawns) >= 1,
                f"day_cave_spawns={len(day_cave_spawns)} sample={day_cave_spawns[:5]}",
            )

        finally:
            if c:
                c.close()
            stop_server(proc, log_f)

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\nSummary: {passed}/{total} passed", flush=True)
    return 0 if passed == total else 1


def main():
    bin_path = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_BIN)
    if not os.path.isfile(bin_path):
        print(f"Binary not found: {bin_path}", file=sys.stderr)
        sys.exit(2)
    sys.exit(run_all(bin_path))


if __name__ == "__main__":
    main()
