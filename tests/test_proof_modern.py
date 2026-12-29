#!/usr/bin/env python3
"""A 1.21.1 client (protocol 767), or a 1.20.6 one (766), plays next to a 1.8.9 one.

The expected block states, items and entity types are the vanilla 1.21.1
numbers, written here by hand so that the server's own tables are checked."""
import json
import socket
import struct
import threading
import time
import zlib

from prooflib import *

Y = 101
STONE, DIRT, COBBLESTONE, CHEST, CHEST_LEFT, CHEST_RIGHT = 1, 10, 14, 2955, 2957, 2959
FENCE_ALONE, FENCE_EAST, FENCE_WEST, FENCE_BOTH = 5848, 5832, 5847, 5831
WIRE_CROSS, DOOR_LOWER, DOOR_UPPER = 3558, 4653, 4645
STAIR_EAST, STAIR_SOUTH = 2945, 2905  # oak, bottom, straight, dry
ITEM_STONE, ITEM_DIRT, TYPE_ZOMBIE, TYPE_PLAYER = 1, 28, 124, 128
ITEM_SIGN, TYPE_MINECART = 886, 69
ITEM_SWORD = 838
ITEM_BOOK_AND_QUILL, ITEM_EMPTY_MAP, ITEM_FILLED_MAP, ITEM_POTION = 1091, 1101, 982, 998
ITEM_EMERALD = 806


def varint(n):
    n &= 0xFFFFFFFF
    out = b""
    while True:
        byte = n & 0x7F
        n >>= 7
        if not n:
            return out + bytes([byte])
        out += bytes([byte | 0x80])


def read_varint(data, at):
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, at
        shift += 7


def string(text):
    raw = text.encode()
    return varint(len(raw)) + raw


def position(x, y, z):
    return struct.pack(">Q", (x & 0x3FFFFFF) << 38 | (z & 0x3FFFFFF) << 12 | (y & 0xFFF))


def unposition(value):
    signed = lambda v, bits: v - (1 << bits) if v >> (bits - 1) else v
    return signed(value >> 38, 26), signed(value & 0xFFF, 12), signed(value >> 12 & 0x3FFFFFF, 26)


def skip_nbt(data, at, kind):
    """Past one network NBT value of the given tag type."""
    fixed = {1: 1, 2: 2, 3: 4, 4: 8, 5: 4, 6: 8}
    if kind in fixed:
        return at + fixed[kind]
    if kind == 8:
        return at + 2 + struct.unpack_from(">H", data, at)[0]
    if kind in (7, 11, 12):
        return at + 4 + struct.unpack_from(">i", data, at)[0] * {7: 1, 11: 4, 12: 8}[kind]
    if kind == 9:
        inner, n = data[at], struct.unpack_from(">i", data, at + 1)[0]
        at += 5
        for _ in range(n):
            at = skip_nbt(data, at, inner)
        return at
    while data[at]:
        inner = data[at]
        at = skip_nbt(data, at + 3 + struct.unpack_from(">H", data, at + 1)[0], inner)
    return at + 1


def skip_component(data, at):
    kind, at = read_varint(data, at)
    if kind in (3, 26):  # damage, map id
        return read_varint(data, at)[1]
    if kind == 5:  # custom name
        return skip_nbt(data, at + 1, data[at])
    if kind in (9, 23):  # enchantments
        n, at = read_varint(data, at)
        for _ in range(2 * n):
            _, at = read_varint(data, at)
        return at + 1
    if kind == 31:  # potion: id only
        _, at = read_varint(data, at + 1)
        return at + 3
    if kind == 33:
        n, at = read_varint(data, at)
        for _ in range(n):
            size, at = read_varint(data, at)
            at += size + 1
        return at
    if kind == 34:
        size, at = read_varint(data, at)
        size, at = read_varint(data, at + size + 1)
        _, at = read_varint(data, at + size)
        n, at = read_varint(data, at)
        for _ in range(n):
            at = skip_nbt(data, at + 1, data[at]) + 1
        return at + 1
    raise AssertionError(f"unexpected item component {kind}")


