#!/usr/bin/env python3
"""A 1.12.2 client (protocol 340) plays next to a 1.8.9 one.

It must see the same blocks: the states are written here as id * 16 + meta,
which both versions share, and are read back from the 1.12 chunk format."""
import json
import socket
import struct
import time

from prooflib import *
import test_proof_modern as modern
PROOFS.clear()  # the 1.21 proofs run from their own file

from test_proof_modern import Modern, position, read_varint, string, unposition, varint

Y = 101
STONE, COBBLESTONE, CHEST = 1 << 4, 4 << 4, 54 << 4


class Middle(Modern):
    def __init__(self, port, name):
        self.unloaded, self.leftover, self.kinds = 0, 0, set()
        super().__init__(port, name, 340)

    def login(self, port):
        self.send(0, varint(340) + string("127.0.0.1") + struct.pack(">H", port) + varint(2))
        self.send(0, string(self.name))
        pid, body = self.receive()
        check(pid == 3, f"expected Set Compression, got {pid} {body[:80]}")
        self.threshold = read_varint(body, 0)[0]
        pid, body = self.receive()
        check(pid == 2, f"expected Login Success, got {pid}")

    def _tick(self):
        while not self.closed:
            if self.pos:
                try:
                    self.send(0x0D, struct.pack(">ddd?", *self.pos, True))
                except OSError:
                    return
            time.sleep(0.05)

    def _play(self, pid, body):
        if pid == 0x1F:
            self.send(0x0B, body)
        elif pid == 0x2F:
            x, y, z = struct.unpack_from(">ddd", body, 0)
            teleport, _ = read_varint(body, 33)
            self.send(0x00, varint(teleport))
            self.pos = (x, y, z)
        elif pid == 0x20:
            self._chunk(body)
        elif pid == 0x0B:
            x, y, z = unposition_old(struct.unpack_from(">Q", body, 0)[0])
            self.changes[x, y, z] = read_varint(body, 8)[0]
        elif pid == 0x0F:
            size, at = read_varint(body, 0)
            self.chats.append(body[at:at + size])
        elif pid == 0x05:
            eid, at = read_varint(body, 0)
            self.ents[eid] = ("player", struct.unpack_from(">ddd", body, at + 16))
        elif pid == 0x03:
            eid, at = read_varint(body, 0)
            kind, at = read_varint(body, at + 16)
            self.ents[eid] = (kind, struct.unpack_from(">ddd", body, at))
        elif pid == 0x1A:
            self.kicked = body

    def _chunk(self, body):
        cx, cz, full = struct.unpack_from(">ii?", body, 0)
        mask, at = read_varint(body, 9)
        size, at = read_varint(body, at)
        end = at + size
        for section in range(16):
            if not mask >> section & 1:
                continue
            bits, at = body[at], at + 1
            check(bits == 13, f"{bits} bits per block")
            palette, at = read_varint(body, at)
            check(palette == 0, "a palette with 13 bits")
            n, at = read_varint(body, at)
            packed = int.from_bytes(b"".join(body[at + i * 8:at + i * 8 + 8][::-1] for i in range(n)), "little")
            at += 8 * n + 4096  # block light and sky light
            for i in range(4096):
                state = packed >> (i * bits) & 0x1FFF
                if state:
                    self.blocks[cx * 16 + (i & 15), section * 16 + (i >> 8), cz * 16 + (i >> 4 & 15)] = state
        at += 256 if full else 0
        self.leftover += abs(end - at)
        count, after = read_varint(body, end)
        check(count == 0 and after == len(body), "bytes after the chunk")

    def say(self, text):
        self.send(0x02, string(text))

    def place(self, x, y, z, face=1):
        self.send(0x1F, position_old(x, y, z) + varint(face) + varint(0) + struct.pack(">fff", .5, 1, .5))

    def dig(self, x, y, z):
        self.send(0x14, varint(0) + position_old(x, y, z) + b"\x01")


def position_old(x, y, z):
    return struct.pack(">Q", (x & 0x3FFFFFF) << 38 | (y & 0xFFF) << 26 | (z & 0x3FFFFFF))


