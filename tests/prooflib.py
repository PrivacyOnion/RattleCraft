"""Shared tools for the proof suites (tests/test_proof_*.py).

A proof is a function that plays one vanilla 1.8.9 behaviour on a fresh server and
returns what it saw. It must fail when the behaviour is missing: checking that a
window opens, or that an item id comes back, is not a proof. Each proof names the
exact line of FEATURES.md it covers.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
import struct
import sys
import threading
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v26_live_world as base
from test_v26_live_world import HOST, IsolatedServer, dec_pos, dec_str, dec_varint, enc_pos, enc_str, enc_varint, to_i32

EMPTY = (-1, 0, 0, b"")
PROOFS = []


class Failed(AssertionError):
    pass


def check(ok, what):
    if not ok:
        raise Failed(what)


def near(got, want, tol, what):
    check(abs(got - want) <= tol, f"{what}: {got} instead of {want} (+-{tol})")


# ---------------------------------------------------------------- NBT and slots
def skip_nbt(b, p, kind):
    if kind == 0: return p
    if kind in (1, 2, 3, 4, 5, 6): return p + (0, 1, 2, 4, 8, 4, 8)[kind]
    if kind == 7: return p + 4 + struct.unpack_from(">i", b, p)[0]
    if kind == 8: return p + 2 + struct.unpack_from(">H", b, p)[0]
    if kind == 9:
        k, n = struct.unpack_from(">bi", b, p); p += 5
        for _ in range(n): p = skip_nbt(b, p, k)
        return p
    if kind == 10:
        while b[p] != 0:
            k = b[p]; p += 3 + struct.unpack_from(">H", b, p + 1)[0]
            p = skip_nbt(b, p, k)
        return p + 1
    if kind == 11: return p + 4 + 4 * struct.unpack_from(">i", b, p)[0]
    raise ValueError(f"nbt kind {kind}")


def read_slot(b, p):
    item = struct.unpack_from(">h", b, p)[0]; p += 2
    if item < 0: return EMPTY, p
    count, meta = struct.unpack_from(">bh", b, p); p += 3
    if b[p] == 0: return (item, count, meta, b""), p + 1
    q = p + 3 + struct.unpack_from(">H", b, p + 1)[0]
    end = skip_nbt(b, q, b[p])
    return (item, count, meta, b[p:end]), end


def write_slot(s):
    if s is None or s[0] < 0: return b"\xff\xff"
    nbt = s[3] if len(s) > 3 and s[3] else b"\x00"
    return struct.pack(">hbh", s[0], s[1], s[2] if len(s) > 2 else 0) + nbt


def nbt_enchants(pairs):
    out = b"\x0a\x00\x00" + b"\x09\x00\x04ench\x0a" + struct.pack(">i", len(pairs))
    for eid, lvl in pairs:
        out += b"\x02\x00\x02id" + struct.pack(">h", eid) + b"\x02\x00\x03lvl" + struct.pack(">h", lvl) + b"\x00"
    return out + b"\x00"


def read_metadata(b, p):
    out = {}
    while p < len(b) and b[p] != 0x7F:
        idx, kind = b[p] & 31, b[p] >> 5; p += 1
        if kind == 0: out[idx] = struct.unpack_from(">b", b, p)[0]; p += 1
        elif kind == 1: out[idx] = struct.unpack_from(">h", b, p)[0]; p += 2
        elif kind == 2: out[idx] = struct.unpack_from(">i", b, p)[0]; p += 4
        elif kind == 3: out[idx] = struct.unpack_from(">f", b, p)[0]; p += 4
        elif kind == 4: out[idx], p = dec_str(b, p)
        elif kind == 5: out[idx], p = read_slot(b, p)
        elif kind == 6: out[idx] = struct.unpack_from(">iii", b, p); p += 12
        else: out[idx] = struct.unpack_from(">fff", b, p); p += 12
    return out


# ---------------------------------------------------------------- client
class Player(base.MCClient):
    """A client that behaves like the real one: it reports its position every tick."""

    def __init__(self, port, name):
        super().__init__(HOST, port, name)
        self.ents = {}
        self.inv = [EMPTY] * 45
        self.win = None            # (id, type, slots)
        self.win_props = {}
        self.win_confirms = []
        self.cursor = EMPTY
        self.effects = {}
        self.sound_log = []        # (time, name, x, y, z, volume, pitch)
        self.block_log = []        # (time, pos, state)
        self.statuses = []         # (eid, status)
        self.anims = []            # (eid, animation) : 1 = hurt
        self.velocities = []       # (eid, vx, vy, vz)
        self.attached = {}
        self.titles = []
        self.particles_log = []
        self.level_effects = []    # 0x28 (id, x, y, z, data)
        self.tiles = {}
        self.collected = []
        self.xp_bar = 0.0
        self.dead = False
        self.health, self.food = 20.0, 20
        self.closed_by_server = None
        self.confirm_no = 0
        self.cursor_updates = 0    # the server ends every click with one
        self.click_no = 0
        self.ground = True
        self.ticking = False
        self.uuid_names = {}
        self.spawn_players = {}

    def join(self, wait_chunks=9, mode=1):
        self.login()
        self.wait_until(lambda c: len(c.chunks) >= wait_chunks and c.eid is not None, 10.0)
        self.ticking = True
        threading.Thread(target=self._tick, daemon=True).start()
        self.cmd(f"/gamemode {mode}")
        return self

    def _tick(self):
        while not self.closed:
            if self.ticking:
                try: self.move(*self.pos, on_ground=self.ground)
                except OSError: return
            time.sleep(0.05)

    def _dispatch(self, pid, b):
        super()._dispatch(pid, b)
        try:
            with self.lock: self._more(pid, b, time.monotonic())
        except (struct.error, IndexError, ValueError):
            pass

    def _more(self, pid, b, now):
        E = self.ents
        if pid == 0x04:
            e, p = dec_varint(b, 0); slot = struct.unpack_from(">h", b, p)[0]
            it, _ = read_slot(b, p + 2)
            E.setdefault(e, {"eid": e}).setdefault("equip", {})[slot] = it
        elif pid == 0x06:
            self.health = struct.unpack_from(">f", b, 0)[0]; self.dead = self.health <= 0
            self.food = dec_varint(b, 4)[0]
        elif pid == 0x0C:
            e, p = dec_varint(b, 0); p += 16
            x, y, z = struct.unpack_from(">iii", b, p); p += 16
            E[e] = {"eid": e, "type": "player", "kind": 0, "x": x / 32, "y": y / 32, "z": z / 32, "t": now, "meta": read_metadata(b, p)}
        elif pid == 0x0D:
            e, p = dec_varint(b, 0); self.collected.append((e, dec_varint(b, p)[0]))
        elif pid == 0x0E:
            o = base.parse_spawn_object(b)
            E[o["eid"]] = dict(o, type="object", t=now, meta={}, x0=o["x"], y0=o["y"], z0=o["z"])
        elif pid == 0x0F:
            e, p = dec_varint(b, 0); kind = b[p]
            x, y, z = struct.unpack_from(">iii", b, p + 1); p += 1 + 12 + 3
            vel = struct.unpack_from(">hhh", b, p)
            E[e] = {"eid": e, "type": "mob", "kind": kind, "x": x / 32, "y": y / 32, "z": z / 32, "vel": vel,
                    "x0": x / 32, "y0": y / 32, "z0": z / 32, "t": now, "meta": read_metadata(b, p + 6)}
        elif pid == 0x10:
            e, p = dec_varint(b, 0); t, p = dec_str(b, p); x, y, z, p = dec_pos(b, p)
            E[e] = {"eid": e, "type": "painting", "kind": t, "x": x, "y": y, "z": z, "t": now, "meta": {}}
        elif pid == 0x11:
            e, p = dec_varint(b, 0); x, y, z, n = struct.unpack_from(">iiih", b, p)
            E[e] = {"eid": e, "type": "orb", "kind": -1, "x": x / 32, "y": y / 32, "z": z / 32, "xp": n, "t": now, "meta": {}}
        elif pid == 0x12:
            e, p = dec_varint(b, 0); self.velocities.append((e,) + struct.unpack_from(">hhh", b, p))
        elif pid == 0x13:
            n, p = dec_varint(b, 0)
            for _ in range(n):
                e, p = dec_varint(b, p)
                if e in E: E[e]["gone"] = now
        elif pid in (0x15, 0x17):
            e, p = dec_varint(b, 0); d = struct.unpack_from(">bbb", b, p)
            if e in E:
                for k, v in zip("xyz", d): E[e][k] += v / 32
        elif pid == 0x18:
            e, p = dec_varint(b, 0); d = struct.unpack_from(">iii", b, p)
            if e in E:
                for k, v in zip("xyz", d): E[e][k] = v / 32
                E[e]["tps"] = E[e].get("tps", 0) + 1         # teleports received
        elif pid == 0x0B:
            eid, i = dec_varint(b, 0); self.anims.append((eid, b[i]))
        elif pid == 0x1A: self.statuses.append(struct.unpack_from(">ib", b, 0))
        elif pid == 0x1B:
            a, v, leash = struct.unpack_from(">iib", b, 0); self.attached[(a, leash)] = v
        elif pid == 0x1C:
            e, p = dec_varint(b, 0); E.setdefault(e, {"eid": e, "meta": {}}).setdefault("meta", {}).update(read_metadata(b, p))
        elif pid == 0x1D:
            e, p = dec_varint(b, 0); eff, amp = b[p], b[p + 1]; dur, _ = dec_varint(b, p + 2)
            if e == self.eid: self.effects[eff] = (amp, dur, now)
            else: E.setdefault(e, {"eid": e, "meta": {}}).setdefault("effects", {})[eff] = (amp, dur)
        elif pid == 0x1E:
            e, p = dec_varint(b, 0)
            if e == self.eid: self.effects.pop(b[p], None)
        elif pid == 0x1F: self.xp_bar = struct.unpack_from(">f", b, 0)[0]
        elif pid == 0x22:
            cx, cz = struct.unpack_from(">ii", b, 0); n, p = dec_varint(b, 8)
            for _ in range(n):
                h, y = b[p], b[p + 1]; st, p = dec_varint(b, p + 2)
                pos = (cx * 16 + (h >> 4), y, cz * 16 + (h & 15))
                self.blocks[pos] = st; self.block_log.append((now, pos, st))
        elif pid == 0x23:
            x, y, z, p = dec_pos(b, 0); self.block_log.append((now, (x, y, z), dec_varint(b, p)[0]))
        elif pid == 0x28:
            i = struct.unpack_from(">i", b, 0)[0]; x, y, z, p = dec_pos(b, 4)
            self.level_effects.append((i, x, y, z, struct.unpack_from(">i", b, p)[0]))
        elif pid == 0x29:
            n, p = dec_str(b, 0); x, y, z, v, pi = struct.unpack_from(">iiifB", b, p)
            self.sound_log.append((now, n, x / 8, y / 8, z / 8, v, pi))
        elif pid == 0x2D:
            wt, p = dec_str(b, 1); title, p = dec_str(b, p)
            size = {"minecraft:crafting_table": 10, "minecraft:anvil": 3, "minecraft:enchanting_table": 2}.get(wt, b[p])
            self.win = [b[0], wt, [EMPTY] * size, title, size]; self.win_props = {}
        elif pid == 0x2E: self.win = None
        elif pid == 0x2F:
            w = struct.unpack_from(">b", b, 0)[0]; s = struct.unpack_from(">h", b, 1)[0]; it, _ = read_slot(b, 3)
            if w == -1: self.cursor = it; self.cursor_updates += 1
            elif w == 0 and 0 <= s < 45: self.inv[s] = it
            elif self.win and w == self.win[0] and s < 200:
                while len(self.win[2]) <= s: self.win[2].append(EMPTY)
                self.win[2][s] = it
        elif pid == 0x30:
            w = b[0]; n = struct.unpack_from(">h", b, 1)[0]; p = 3; v = []
            for _ in range(n): it, p = read_slot(b, p); v.append(it)
            if w == 0: self.inv = (v + [EMPTY] * 45)[:45]
            elif self.win and w == self.win[0]:
                self.win[2] = v
                if len(v) == self.win[4] + 36: self.inv[9:45] = v[-36:]  # the player's own slots follow
        elif pid == 0x31:
            w, k, v = struct.unpack_from(">Bhh", b, 0); self.win_props[k] = v
        elif pid == 0x32: self.win_confirms.append(struct.unpack_from(">bhb", b, 0))
        elif pid == 0x35:
            x, y, z, p = dec_pos(b, 0); self.tiles[(x, y, z)] = (b[p], b[p + 1:])
        elif pid == 0x40: self.closed_by_server = dec_str(b, 0)[0]

    # -- actions
    def cmd(self, text, wait=0.12):
        n = len(self.chats); self.chat(text); time.sleep(wait)
        return self.chats[n:]

    def tp(self, x, y, z, wait=0.35):
        n = len(self.pos_corrections)
        self.chat(f"/tp {self.name} {x} {y} {z}")
        self.wait_until(lambda c: len(c.pos_corrections) > n, 15)    # returns as soon as it answers
        time.sleep(wait)

    def setblock(self, x, y, z, bid, meta=0):
        self.chat(f"/setblock {x} {y} {z} {bid} {meta}")

    def fill(self, a, b, bid):
        self.chat("/fill %d %d %d %d %d %d %d" % (*a, *b, bid)); time.sleep(0.15)

    def block(self, x, y, z):
        st = self.blocks.get((x, y, z))
        if st is None:
            c = self.chunks.get((x // 16, z // 16))
            st = base.chunk_get_block(c, x % 16, y, z % 16) if c else 0
        return st >> 4, st & 15

    def wait_block(self, pos, bid, timeout=5.0, meta=None):
        self.wait_until(lambda c: c.block(*pos)[0] == bid and (meta is None or c.block(*pos)[1] == meta), timeout)
        got = self.block(*pos)
        check(got[0] == bid and (meta is None or got[1] == meta), f"block at {pos} is {got}, expected {(bid, meta)}")
        return got

    def look(self, yaw, pitch):
        self.yaw, self.pitch = yaw, pitch
        self.send(0x05, struct.pack(">ffB", yaw, pitch, 1)); time.sleep(0.08)

    def look_at(self, x, y, z):
        dx, dy, dz = x - self.pos[0], y - (self.pos[1] + 1.62), z - self.pos[2]
        self.look(math.degrees(math.atan2(-dx, dz)), -math.degrees(math.atan2(dy, math.hypot(dx, dz))))

    def walk(self, x, z, y=None, speed=0.2):
        """Walk in steps the server accepts."""
        x0, y0, z0 = self.pos; y = y0 if y is None else y
        n = max(1, int(math.hypot(x - x0, z - z0) / speed) + 1)
        for i in range(1, n + 1):
            self.pos = (x0 + (x - x0) * i / n, y0 + (y - y0) * i / n, z0 + (z - z0) * i / n); time.sleep(0.05)
        time.sleep(0.1)

    def fall(self, blocks):
        """Drop like the client does: real speeds, then touch the ground."""
        x, y, z = self.pos; v = 0.0; end = y - blocks
        self.ground = False
        while y > end:
            v = (v + 0.08) * 0.98; y = max(end, y - v); self.pos = (x, y, z); time.sleep(0.05)
        self.ground = True; time.sleep(0.25)

    def put(self, slot, stack):
        """Creative inventory action with a raw stack, without waiting."""
        self.send(0x10, struct.pack(">h", slot) + write_slot(stack)); self.inv[slot] = stack

    def give(self, slot, item, count=1, meta=0, ench=None):
        """Creative inventory action. Slot 36 is the first hotbar slot."""
        self.send(0x10, struct.pack(">h", slot) + write_slot((item, count, meta, nbt_enchants(ench) if ench else b"")))
        self.inv[slot] = (item, count, meta, nbt_enchants(ench) if ench else b"")
        time.sleep(0.06)

    def survive(self):
        self.cmd("/gamemode 0", 0.3)

    def use(self, x=-1, y=255, z=-1, face=255, item=None, cursor=(8, 8, 8)):
        it = item if item is not None else self.held_item()
        self.send(0x08, enc_pos(x, y, z) + bytes([face]) + write_slot(it) + bytes(cursor))

    def use_on(self, pos, face=1, cursor=(8, 8, 8)):
        self.use(*pos, face, cursor=cursor); time.sleep(0.12)

    held = 0

    def hold(self, i):
        self.held = i; super().hold(i); time.sleep(0.06)

    def held_item(self):
        return self.inv[36 + self.held]

    def swing(self): self.send(0x0A)

    def attack(self, eid): self.swing(); self.send(0x02, enc_varint(eid) + enc_varint(1))

    def interact(self, eid): self.send(0x02, enc_varint(eid) + enc_varint(0)); time.sleep(0.1)

    def action(self, code, jump=0): self.send(0x0B, enc_varint(self.eid) + enc_varint(code) + enc_varint(jump))

    def steer(self, side, forward, flags=0): self.send(0x0C, struct.pack(">ffB", side, forward, flags))

    def release(self): self.dig(5, 0, 0, 0, 0)

    def mine(self, pos, seconds):
        """Dig for this long, then say it is finished."""
        self.dig(0, *pos); end = time.monotonic() + seconds
        while time.monotonic() < end: self.swing(); time.sleep(0.05)
        self.dig(2, *pos); time.sleep(0.15)

    def click(self, slot, button=0, mode=0, item=None, wait=0.09):
        w = self.win[0] if self.win else 0
        slots = self.win[2] if self.win else self.inv
        it = item if item is not None else (slots[slot] if 0 <= slot < len(slots) else EMPTY)
        self.confirm_no += 1
        self.send(0x0E, struct.pack(">BhbhB", w, slot, button, self.confirm_no, mode) + write_slot(it)); self.click_no += 1; time.sleep(wait)

    def settle(self, timeout=3.0):
        """Wait until the server has answered every click."""
        self.wait_until(lambda c: c.cursor_updates >= c.click_no, timeout)
        check(self.cursor_updates >= self.click_no, "clicks without an answer")

    def close_window(self):
        self.send(0x0D, bytes([self.win[0] if self.win else 0])); self.win = None; time.sleep(0.12)

    def open(self, pos, kind):
        self.win = None; self.use_on(pos)
        self.wait_until(lambda c: c.win is not None, 8.0)    # returns as soon as it opens
        check(self.win is not None and kind in self.win[1], f"window {self.win and self.win[1]} instead of {kind}")
        time.sleep(0.1)
        return self.win

    def count(self, item, meta=None):
        return sum(s[1] for s in self.inv if s[0] == item and (meta is None or s[2] == meta))

    # -- entities
    def mobs(self, kind=None, type_="mob", since=0.0):
        with self.lock:
            return [e for e in self.ents.values() if e.get("type") == type_ and "gone" not in e
                    and (kind is None or e["kind"] == kind) and e.get("t", 0) >= since]

    def items(self, item=None):
        return [e for e in self.mobs(2, "object") if item is None or e["meta"].get(10, EMPTY)[0] == item]

    def summon(self, name, kind, at=None):
        """Summon next to the player and return the entity."""
        before = {e["eid"] for e in self.mobs(kind)}
        self.chat(f"/summon {name}")
        self.wait_until(lambda c: any(e["eid"] not in before for e in c.mobs(kind)), 3)
        new = [e for e in self.mobs(kind) if e["eid"] not in before]
        check(new, f"/summon {name} shows nothing")
        time.sleep(0.1)
        return new[0]

    def dist(self, e): return math.dist(self.pos, (e["x"], e["y"], e["z"]))

    def respawn(self): self.send(0x16, enc_varint(0)); time.sleep(0.6)

    def heard(self, name, since=0.0): return [s for s in self.sound_log if name in s[1] and s[0] >= since]


# ---------------------------------------------------------------- arena and runner
FLOOR = 100


# ---------------------------------------------------------------- watching mobs
def pen(a, x0=2, z0=2, x1=14, z1=14, h=2, block=1):
    """Walls that keep mobs in sight."""
    for y in range(FLOOR + 1, FLOOR + 1 + h):
        a.fill((x0, y, z0), (x1, y, z0), block); a.fill((x0, y, z1), (x1, y, z1), block)
        a.fill((x0, y, z0), (x0, y, z1), block); a.fill((x1, y, z0), (x1, y, z1), block)


def path(a, eid, seconds, every=0.25):
    """Positions of an entity over time."""
    out = []; end = time.monotonic() + seconds
    while time.monotonic() < end:
        e = a.ents.get(eid)
        if e is None or "gone" in e: break
        out.append((e["x"], e["y"], e["z"])); time.sleep(every)
    return out


def roamed(points):
    if not points: return 0.0
    return max(math.hypot(p[0] - points[0][0], p[2] - points[0][2]) for p in points)


def hits_to_kill(a, ent, most=40):
    eid = ent["eid"]; a.cmd("/gamemode 0", 0.3)
    for n in range(1, most + 1):
        e = a.ents.get(eid)
        if e is None or "gone" in e: return n - 1
        a.tp(round(e["x"] + 1.2, 2), round(e["y"], 2), round(e["z"], 2), 0.05)
        a.look_at(e["x"], e["y"] + 0.6, e["z"]); a.attack(eid); time.sleep(0.6)
    return most


def dropped(a, since):
    with a.lock:
        got = {e["meta"].get(10, EMPTY)[0] for e in list(a.ents.values())
               if e.get("type") == "object" and e.get("kind") == 2 and e.get("t", 0) >= since}
    return got | {s[0] for s in a.inv if s[0] > 0}


class Arena:
    """A fresh server with a stone platform in the air, far from any terrain."""

    def __init__(self, **props):
        self.props = {"spawn-monsters": "false", "spawn-animals": "false", "level-seed": "424242"}
        self.floor = props.pop("floor", 1)
        self.size = props.pop("size", 12)
        self.at = props.pop("at", (8, 8))
        self.mode = props.pop("mode", 1)
        self.props.update({k.replace("_", "-"): str(v) for k, v in props.items()})
        self.players = []

    def __enter__(self):
        self.srv = IsolatedServer(self.props, ops=["Anna", "Bob", "Cleo"]).start()
        a = self.player("Anna")
        self.a = a
        if self.floor:
            x, z = self.at; s = self.size
            a.fill((x - s, FLOOR, z - s), (x + s, FLOOR, z + s), self.floor)
            a.tp(x + .5, FLOOR + 1, z + .5)
        if self.mode != 1: a.cmd(f"/gamemode {self.mode}", 0.25)
        return self

    def player(self, name, mode=1):
        p = Player(self.srv.port, name); self.players.append(p)
        return p.join(mode=mode)

    def restart(self):
        for p in self.players: p.close()
        self.players = []; time.sleep(0.2)
        self.srv.stop_keep(); self.srv.start()

    def __exit__(self, *_):
        for p in self.players: p.close()
        self.srv.stop()


def _stop_keep(self):
    """SIGTERM and wait, but keep the world folder."""
    self.proc.terminate(); self.proc.wait(timeout=10); self.log_f.close()


IsolatedServer.stop_keep = _stop_keep


def proof(line, tries=1):
    """Register a proof for one line of FEATURES.md (its exact first column)."""
    def deco(fn):
        PROOFS.append((line, fn, tries)); return fn
    return deco


def run_one(entry):
    line, fn, tries = entry
    t = time.monotonic(); err = ""
    for _ in range(tries):
        try:
            return line, fn.__name__, True, str(fn()), time.monotonic() - t
        except Failed as e: err = str(e)
        except Exception as e:
            err = f"{type(e).__name__}: {e} @ " + " < ".join(f"{f.name}:{f.lineno}" for f in reversed(traceback.extract_tb(e.__traceback__)[-3:]))
    return line, fn.__name__, False, err, time.monotonic() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-k", default="", help="only the proofs whose function or line contains this text (comma separated)")
    ap.add_argument("-j", type=int, default=4)
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    keys = [k for k in a.k.lower().split(",") if k]
    todo = [p for p in PROOFS if not keys or any(k in (p[0] + " " + p[1].__name__).lower() for k in keys)]
    with ThreadPoolExecutor(a.j) as pool: res = list(pool.map(run_one, todo))
    for line, name, ok, ev, dt in res:
        print(f"[{'PASS' if ok else 'FAIL'}] {line} [{name}] ({dt:.1f}s) -- {ev[:330]}")
    good = sum(r[2] for r in res)
    print(f"\n{good}/{len(res)} proofs passed")
    if a.json: json.dump([dict(zip(("line", "proof", "ok", "evidence", "seconds"), r)) for r in res], open(a.json, "w"), ensure_ascii=False, indent=1)
    sys.exit(0 if good == len(res) else 1)