def container(data, at, size, direct_from):
    bits = data[at]
    at += 1
    palette = None
    if bits == 0:
        value, at = read_varint(data, at)
        _, at = read_varint(data, at)
        return [value] * size, at
    if bits < direct_from:
        n, at = read_varint(data, at)
        palette = []
        for _ in range(n):
            value, at = read_varint(data, at)
            palette.append(value)
    n, at = read_varint(data, at)
    longs = struct.unpack_from(f">{n}Q", data, at)
    at += 8 * n
    per = 64 // bits
    values = [longs[i // per] >> (i % per * bits) & ((1 << bits) - 1) for i in range(size)]
    return [palette[v] for v in values] if palette else values, at


class Modern:
    def __init__(self, port, name, protocol=767):
        self.protocol = protocol
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=20)
        self.buffer = b""
        self.threshold = None
        self.lock = threading.RLock()
        self.name = name
        self.blocks, self.changes, self.ents, self.chats = {}, {}, {}, []
        self.slots, self.registries, self.seen = {}, [], {}
        self.block_entities, self.packets = {}, []
        self.eid = None
        self.pos = None
        self.health = None
        self.kicked = None
        self.closed = False
        self.sequence = 0
        self.login(port)
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._tick, daemon=True).start()

    # -- frames
    def send(self, pid, body=b""):
        data = varint(pid) + body
        if self.threshold is not None:
            data = (varint(len(data)) + zlib.compress(data)) if len(data) >= self.threshold else b"\0" + data
        with self.lock:
            self.sock.sendall(varint(len(data)) + data)

    def _exactly(self, n):
        while len(self.buffer) < n:
            got = self.sock.recv(65536)
            if not got:
                raise OSError("closed")
            self.buffer += got
        out, self.buffer = self.buffer[:n], self.buffer[n:]
        return out

    def receive(self):
        length = shift = 0
        while True:
            byte = self._exactly(1)[0]
            length |= (byte & 0x7F) << shift
            if not byte & 0x80:
                break
            shift += 7
        data = self._exactly(length)
        if self.threshold is not None:
            size, at = read_varint(data, 0)
            data = zlib.decompress(data[at:]) if size else data[at:]
        pid, at = read_varint(data, 0)
        return pid, data[at:]

    # -- login and configuration
    def login(self, port):
        self.send(0, varint(self.protocol) + string("127.0.0.1") + struct.pack(">H", port) + varint(2))
        self.send(0, string(self.name) + bytes(16))
        pid, body = self.receive()
        check(pid == 3, f"expected Set Compression, got {pid} {body[:80]}")
        self.threshold = read_varint(body, 0)[0]
        pid, body = self.receive()
        check(pid == 2, f"expected Login Success, got {pid}")
        self.send(3)
        while True:
            pid, body = self.receive()
            if pid == 7:
                n, at = read_varint(body, 0)
                self.registries.append(body[at:at + n].decode())
            if pid == 3:
                break
        self.send(3)

    # -- play
    def _read(self):
        try:
            while True:
                pid, body = self.receive()
                with self.lock:
                    self.seen[pid] = self.seen.get(pid, 0) + 1
                    self.packets.append((pid, body))
                    self._play(pid, body)
        except (OSError, zlib.error):
            self.closed = True

    def _tick(self):
        while not self.closed:
            if self.pos:
                try:
                    self.send(0x1A, struct.pack(">ddd?", *self.pos, True))
                except OSError:
                    return
            time.sleep(0.05)

    def _play(self, pid, body):
        if pid == 0x26:
            self.send(0x18, body)
        elif pid == 0x40:
            x, y, z = struct.unpack_from(">ddd", body, 0)
            teleport, _ = read_varint(body, 33)
            self.send(0x00, varint(teleport))
            self.pos = (x, y, z)
        elif pid == 0x2B:
            self.eid = struct.unpack_from(">i", body, 0)[0]
        elif pid == 0x27:
            self._chunk(body)
        elif pid == 0x09:
            x, y, z = unposition(struct.unpack_from(">Q", body, 0)[0])
            self.changes[x, y, z] = read_varint(body, 8)[0]
        elif pid == 0x6C:
            self.chats.append(body)
        elif pid == 0x01:
            eid, at = read_varint(body, 0)
            kind, at = read_varint(body, at + 16)
            self.ents[eid] = (kind, struct.unpack_from(">ddd", body, at))
        elif pid == 0x13:
            at = 1
            _, at = read_varint(body, at)
            n, at = read_varint(body, at)
            for slot in range(n):
                at = self._slot(body, at, slot)
        elif pid == 0x5D:
            self.health = struct.unpack_from(">f", body, 0)[0]
        elif pid == 0x1D:
            self.kicked = body

    def _slot(self, body, at, slot):
        count, at = read_varint(body, at)
        if not count:
            self.slots[slot] = None
            return at
        item, at = read_varint(body, at)
        added, at = read_varint(body, at)
        _, at = read_varint(body, at)
        for _ in range(added):
            at = skip_component(body, at)
        self.slots[slot] = (item, count)
        return at

    def _chunk(self, body):
        cx, cz = struct.unpack_from(">ii", body, 0)
        at = 8
        check(body[at:at + 2] == b"\x0a\x0c", "heightmaps are not a compound of longs")
        n = struct.unpack_from(">H", body, at + 2)[0]
        at += 4 + n
        longs = struct.unpack_from(">i", body, at)[0]
        check(longs == 37, f"heightmap of {longs} longs")
        at += 4 + 8 * longs + 1
        size, at = read_varint(body, at)
        end = at + size
        section = -4
        while at < end:
            at += 2
            states, at = container(body, at, 4096, 9)
            _, at = container(body, at, 64, 4)
            for i, state in enumerate(states):
                if state:
                    self.blocks[cx * 16 + (i & 15), section * 16 + (i >> 8), cz * 16 + (i >> 4 & 15)] = state
            section += 1
        check(section == 20, f"{section + 4} sections in the overworld")
        n, at = read_varint(body, end)
        for _ in range(n):
            packed, y = struct.unpack_from(">Bh", body, at)
            kind, at = read_varint(body, at + 3)
            at += 1
            self.block_entities[cx * 16 + (packed >> 4), y, cz * 16 + (packed & 15)] = kind

    def block(self, x, y, z):
        with self.lock:
            return self.changes.get((x, y, z), self.blocks.get((x, y, z), 0))

    def wait(self, what, seconds=8):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            with self.lock:
                if what():
                    return True
            time.sleep(0.05)
        return False

    def got(self, pid, containing=b""):
        with self.lock:
            return [body for p, body in self.packets if p == pid and containing in body]

    def chat(self, text):
        self.send(0x06, string(text) + struct.pack(">qq", 0, 0) + b"\0\0\0\0\0")

    def command(self, text):
        self.send(0x04, string(text))

    def dig(self, x, y, z):
        self.sequence += 1
        self.send(0x24, varint(0) + position(x, y, z) + b"\x01" + varint(self.sequence))

    def place(self, x, y, z, face=1):
        self.sequence += 1
        self.send(0x38, varint(0) + position(x, y, z) + varint(face)
                  + struct.pack(">fff?", 0.5, 1.0, 0.5, False) + varint(self.sequence))

    def creative(self, slot, item, count=64):
        self.send(0x32, struct.pack(">h", slot) + varint(count) + varint(item) + varint(0) + varint(0))

    def close(self):
        self.closed = True
        self.sock.close()


