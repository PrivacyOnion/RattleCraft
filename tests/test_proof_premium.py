#!/usr/bin/env python3
"""premium=true: encrypted login, session check against Mojang, skins.

Mojang is played by a local server (the session-server key). The client's RSA and
AES-CFB8 are written here in Python, independent of the server's."""
import hashlib
import http.server
import json
import os
import socket
import struct
import threading
import time
import urllib.parse
import zlib

from prooflib import *
from test_proof_modern import Modern, read_varint, string, varint

PROOFS.clear()                      # only the premium ones below

ALICE = "069a79f444e94726a5befca90e38aaf5"
SKIN, SIGNATURE = "eyJ0ZXh0dXJlcyI6IHt9fQ==", "c2lnbmF0dXJl"


# ------------------------------------------------------------------ AES-CFB8
def _tables():
    def double(a): return ((a << 1) ^ (0x1B if a & 0x80 else 0)) & 0xFF
    exp, log, x = [0] * 256, [0] * 256, 1
    for i in range(255):
        exp[i], log[x] = x, i
        x ^= double(x)
    sbox = []
    for i in range(256):
        inv = exp[(255 - log[i]) % 255] if i else 0
        s = inv
        for turn in range(1, 5):
            s ^= ((inv << turn) | (inv >> (8 - turn))) & 0xFF
        sbox.append(s ^ 0x63)
    te = [(double(s) << 24) | (s << 16) | (s << 8) | (double(s) ^ s) for s in sbox]
    rot = lambda w, n: ((w >> n) | (w << (32 - n))) & 0xFFFFFFFF
    return sbox, te, [rot(w, 8) for w in te], [rot(w, 16) for w in te], [rot(w, 24) for w in te]


SBOX, T0, T1, T2, T3 = _tables()


class CFB8:
    def __init__(self, key):
        words = list(struct.unpack(">4I", key))
        rcon = 1
        for i in range(4, 44):
            t = words[i - 1]
            if i % 4 == 0:
                t = ((t << 8) | (t >> 24)) & 0xFFFFFFFF
                t = sum(SBOX[(t >> n) & 255] << n for n in (0, 8, 16, 24)) ^ (rcon << 24)
                rcon = ((rcon << 1) ^ (0x1B if rcon & 0x80 else 0)) & 0xFF
            words.append(words[i - 4] ^ t)
        self.rk, self.reg = words, int.from_bytes(key, "big")

    def keystream(self):
        rk, r = self.rk, self.reg
        a, b, c, d = ((r >> 96) ^ rk[0]), ((r >> 64) & 0xFFFFFFFF) ^ rk[1], ((r >> 32) & 0xFFFFFFFF) ^ rk[2], (r & 0xFFFFFFFF) ^ rk[3]
        for k in range(4, 36, 4):
            a, b, c, d = (T0[a >> 24] ^ T1[(b >> 16) & 255] ^ T2[(c >> 8) & 255] ^ T3[d & 255] ^ rk[k],
                          T0[b >> 24] ^ T1[(c >> 16) & 255] ^ T2[(d >> 8) & 255] ^ T3[a & 255] ^ rk[k + 1],
                          T0[c >> 24] ^ T1[(d >> 16) & 255] ^ T2[(a >> 8) & 255] ^ T3[b & 255] ^ rk[k + 2],
                          T0[d >> 24] ^ T1[(a >> 16) & 255] ^ T2[(b >> 8) & 255] ^ T3[c & 255] ^ rk[k + 3])
        t = T0[a >> 24] ^ T1[(b >> 16) & 255] ^ T2[(c >> 8) & 255] ^ T3[d & 255] ^ rk[36]
        return SBOX[t >> 24] ^ (rk[40] >> 24)

    def run(self, data, decrypting):
        out = bytearray(len(data))
        for i, byte in enumerate(data):
            out[i] = byte ^ self.keystream()
            self.reg = ((self.reg << 8) | (byte if decrypting else out[i])) & ((1 << 128) - 1)
        return bytes(out)


class Crypted:
    """A socket whose bytes are all encrypted, for the existing clients."""

    def __init__(self, sock, secret):
        self.sock, self.out, self.into = sock, CFB8(secret), CFB8(secret)

    def sendall(self, data):
        self.sock.sendall(self.out.run(data, False))

    def recv(self, n):
        return self.into.run(self.sock.recv(min(n, 4096)), True)

    def __getattr__(self, name):
        return getattr(self.sock, name)


# ---------------------------------------------------------------- the login
def der_integers(der):
    """The modulus and exponent of a SubjectPublicKeyInfo."""
    found, at = [], 0
    while at < len(der):
        tag, size, at = der[at], der[at + 1], at + 2
        if size & 0x80:
            width = size & 0x7F
            size, at = int.from_bytes(der[at:at + width], "big"), at + width
        if tag == 0x30: continue                       # a sequence: go in
        if tag == 0x03: at += 1; continue              # the key bit string: go in
        if tag == 0x02: found.append(int.from_bytes(der[at:at + size], "big"))
        at += size
    return found


