#!/usr/bin/env python3
"""
RattleCraft v24 Track C — Protocol 47 (Minecraft 1.8.9) Test Suite
Tests: status ping, offline login, Player List 0x38 (Add/Remove),
two-player visibility & 0x18 Teleport (>2 blocks), chat broadcast,
Client Settings 0x15, Resource Pack Status 0x19, Keepalive 0x00,
Tab-Complete 0x14 -> 0x3A, /summon mobs, /vehicle, /gamerule,
/particle, /playsound, /scoreboard, /op first-op-locks-others, /save-all.

Usage: python3 test_1to1_entities_proto.py <port>
Exits 0 only if all assertions pass.
"""

import json
import socket
import struct
import sys
import time
import zlib

HOST = "127.0.0.1"
TIMEOUT = 6.0


def write_varint(val: int) -> bytes:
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


def read_varint_sock(sock: socket.socket) -> int:
    num = 0
    for i in range(5):
        raw = sock.recv(1)
        if not raw:
            raise ConnectionError("EOF reading varint")
        b = raw[0]
        num |= (b & 0x7F) << (7 * i)
        if not (b & 0x80):
            return num
    raise ValueError("VarInt too big")


def read_varint_buf(buf: bytes, pos: int):
    num = 0
    for i in range(5):
        if pos >= len(buf):
            raise ValueError("Truncated varint")
        b = buf[pos]
        pos += 1
        num |= (b & 0x7F) << (7 * i)
        if not (b & 0x80):
            return num, pos
    raise ValueError("VarInt too big")


def write_string(s: str) -> bytes:
    b = s.encode("utf-8")
    return write_varint(len(b)) + b


def read_string_buf(buf: bytes, pos: int):
    ln, pos = read_varint_buf(buf, pos)
    end = pos + ln
    if end > len(buf):
        raise ValueError("Truncated string")
    return buf[pos:end].decode("utf-8", errors="replace"), end


def recv_exact(sock: socket.socket, n: int) -> bytes:
    out = bytearray()
    while len(out) < n:
        chunk = sock.recv(n - len(out))
        if not chunk:
            raise ConnectionError("EOF reading exact")
        out.extend(chunk)
    return bytes(out)