def join(w, protocol=767):
    m = Modern(w.srv.port, "Bob", protocol)        # Bob is an operator
    check(m.wait(lambda: m.pos and m.blocks, 10), f"never spawned: pos {m.pos}, {len(m.blocks)} blocks")
    return m


def show(m, a, x=10, z=10):
    a.tp(x + .5, Y, z + .5)
    m.command(f"tp Bob {x + .5} {Y} {z - 1.5}")
    check(m.wait(lambda: m.pos and abs(m.pos[0] - x - .5) < 1 and abs(m.pos[2] - z + 1.5) < 1), f"tp ignored: {m.pos}")


@proof("1.21.1 : statut du serveur")
def status():
    with Arena(size=4) as w:
        s = socket.create_connection(("127.0.0.1", w.srv.port), timeout=5)
        hello = varint(0) + varint(767) + string("127.0.0.1") + struct.pack(">H", w.srv.port) + varint(1)
        s.sendall(varint(len(hello)) + hello + b"\x01\x00")
        data = b""
        while b'"players"' not in data:
            got = s.recv(4096)
            check(got, "no status")
            data += got
        s.close()
        text = data[data.index(b"{"):data.rindex(b"}") + 1]
        version = json.loads(text)["version"]
        check(version == {"name": "1.21.1", "protocol": 767}, f"status says {version}")
    return "the server list shows 1.21.1 to a 1.21.1 client"


# 1.20.6 numbers some items differently: the diamond sword is one lower than in 1.21.1.
OLDER_SWORD = 837