def rsa(n, e, message):
    k = (n.bit_length() + 7) // 8
    pad = bytes(b % 255 + 1 for b in os.urandom(k - len(message) - 3))
    return pow(int.from_bytes(b"\0\2" + pad + b"\0" + message, "big"), e, n).to_bytes(k, "big")


def answer(body, modern, spoil=False):
    """Read an Encryption Request: the response's body, the secret, the server's hash."""
    size, at = read_varint(body, 0); server_id = body[at:at + size]; at += size
    size, at = read_varint(body, at); public = body[at:at + size]; at += size
    size, at = read_varint(body, at); token = body[at:at + size]; at += size
    check(server_id == b"" and len(token) == 4, f"server id {server_id}, token of {len(token)}")
    check(body[at:] == (b"\x01" if modern else b""), f"trailing bytes {body[at:]}")
    n, e = der_integers(public)
    check(n.bit_length() == 1024 and e == 65537, f"a {n.bit_length()} bit key, exponent {e}")
    secret = os.urandom(16)
    if spoil: token = bytes(4)
    first, second = rsa(n, e, secret), rsa(n, e, token)
    number = int.from_bytes(hashlib.sha1(server_id + secret + public).digest(), "big", signed=True)
    return varint(len(first)) + first + varint(len(second)) + second, secret, format(number, "x")


class Premium(Player):
    spoil = False

    def login(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=10.0)
        self.sock.settimeout(0.5)
        self.send(0x00, enc_varint(47) + enc_str(self.host) + struct.pack(">H", self.port) + enc_varint(2))
        self.send(0x00, enc_str(self.name))
        pid, body = self._read_packet()
        check(pid == 0x01, f"no Encryption Request but packet {pid}: {body[:80]}")
        reply, secret, self.server_hash = answer(body, False, self.spoil)
        self.send(0x01, reply)
        self.sock = Crypted(self.sock, secret)
        self.properties = {}
        while True:
            pid, data = self._read_packet()
            if pid == 0x03:
                self.threshold, _ = dec_varint(data, 0)
            elif pid == 0x02:
                self.uuid, p = dec_str(data, 0)
                self.official, _ = dec_str(data, p)
                break
            elif pid == 0x00:
                raise RuntimeError(dec_str(data, 0)[0])
        self.reader = threading.Thread(target=self._loop, daemon=True)
        self.reader.start()
        return self

    def _dispatch(self, pid, data):
        if pid == 0x38 and data[0] == 0:               # player list: add
            at = 2 + 16
            name, at = dec_str(data, at)
            count, at = dec_varint(data, at)
            found = []
            for _ in range(count):
                key, at = dec_str(data, at)
                value, at = dec_str(data, at)
                signed, at = data[at], at + 1
                signature = ""
                if signed: signature, at = dec_str(data, at)
                found.append((key, value, signature))
            self.properties[name] = (data[2:18].hex(), found)
        super()._dispatch(pid, data)


class PremiumModern(Modern):
    def login(self, port):
        self.send(0, varint(767) + string("127.0.0.1") + struct.pack(">H", port) + varint(2))
        self.send(0, string(self.name) + bytes(16))
        pid, body = self.receive()
        check(pid == 1, f"no Encryption Request but packet {pid}: {body[:80]}")
        reply, secret, self.server_hash = answer(body, True)
        self.send(1, reply)
        self.sock = Crypted(self.sock, secret)
        pid, body = self.receive()
        check(pid == 3, f"expected Set Compression, got {pid} {body[:80]}")
        self.threshold = read_varint(body, 0)[0]
        pid, self.success = self.receive()
        check(pid == 2, f"expected Login Success, got {pid}")
        self.send(3)
        while True:
            pid, body = self.receive()
            if pid == 3: break
        self.send(3)