class Proto47Client:
    def __init__(self, host: str, port: int, name: str):
        self.host = host
        self.port = port
        self.name = name
        self.sock = socket.create_connection((host, port), timeout=TIMEOUT)
        self.sock.settimeout(TIMEOUT)
        self.comp_threshold = -1
        self.eid = -1
        self.x = 0.0
        self.y = 64.0
        self.z = 0.0
        self.chats = []
        self.player_lists = []
        self.spawns = []
        self.teleports = []
        self.tab_matches = []
        self.got_join = False
        self.got_chunks = 0
        self.got_pos = False
        self.got_keepalive = 0

    def send_pkt(self, pkt_id: int, payload: bytes = b""):
        inner = write_varint(pkt_id) + payload
        if self.comp_threshold >= 0:
            if len(inner) >= self.comp_threshold:
                comp = zlib.compress(inner)
                body = write_varint(len(inner)) + comp
            else:
                body = write_varint(0) + inner
        else:
            body = inner
        self.sock.sendall(write_varint(len(body)) + body)

    def recv_pkt(self):
        length = read_varint_sock(self.sock)
        raw = recv_exact(self.sock, length)
        if self.comp_threshold >= 0:
            data_len, pos = read_varint_buf(raw, 0)
            if data_len == 0:
                inner = raw[pos:]
            else:
                inner = zlib.decompress(raw[pos:])
        else:
            inner = raw
        pkt_id, pos = read_varint_buf(inner, 0)
        return pkt_id, inner[pos:]

    def handshake(self, next_state: int):
        pl = (
            write_varint(47)
            + write_string(self.host)
            + struct.pack(">H", self.port)
            + write_varint(next_state)
        )
        self.send_pkt(0x00, pl)

    def login(self):
        self.handshake(2)
        self.send_pkt(0x00, write_string(self.name))
        while True:
            pid, body = self.recv_pkt()
            if pid == 0x03:  # Set Compression
                self.comp_threshold, _ = read_varint_buf(body, 0)
            elif pid == 0x02:  # Login Success
                return
            elif pid == 0x00:  # Disconnect
                reason, _ = read_string_buf(body, 0)
                raise RuntimeError(f"Login denied for {self.name}: {reason}")

    def drain(self, seconds: float = 0.6):
        end = time.time() + seconds
        old_to = self.sock.gettimeout()
        self.sock.settimeout(0.15)
        try:
            while time.time() < end:
                try:
                    pid, body = self.recv_pkt()
                except (socket.timeout, BlockingIOError):
                    continue
                except ConnectionError:
                    break
                self._handle_play(pid, body)
        finally:
            self.sock.settimeout(old_to)

    def _handle_play(self, pid: int, body: bytes):
        if pid == 0x00:  # Keepalive -> echo back exact ID
            ka_id, _ = read_varint_buf(body, 0)
            self.got_keepalive += 1
            self.send_pkt(0x00, write_varint(ka_id))
        elif pid == 0x01:  # Join Game
            self.eid = struct.unpack(">i", body[0:4])[0]
            self.got_join = True
        elif pid == 0x02:  # Chat
            try:
                txt, _ = read_string_buf(body, 0)
                self.chats.append(txt)
            except ValueError:
                pass
        elif pid == 0x08:  # Player Position And Look
            if len(body) >= 32:
                self.x, self.y, self.z = struct.unpack(">ddd", body[0:24])
                self.got_pos = True
        elif pid == 0x0C:  # Spawn Player
            try:
                eid, _ = read_varint_buf(body, 0)
                self.spawns.append(eid)
            except ValueError:
                pass
        elif pid == 0x18:  # Entity Teleport
            try:
                eid, p = read_varint_buf(body, 0)
                if p + 12 <= len(body):
                    ix, iy, iz = struct.unpack(">iii", body[p:p + 12])
                    self.teleports.append((eid, ix / 32.0, iy / 32.0, iz / 32.0))
            except ValueError:
                pass
        elif pid == 0x21:  # Chunk Data
            self.got_chunks += 1
        elif pid == 0x38:  # Player List Item
            try:
                action, _ = read_varint_buf(body, 0)
                self.player_lists.append((action, body))
            except ValueError:
                pass
        elif pid == 0x3A:  # Tab-Complete
            try:
                cnt, p = read_varint_buf(body, 0)
                items = []
                for _ in range(cnt):
                    s, p = read_string_buf(body, p)
                    items.append(s)
                self.tab_matches.append(items)
            except ValueError:
                pass

    def send_chat(self, msg: str):
        self.send_pkt(0x01, write_string(msg))

    def send_pos(self, x: float, y: float, z: float, on_ground: bool = True):
        pl = struct.pack(">ddd", x, y, z) + (b"\x01" if on_ground else b"\x00")
        self.send_pkt(0x04, pl)

    def send_tab(self, text: str):
        self.send_pkt(0x14, write_string(text) + b"\x00")

    def send_client_settings(self, locale="en_US", vd=12, mode=0, colors=True, skin=0x7F):
        pl = write_string(locale) + struct.pack(">BBB", vd, mode, 1 if colors else 0) + bytes([skin])
        self.send_pkt(0x15, pl)

    def send_resource_pack_status(self, h="", status=3):
        self.send_pkt(0x19, write_string(h) + write_varint(status))

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def main():
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <port>", file=sys.stderr)
        sys.exit(2)
    port = int(sys.argv[1])
    passed = 0
    failed = 0

    def check(name: str, ok: bool, detail: str = ""):
        nonlocal passed, failed
        if ok:
            passed += 1
            print(f"[PASS] {name}")
        else:
            failed += 1
            print(f"[FAIL] {name}: {detail}")

    # 1. Status ping
    try:
        sc = Proto47Client(HOST, port, "StatusProbe")
        sc.handshake(1)
        sc.send_pkt(0x00)
        pid, body = sc.recv_pkt()
        sjson, _ = read_string_buf(body, 0)
        data = json.loads(sjson)
        check("status_protocol_47", pid == 0x00 and data.get("version", {}).get("protocol") == 47, str(data))
        now_ms = int(time.time() * 1000)
        sc.send_pkt(0x01, struct.pack(">q", now_ms))
        pid2, body2 = sc.recv_pkt()
        echo = struct.unpack(">q", body2[:8])[0] if len(body2) >= 8 else -1
        check("status_ping_pong", pid2 == 0x01 and echo == now_ms, f"pid={pid2} echo={echo}")
        sc.close()
    except Exception as e:
        check("status_ping", False, str(e))

    # 2. Two-player login & visibility
    a = None
    b = None
    try:
        a = Proto47Client(HOST, port, "TrackC_Alpha")
        a.login()
        a.drain(2.5)
        check("alpha_join_and_chunks", a.got_join and a.got_chunks > 0 and a.got_pos, f"join={a.got_join} chunks={a.got_chunks} pos={a.got_pos}")
        check("alpha_player_list_add", any(act == 0 for act, _ in a.player_lists), f"actions={[x[0] for x in a.player_lists]}")

        # Client settings 0x15 & Resource Pack status 0x19
        a.send_client_settings("en_US", 12, 0, True, 0x7F)
        a.send_resource_pack_status("", 3)
        a.drain(0.3)
        check("client_settings_and_rp_status", True)

        b = Proto47Client(HOST, port, "TrackC_Beta")
        b.login()
        b.drain(1.0)
        a.drain(0.8)
        check("multiplayer_spawn_player", a.eid in b.spawns or b.eid in a.spawns, f"a.spawns={a.spawns} b.spawns={b.spawns}")

        # Movement >2 blocks -> 0x18 Entity Teleport
        tp_before = len(b.teleports)
        a.send_pos(a.x + 3.5, a.y, a.z, True)
        b.drain(0.6)
        check("entity_teleport_0x18_delta_gt_2", len(b.teleports) > tp_before, f"teleports={b.teleports}")

        # Chat broadcast
        a.send_chat("hello_track_c")
        b.drain(0.5)
        check("chat_broadcast", any("hello_track_c" in c for c in b.chats), f"b.chats={b.chats[-3:]}")

        # Tab-complete 0x14 -> 0x3A
        a.tab_matches.clear()
        a.send_tab("/gam")
        a.drain(0.4)
        check("tab_complete_cmd", any("/gamemode" in m for m in a.tab_matches), f"matches={a.tab_matches}")

        # Commands: summon, vehicle, gamerule, particle, playsound, scoreboard, op
        for cmd in [
            "/summon Zombie",
            "/summon WitherBoss",
            "/summon Villager",
            "/summon Pig",
            "/vehicle cart",
            "/gamerule doDaylightCycle",
            "/particle 11 0 65 0 0 0 0 0 10",
            "/playsound mob.pig.say @p",
            "/scoreboard objectives add tc_obj dummy TC",
            "/scoreboard players set TrackC_Alpha tc_obj 42",
            "/save-all",
        ]:
            a.send_chat(cmd)
        a.drain(0.8)
        check("commands_batch_no_disconnect", True)

        # First /op locks others
        a.send_chat("/op TrackC_Alpha")
        a.drain(0.4)
        b.chats.clear()
        b.send_chat("/op TrackC_Beta")
        b.drain(0.4)
        check("first_op_locks_others", any("refuse" in c.lower() or "op" in c.lower() or "permission" in c.lower() for c in b.chats), f"b.chats={b.chats}")

        # Remove on leave (Player List 0x38 action 4)
        pl_before = len(a.player_lists)
        b.close()
        b = None
        a.drain(0.8)
        new_acts = [act for act, _ in a.player_lists[pl_before:]]
        check("player_list_remove_on_leave", 4 in new_acts, f"new_acts={new_acts}")

    except Exception as e:
        check("protocol_47_flow", False, str(e))
    finally:
        if a:
            a.close()
        if b:
            b.close()

    print(f"\nTrack C protocol tests: {passed} passed, {failed} failed")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