@proof("1.20.6 : statut, registres et numéros d'objets")
def older_version():
    with Arena(size=16) as w:
        s = socket.create_connection(("127.0.0.1", w.srv.port), timeout=5)
        hello = varint(0) + varint(766) + string("127.0.0.1") + struct.pack(">H", w.srv.port) + varint(1)
        s.sendall(varint(len(hello)) + hello + b"\x01\x00")
        data = b""
        while b'"players"' not in data:
            got = s.recv(4096)
            check(got, "no status")
            data += got
        s.close()
        version = json.loads(data[data.index(b"{"):data.rindex(b"}") + 1])["version"]
        check(version == {"name": "1.20.6", "protocol": 766}, f"status says {version}")
        a = w.a
        m = join(w, 766)
        check(len(m.registries) == 8 and "minecraft:enchantment" not in m.registries, f"registries {m.registries}")
        check(m.wait(lambda: m.block(8, 100, 8) == STONE, 10), f"platform is {m.block(8, 100, 8)}")
        m.command("gamemode 1")
        time.sleep(0.4)
        m.creative(36, OLDER_SWORD, 1); m.send(0x2F, struct.pack(">h", 0))
        time.sleep(1)
        m.close()
        time.sleep(0.8)
        again = join(w, 766)
        check(again.wait(lambda: again.slots.get(36) == (OLDER_SWORD, 1), 5), f"1.20.6 reads back {again.slots.get(36)}")
        again.close()
        time.sleep(0.8)
        newer_one = join(w)
        check(newer_one.wait(lambda: newer_one.slots.get(36) == (ITEM_SWORD, 1), 5),
              f"1.21.1 reads {newer_one.slots.get(36)} for the same sword")
        newer_one.close()
    return "a 1.20.6 client joins, gets its own registries, and both versions read the same sword"


@proof("1.21.1 : connexion, monde et blocs reliés à leurs voisins")
def world():
    with Arena(size=24) as w:
        a = w.a
        a.fill((4, Y, 6), (6, Y, 6), 85)
        a.setblock(9, Y, 6, 55)
        a.setblock(11, Y, 6, 64, 0); a.setblock(11, Y + 1, 6, 64, 9)  # upper half, hinge on the right
        a.setblock(13, Y, 6, 54, 2); a.setblock(14, Y, 6, 54, 2)
        a.setblock(16, Y, 6, 53, 0); a.setblock(17, Y, 6, 53, 2)  # a corner of stairs
        time.sleep(0.5)
        m = join(w)
        check({"minecraft:dimension_type", "minecraft:worldgen/biome", "minecraft:damage_type"} <= set(m.registries),
              f"registries {m.registries}")
        check(m.wait(lambda: m.block(8, 100, 8) == STONE, 10), f"platform is {m.block(8, 100, 8)}")
        show(m, a, 10, 10)
        fences = [m.block(x, Y, 6) for x in (4, 5, 6)]
        check(fences == [FENCE_EAST, FENCE_BOTH, FENCE_WEST], f"fences {fences}")
        check(m.block(9, Y, 6) == WIRE_CROSS, f"lone wire {m.block(9, Y, 6)}")
        door = (m.block(11, Y, 6), m.block(11, Y + 1, 6))
        check(door == (DOOR_LOWER, DOOR_UPPER), f"door {door}")
        chests = {m.block(13, Y, 6), m.block(14, Y, 6)}
        check(chests == {CHEST_LEFT, CHEST_RIGHT}, f"double chest {chests}")
        stairs = (m.block(16, Y, 6), m.block(17, Y, 6))
        check(stairs == (STAIR_EAST + 8, STAIR_SOUTH), f"stair corner {stairs}")  # outer right
        a.setblock(5, Y, 6, 0)
        check(m.wait(lambda: m.block(5, Y, 6) == 0 and m.block(4, Y, 6) == FENCE_ALONE
                     and m.block(6, Y, 6) == FENCE_ALONE), "fences stay joined to a removed one")
        a.setblock(5, Y, 6, 85)
        check(m.wait(lambda: m.block(5, Y, 6) == FENCE_BOTH and m.block(4, Y, 6) == FENCE_EAST), "fence not joined again")
        m.close()
    return "joins, gets the registries and the chunks; fences, wire, door and double chest have the right states"


def thrown_away(m):
    """The chunks a vanilla client would drop: it only keeps those within 13 of
    the centre it was told last, and believes itself at (0, 0) after a respawn."""
    centre, kept, dropped = (0, 0), 0, 0
    signed = lambda v: v - (1 << 32) if v >> 31 else v
    with m.lock:
        for pid, body in m.packets:
            if pid == 0x47:
                centre = (0, 0)
            elif pid == 0x54:
                x, at = read_varint(body, 0)
                centre = (signed(x), signed(read_varint(body, at)[0]))
            elif pid == 0x27:
                cx, cz = struct.unpack_from(">ii", body, 0)
                near = abs(cx - centre[0]) <= 13 and abs(cz - centre[1]) <= 13
                kept, dropped = kept + near, dropped + (not near)
    return kept, dropped