# ---------------------------------------------------------------- Mojang
class Mojang(http.server.ThreadingHTTPServer):
    def __init__(self):
        self.asked = []
        self.profiles = {"Alice": (ALICE, "Alice"), "carol": ("853c80ef3c3749fdaa49938b674adae6", "Carol"),
                         "Mallory": ("61699b2ed3274a019f1e0ea8c3f06bc6", "Dinnerbone")}
        self.broken = False
        self.truncate = False
        super().__init__(("127.0.0.1", 0), Session)
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Session(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        self.server.asked.append((url.path, query))
        profile = self.server.profiles.get(query.get("username"))
        if self.server.broken:
            self.send_response(503); self.end_headers(); return
        if not profile:
            self.send_response(204); self.end_headers(); return
        body = json.dumps({"id": profile[0], "name": profile[1], "properties": [
            {"name": "textures", "value": SKIN, "signature": SIGNATURE}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body) + int(self.server.truncate)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class World:
    def __init__(self):
        self.mojang = Mojang()
        self.srv = IsolatedServer({"premium": "true",
                                   "session-server": f"http://127.0.0.1:{self.mojang.server_address[1]}"})
        self.players = []

    def __enter__(self):
        self.srv.start()
        return self

    def __exit__(self, *a):
        for p in self.players: p.close()
        self.srv.stop()
        self.mojang.shutdown()
        self.mojang.server_close()

    def join(self, name, spoil=False):
        p = Premium(self.srv.port, name)
        p.spoil = spoil
        self.players.append(p)
        p.login()
        check(p.wait_until(lambda c: len(c.chunks) >= 9 and c.eid is not None, 90.0), "no world after login")
        return p

    def refused(self, name, why, spoil=False):
        try:
            self.join(name, spoil)
        except RuntimeError as e:
            check(why in str(e), f"{name} refused for the wrong reason: {e}")
            return
        except (OSError, EOFError):
            check(False, f"{name} was cut off without a reason")
        check(False, f"{name} got in")


@proof("Encrypted login, session verification and skin (1.8.9)")
def premium_login():
    with World() as w:
        a = w.join("Alice")
        path, query = w.mojang.asked[-1]
        check(path == "/session/minecraft/hasJoined", f"asked {path}")
        check(query == {"username": "Alice", "serverId": a.server_hash}, f"asked with {query}, hash {a.server_hash}")
        check(a.uuid == "069a79f4-44e9-4726-a5be-fca90e38aaf5" and a.official == "Alice", f"logged in as {a.official} {a.uuid}")
        c = w.join("carol")
        check(c.official == "Carol", f"Mojang's spelling is not used: {c.official}")
        for viewer in (a, c):
            check(viewer.wait_until(lambda x: {"Alice", "Carol"} <= set(x.properties), 60), f"tab list of {viewer.name}: {list(viewer.properties)}")
            uuid, props = viewer.properties["Alice"]
            check(uuid == ALICE and props == [("textures", SKIN, SIGNATURE)], f"Alice listed as {uuid} {props}")
        a.send(0x01, enc_str("bonjour chiffre"))
        check(c.wait_until(lambda x: any("bonjour chiffre" in str(t) for t in x.chats), 60), "chat does not pass")
    return "the client's secret, the server's hash and Mojang's profile agree; uuid, name and skin are Mojang's"


@proof("Reject invalid and incomplete sessions without ejecting the active player")
def premium_refusals():
    with World() as w:
        alice = w.join("Alice")
        w.refused("Bob", "Invalid session")                     # no session
        w.refused("Mallory", "Invalid session")                 # another account's profile
        try:                                                     # a wrong verify token: cut
            w.join("Alice", spoil=True)                          # before anything is encrypted
            check(False, "a wrong verify token got in")
        except (OSError, EOFError, RuntimeError, ValueError, IndexError, zlib.error):
            pass
        check(len(w.mojang.asked) == 3, "Mojang was asked about a wrong token")
        w.mojang.profiles.pop("Alice")
        w.refused("Alice", "Invalid session")                   # someone taking her name
        alice.send(0x01, enc_str("toujours la"))
        check(alice.wait_until(lambda x: any("toujours la" in str(t) for t in x.chats), 60), "the real Alice was thrown out")
        w.mojang.truncate = True
        w.refused("carol", "unreachable")  # HTTP 200 with a valid profile but incomplete transfer
        w.mojang.truncate = False
        w.mojang.broken = True
        w.refused("carol", "unreachable")
        # an offline client never gets past the encryption request
        s = socket.create_connection(("127.0.0.1", w.srv.port), timeout=5)
        raw = base.MCClient(HOST, w.srv.port, "Eve")
        raw.sock = s
        raw.send(0x00, enc_varint(47) + enc_str(HOST) + struct.pack(">H", w.srv.port) + enc_varint(2))
        raw.send(0x00, enc_str("Eve"))
        pid, _ = raw._read_packet()
        check(pid == 1, f"an offline client was given packet {pid}")
        raw.send(0x00, b"")
        pid, body = raw._read_packet()
        check(pid == 0 and b"Invalid encryption response" in body, f"an answer in clear was given packet {pid}: {body[:80]}")
        check(s.recv(100) == b"", "the connection stayed open")
        s.close()
    return "no session, another profile, a wrong token and Mojang down are all refused; the player in game stays"


@proof("Encrypted login and skin (1.21.1)")
def premium_modern():
    with World() as w:
        m = PremiumModern(w.srv.port, "Alice")
        w.players.append(m)
        check(m.success[:16].hex() == ALICE, f"login success for {m.success[:16].hex()}")
        check(SKIN.encode() in m.success and SIGNATURE.encode() in m.success, "no skin in Login Success")
        check(m.wait(lambda: m.pos and m.blocks, 90), f"never spawned: {m.pos}, {len(m.blocks)} blocks")
        check(m.wait(lambda: any(SKIN.encode() in b for b in m.got(0x3E)), 60), "no skin in the player list")
        check(w.mojang.asked[-1][1]["serverId"] == m.server_hash, "another hash was sent to Mojang")
        a = w.join("carol")
        m.chat("salut")
        check(a.wait_until(lambda x: any("salut" in str(t) for t in x.chats), 60), "chat does not pass")
        check(not m.closed, "disconnected")
    return "encryption, the profile and the textures work for protocol 767"


if __name__ == "__main__":
    main()