def unposition_old(v):
    signed = lambda n, bits: n - (1 << bits) if n >> (bits - 1) else n
    return signed(v >> 38, 26), v >> 26 & 0xFFF, signed(v & 0x3FFFFFF, 26)


@proof("1.12.2 : statut du serveur")
def middle_status():
    with Arena(size=4) as w:
        s = socket.create_connection(("127.0.0.1", w.srv.port), timeout=5)
        hello = varint(0) + varint(340) + string("127.0.0.1") + struct.pack(">H", w.srv.port) + varint(1)
        s.sendall(varint(len(hello)) + hello + b"\x01\x00")
        data = b""
        while b'"players"' not in data:
            got = s.recv(4096)
            check(got, "no status")
            data += got
        s.close()
        version = json.loads(data[data.index(b"{"):data.rindex(b"}") + 1])["version"]
        check(version == {"name": "1.12.2", "protocol": 340}, f"status says {version}")
    return "the server list shows 1.12.2 to a 1.12.2 client"


@proof("1.12.2 : mêmes blocs qu'en 1.8.9, poser, casser, parler, voir les mobs")
def middle_world():
    with Arena(size=24) as w:
        a = w.a
        a.setblock(6, Y, 6, 4)
        a.setblock(9, Y, 6, 54, 2)
        a.cmd(f"/summon Zombie 6 {Y} 14", 0.5)
        m = Middle(w.srv.port, "Bob")
        check(m.wait(lambda: m.pos and m.blocks, 10), f"never spawned: {m.pos}, {len(m.blocks)} blocks")
        check(m.wait(lambda: m.block(8, 100, 8) == STONE, 10), f"platform is {m.block(8, 100, 8)}")
        check(m.block(6, Y, 6) == COBBLESTONE and m.block(9, Y, 6) == CHEST | 2,
              f"blocks seen as {m.block(6, Y, 6)} and {m.block(9, Y, 6)}")
        check(m.leftover == 0, f"{m.leftover} bytes of chunk data unaccounted for")
        a.setblock(7, Y, 6, 5, 2)
        check(m.wait(lambda: m.block(7, Y, 6) == 5 << 4 | 2), f"block change seen as {m.block(7, Y, 6)}")
        a.tp(10.5, Y, 10.5)
        m.say("/tp Bob 10.5 101 7.5")
        check(m.wait(lambda: abs(m.pos[0] - 10.5) < 1 and abs(m.pos[2] - 7.5) < 1), f"tp ignored: {m.pos}")
        check(m.wait(lambda: {54, "player"} <= {k for k, _ in m.ents.values()}, 10),
              f"entities {set(k for k, _ in m.ents.values())}")
        m.say("/gamemode 1")
        m.send(0x1B, struct.pack(">h", 36) + struct.pack(">hbhb", 1, 5, 0, 0))
        m.send(0x1A, struct.pack(">h", 0))
        time.sleep(0.4)
        m.place(12, Y - 1, 8)
        check(a.wait_until(lambda c: c.block(12, Y, 8) == (1, 0), 5), f"1.8 does not see the stone: {a.block(12, Y, 8)}")
        check(m.wait(lambda: m.block(12, Y, 8) == STONE), "no block change sent back")
        m.dig(12, Y, 8)
        check(a.wait_until(lambda c: c.block(12, Y, 8) == (0, 0), 5), "1.8 still sees the dug block")
        m.say("salut de la 1.12")
        check(a.wait_until(lambda c: any("salut de la 1.12" in line for line in c.chats), 5), f"chat lost: {a.chats[-3:]}")
        a.chat("salut de la 1.8")
        check(m.wait(lambda: any(b"salut de la 1.8" in c for c in m.chats)), "1.8 chat not received")
        time.sleep(12)
        check(m.seen.get(0x1F, 0) >= 1 and not m.closed and not m.kicked, f"keep alive {m.seen.get(0x1F)}")
        m.close()
    return "same blocks as 1.8.9 in the 1.12 chunk format; placing, digging, chat both ways, mobs, keep alive"


if __name__ == "__main__":
    main()