@proof("1.21.1 : aucun chunk perdu loin du centre du monde")
def far_chunks():
    with Arena(size=8, view_distance=3) as w:
        m = join(w)
        m.command("tp Bob 3000 120 3000")
        check(m.wait(lambda: m.pos and abs(m.pos[0] - 3000) < 2), f"tp ignored: {m.pos}")
        m.command("setworldspawn")
        m.command("tp Bob 8 120 8")
        check(m.wait(lambda: abs(m.pos[0] - 8) < 2), f"tp back ignored: {m.pos}")
        m.command("kill")
        check(m.wait(lambda: m.health == 0), "Bob does not die")
        before = len(m.got(0x27))
        m.send(0x09, varint(0))
        check(m.wait(lambda: len(m.got(0x27)) >= before + 49, 15), f"{len(m.got(0x27)) - before} chunks after respawning")
        kept, dropped = thrown_away(m)
        check(not dropped, f"{dropped} chunks thrown away after respawning far away ({kept} kept)")
        check(m.wait(lambda: abs(m.pos[0] - 3000) < 40), f"respawned at {m.pos}")
        m.close(); time.sleep(0.5)
        again = join(w)
        check(again.wait(lambda: len(again.got(0x27)) >= 49, 15), f"{len(again.got(0x27))} chunks on joining again")
        kept, lost = thrown_away(again)
        check(not lost, f"{lost} chunks thrown away on joining again far away ({kept} kept)")
        again.close()
    return f"respawn and reconnection 3000 blocks out: every chunk is kept ({kept} on joining)"


@proof("1.21.1 : poser, casser, parler avec un joueur 1.8.9")
def play():
    with Arena(size=24) as w:
        a = w.a
        m = join(w)
        show(m, a)
        a.setblock(8, Y, 8, 4)
        check(m.wait(lambda: m.block(8, Y, 8) == COBBLESTONE), f"1.8 block seen as {m.block(8, Y, 8)}")
        m.command("gamemode 1")
        m.creative(36, ITEM_STONE); m.send(0x2F, struct.pack(">h", 0))
        time.sleep(0.4)
        m.place(12, Y - 1, 10)
        check(a.wait_until(lambda c: c.block(12, Y, 10) == (1, 0), 5), f"1.8 does not see the stone: {a.block(12, Y, 10)}")
        check(m.wait(lambda: m.block(12, Y, 10) == STONE), "no block change sent back")
        m.dig(12, Y, 10)
        check(a.wait_until(lambda c: c.block(12, Y, 10) == (0, 0), 5), "1.8 still sees the dug block")
        m.chat("salut de la 1.21")
        check(a.wait_until(lambda c: any("salut de la 1.21" in line for line in c.chats), 5), f"chat lost: {a.chats[-3:]}")
        a.chat("salut de la 1.8")
        check(m.wait(lambda: any(b"salut de la 1.8" in c for c in m.chats)), "1.8 chat not received")
        time.sleep(12)
        check(m.seen.get(0x26, 0) >= 1 and not m.closed and not m.kicked, f"keep alive {m.seen.get(0x26)}")
        m.close()
    return "blocks placed and dug on either side are seen on the other, chat passes both ways, keep alive held"


@proof("1.21.1 : entités, joueurs et inventaire")
def entities():
    with Arena(size=24) as w:
        a = w.a
        a.cmd(f"/summon Zombie 6 {Y} 14", 0.5)
        m = join(w)
        show(m, a)
        check(m.wait(lambda: {TYPE_ZOMBIE, TYPE_PLAYER} <= {k for k, _ in m.ents.values()}, 10),
              f"entities {sorted({k for k, _ in m.ents.values()})}")
        check(a.wait_until(lambda c: any(abs(e.get("x", 0) - 10.5) < 1 and abs(e.get("z", 0) - 8.5) < 1
                                         for e in c.ents.values()), 5), "1.8 does not see the newcomer move")
        m.command("gamemode 1")
        m.creative(37, ITEM_DIRT, 5)
        time.sleep(0.4)
        m.command("gamemode 0")
        time.sleep(0.4)
        # Pick the dirt up in slot 37 and put it down in slot 9, as a survival player.
        click = lambda slot, changes, cursor: m.send(
            0x0E, b"\0" + varint(0) + struct.pack(">hb", slot, 0) + varint(0) + varint(len(changes))
            + b"".join(struct.pack(">h", s) + i for s, i in changes) + cursor)
        dirt = varint(5) + varint(ITEM_DIRT) + varint(0) + varint(0)
        click(37, [(37, varint(0))], dirt)
        time.sleep(0.3)
        click(9, [(9, dirt)], varint(0))
        time.sleep(0.5)
        m.close()
        time.sleep(0.8)
        again = join(w)
        check(again.wait(lambda: again.slots.get(9) == (ITEM_DIRT, 5), 5),
              f"inventory after the clicks: {[(s, i) for s, i in again.slots.items() if i]}")
        check(again.slots.get(37) is None, f"the dirt is still in 37: {again.slots.get(37)}")
        again.close()
    return "sees mobs and players with their 1.21.1 types, is seen moving, and its survival clicks are saved"


@proof("1.21.1 : titres, scores, panneaux, boss et monture")
def extras():
    with Arena(size=24, at=(8, 8)) as w:
        a = w.a
        a.setblock(13, Y, 6, 54, 2)
        time.sleep(0.3)
        m = join(w)
        show(m, a)
        check(m.wait(lambda: m.block_entities.get((13, Y, 6)) == 1), f"the chest has no block entity: {m.block_entities}")
        a.cmd("/title Bob title Salut la 1.21")
        check(m.wait(lambda: m.got(0x65, b"Salut la 1.21")), "no title")
        a.cmd("/scoreboard objectives add pts dummy Points")
        a.cmd("/scoreboard objectives setdisplay sidebar pts")
        a.cmd("/scoreboard players set Bob pts 7")
        check(m.wait(lambda: m.got(0x5E, b"Points") and m.got(0x57, b"\x01\x03pts")
                     and m.got(0x61, b"\x03Bob\x03pts\x07")), "no sidebar score")
        m.command("gamemode 1")
        m.creative(36, ITEM_SIGN); m.send(0x2F, struct.pack(">h", 0))
        time.sleep(0.4)
        m.place(11, Y - 1, 10)
        check(m.wait(lambda: m.got(0x34)), "the sign editor does not open")
        m.send(0x35, position(11, Y, 10) + b"\x01" + b"".join(string(t) for t in ("Bonjour", "la 1.8", "", "")))
        check(m.wait(lambda: m.got(0x07, b"Bonjour")), "the sign text does not come back")
        m.creative(36, ITEM_SWORD, 1)
        time.sleep(0.4)
        m.command("enchant Bob 16 5")
        check(m.wait(lambda: m.got(0x15, b"\x09\x01\x20\x05\x01") or m.got(0x13, b"\x09\x01\x20\x05\x01")),
              "the sword does not look enchanted")
        a.cmd(f"/summon WitherBoss 8 {Y + 3} 16", 0.5)
        check(m.wait(lambda: m.got(0x0A, b"Wither")), "no boss bar")
        a.cmd("/kill @e[type=WitherBoss]", 0.5)
        check(m.wait(lambda: any(body[16:] == b"\x01" for body in m.got(0x0A))), "the boss bar stays")
        a.cmd("/vehicle cart", 0.5)
        check(m.wait(lambda: TYPE_MINECART in {k for k, _ in m.ents.values()}), "no minecart")
        cart = next(e for e, (k, _) in m.ents.items() if k == TYPE_MINECART)
        m.send(0x16, varint(cart) + varint(0) + varint(0) + b"\0")
        aboard = varint(cart) + varint(1) + varint(m.eid)
        check(m.wait(lambda: m.got(0x5F, aboard)), f"not seen as riding: {m.got(0x5F)}")
        m.send(0x25, varint(m.eid) + varint(0) + varint(0))
        check(m.wait(lambda: m.got(0x5F, varint(cart) + varint(0))), "never gets off")
        a.setblock(18, Y, 18, 46); a.setblock(19, Y, 18, 152)
        check(m.wait(lambda: m.got(0x20), 9), "no explosion")
        check(not m.closed and not m.kicked, "the 1.21 client was dropped")
        m.close()
    return "chest, title, score, sign written from 1.21, enchanted sword, wither bar, minecart ride and TNT all arrive"


def click(m, window, slot, changes, cursor):
    """A left click, with what the client now shows in the changed slots."""
    m.send(0x0E, bytes([window]) + varint(0) + struct.pack(">hb", slot, 0) + varint(0)
           + varint(len(changes)) + b"".join(struct.pack(">h", at) + item for at, item in changes) + cursor)


def stack(item, count=1):
    return varint(count) + varint(item) + varint(0) + varint(0)


def open_at(m, x, y, z):
    before = len(m.got(0x33))
    m.place(x, y, z)
    check(m.wait(lambda: len(m.got(0x33)) > before), f"no window opened at {x} {y} {z}")
    return read_varint(m.got(0x33)[-1], 0)[0]


@proof("1.21.1 : table d'enchantement, enclume et balise")
def windows():
    empty = varint(0)
    with Arena(size=16) as w:
        a = w.a
        a.setblock(12, Y, 10, 116)
        a.setblock(8, Y, 10, 145)
        a.fill((9, Y - 1, 12), (11, Y - 1, 14), 42)
        a.setblock(10, Y, 13, 138)
        m = join(w)
        show(m, a)
        m.command("gamemode 1")
        sword = stack(ITEM_SWORD)
        m.creative(36, ITEM_SWORD, 1)
        time.sleep(0.3)
        table = open_at(m, 12, Y, 10)
        click(m, table, 29, [(29, empty)], sword)
        click(m, table, 0, [(0, sword)], empty)
        check(m.wait(lambda: any(struct.unpack_from(">h", b, 1)[0] == 4 and struct.unpack_from(">h", b, 3)[0] >= 0
                                 for b in m.got(0x14))), "no enchantment offered")
        clue = [struct.unpack_from(">h", b, 3)[0] for b in m.got(0x14) if struct.unpack_from(">h", b, 1)[0] == 4]
        check(clue[-1] < 42, f"the offer names enchantment {clue[-1]}, past the 42 sent at login")
        m.send(0x0D, bytes([table]) + varint(0))  # first button
        enchanted = varint(ITEM_SWORD) + varint(1) + varint(0) + varint(9)
        check(m.wait(lambda: m.got(0x13, enchanted)), "the sword was not enchanted")
        m.send(0x0F, bytes([table]))

        m.creative(37, ITEM_SWORD, 1)
        time.sleep(0.3)
        anvil = open_at(m, 8, Y, 10)
        click(m, anvil, 31, [(31, empty)], sword)
        click(m, anvil, 0, [(0, sword)], empty)
        m.send(0x2A, string("Excalibur"))
        check(m.wait(lambda: m.got(0x15, b"Excalibur") or m.got(0x13, b"Excalibur")), "the anvil did not rename")
        m.send(0x0F, bytes([anvil]))

        m.creative(38, ITEM_EMERALD, 4)
        time.sleep(0.3)
        beacon = open_at(m, 10, Y, 13)
        click(m, beacon, 30, [(30, empty)], stack(ITEM_EMERALD, 4))
        click(m, beacon, 0, [(0, stack(ITEM_EMERALD))], stack(ITEM_EMERALD, 3))
        m.send(0x2E, b"\x01\x00\x00")  # primary: speed
        speed = varint(m.eid) + varint(0)
        check(m.wait(lambda: any(b.startswith(speed) for b in m.got(0x76)), 12), "the beacon gives no speed")
        m.close()
        return "a sword is enchanted at the table and renamed on the anvil, and the beacon gives the speed chosen"


@proof("1.21.1 : échanges avec un villageois, livres, cartes et potions")
def goods():
    empty = varint(0)
    with Arena(size=16) as w:
        a = w.a
        m = join(w)
        show(m, a)
        a.tp(10.5, Y, 12.5)
        a.cmd("/summon Villager", 1.0)
        near = lambda: [eid for eid, (kind, at) in m.ents.items()
                        if kind == 113 and abs(at[0] - 10.5) < 3 and abs(at[2] - 12.5) < 3]
        check(m.wait(near), "the villager never appeared")
        a.tp(2.5, Y, 2.5)
        villager = near()[0]
        at = m.ents[villager][1]                      # it walks: stand next to it
        m.command(f"tp Bob {at[0] + 1.5:.2f} {Y} {at[2]:.2f}")
        time.sleep(0.5)
        m.send(0x16, varint(villager) + varint(0) + varint(0) + b"\0")
        check(m.wait(lambda: m.got(0x2D)), "no trade list")
        offer = m.got(0x2D)[-1]
        window, at = offer[0], 1
        count, at = read_varint(offer, at)
        check(count >= 1, "the villager offers nothing")
        wanted, at = read_varint(offer, at)
        number, at = read_varint(offer, at)
        _, at = read_varint(offer, at)
        sold_count, at = read_varint(offer, at)
        sold, at = read_varint(offer, at)
        m.creative(36, wanted, 64)
        time.sleep(0.3)
        m.send(0x2D, varint(0))
        paid = lambda: any(b[0] == window for b in m.got(0x13))
        check(m.wait(lambda: paid() and m.slots.get(0) is not None and m.slots[0][0] == wanted),
              f"choosing the offer did not lay down the payment: {m.slots.get(0)}")
        check(m.slots.get(2) == (sold, sold_count), f"result slot {m.slots.get(2)}, offered {(sold, sold_count)}")
        left = m.slots[0][1] - number
        click(m, window, 2, [(2, empty), (0, stack(wanted, left) if left else empty)], stack(sold, sold_count))
        check(m.wait(lambda: any(b.startswith(b"\xff") and varint(sold) in b for b in m.got(0x15))),
              "the trade gave nothing")
        m.send(0x0F, bytes([window]))
        m.command("gamemode 1")

        m.creative(36, ITEM_BOOK_AND_QUILL, 1)
        m.send(0x2F, struct.pack(">h", 0))
        time.sleep(0.3)
        m.send(0x14, varint(0) + varint(2) + string("Page une") + string("Page deux") + b"\x01" + string("Mon livre"))
        check(m.wait(lambda: m.got(0x15, b"Mon livre")), "the book was not signed")
        signed = m.got(0x15, b"Mon livre")[-1]
        check(b"Page deux" in signed and b"Bob" in signed, f"signed book: {signed!r}")
        m.send(0x39, varint(0) + varint(99) + struct.pack(">ff", 0, 0))
        check(m.wait(lambda: m.got(0x32)), "the signed book does not open")

        m.creative(37, ITEM_EMPTY_MAP, 1)
        m.send(0x2F, struct.pack(">h", 1))
        time.sleep(0.3)
        m.send(0x39, varint(0) + varint(100) + struct.pack(">ff", 0, 0))
        check(m.wait(lambda: m.got(0x2C)), "no map picture")
        check(len(m.got(0x2C)[-1]) > 16000, "the map picture is incomplete")
        filled = varint(ITEM_FILLED_MAP) + varint(1) + varint(0) + varint(26)
        check(m.wait(lambda: m.got(0x13, filled)), "the filled map has no number")

        m.command("give Bob 373 1 8194")  # potion of swiftness
        swiftness = varint(ITEM_POTION) + varint(1) + varint(0) + varint(31) + b"\x01" + varint(13)
        check(m.wait(lambda: m.got(0x15, swiftness) or m.got(0x13, swiftness)), "the potion is not swiftness")
        m.close()
        return "a villager trade, a signed book that opens, a drawn map and a potion of swiftness"


@proof("1.21.1 : liste des commandes et Tab")
def modern_commands():
    with Arena(size=4) as w:
        m = join(w)
        check(m.wait(lambda: m.got(0x11), 8), "no command list sent")
        tree = m.got(0x11)[0]
        count, at = read_varint(tree, 0)
        check(count == 211, f"{count} nodes")          # the root, then 105 commands with one argument each
        for alias in (b"inventaire", b"aide", b"donner"):
            check(alias not in tree, f"legacy alias advertised: {alias}")
        for word in (b"inventory", b"give", b"help", b"gamemode", b"summon", b"tp", b"minecraft:ask_server"):
            check(word in tree, f"{word} missing from the list")
        check(tree[-1] == 0, "the root is not node 0")
        for number, text, start, wanted in ((7, "/gamemode su", 10, "survival"), (8, "/time set ni", 10, "night")):
            m.send(0x0B, varint(number) + string(text))
            check(m.wait(lambda: any(read_varint(b, 0)[0] == number for b in m.got(0x10)), 8), f"no answer to {text!r}")
            body = next(b for b in m.got(0x10) if read_varint(b, 0)[0] == number)
            _, p = read_varint(body, 0)
            got_start, p = read_varint(body, p)
            length, p = read_varint(body, p)
            matches, p = read_varint(body, p)
            check((got_start, length) == (start, len(text) - start), f"{text!r}: replaces {got_start}+{length}")
            words = []
            for _ in range(matches):
                n, p = read_varint(body, p)
                words.append(body[p:p + n].decode())
                p += n
                check(body[p] == 0, "unexpected tooltip")
                p += 1
            check(wanted in words and p == len(body), f"{text!r} gave {words}")
    return "the client gets 105 commands and asks the server to complete their arguments"


if __name__ == "__main__":
    main()
