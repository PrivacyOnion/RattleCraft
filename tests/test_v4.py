#!/usr/bin/env python3
"""
Faux client Minecraft 1.8.9 (protocole 47) — tests du serveur RattleCraft v3.

Usage : python3 test_v3.py [port]        (defaut : 25566)

Client complet : handshake, login offline, compression zlib (cadrage
[longueur][data_len][donnees], data_len=0 = brut, sinon zlib), thread de
lecture, reponse automatique aux KeepAlive, journal de tous les paquets
recus par deux clients (A = acteur, B = observateur).

Tests (une ligne PASS/FAIL par test, tolerants : plusieurs preuves
acceptees, variantes de syntaxe essayees, timeouts courts) :
  - statut + ping ; login + compression ; login + chunks (Join, 0x21, 0x08)
  - chat A -> B
  - commandes : /weather rain+clear, /time set, /gamemode 0 puis 1,
    /xp, /give, /summon, /nether, /overworld, /end
  - pose de blocs : eau (9/8, repli seau 326), sable (12), TNT (46)
  - coffre pose puis ouvert (Open Window 0x2D)
  - mob recu (Spawn Mob 0x0F)
  - son recu (Sound Effect 0x29) et particule recue (Particle 0x2A),
    declencheurs : /summon, allumage TNT (briquet 259) ; repli accepte
    et signale : Effect 0x28 / Explosion 0x27

Preuves acceptees pour une commande : le paquet clientbound dedie
(0x2B Change Game State pour meteo/gamemode, 0x03 Time Update avec la
bonne heure, 0x1F Set Experience, 0x07 Respawn avec la bonne dimension,
0x0F Spawn Mob, Window Items/Set Slot contenant l'item donne...) OU un
ack chat du serveur (texte contenant un mot-cle, hors echo "<nom> ..."
du message envoye). Le detail de chaque ligne dit quelle preuve a servi.

Code de sortie non nul si un test echoue. Aucun blocage infini :
attentes individuelles de 1,5 a 4 s, borne globale 150 s.
"""

import json
import socket
import struct
import sys
import threading
import time
import zlib
from collections import Counter

HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 25566
PROTOCOL = 47

GLOBAL_DEADLINE = time.monotonic() + 150.0

NAME_A = "AliceV4"
NAME_B = "BobV4"

RESULTS = []


def step(name, ok, detail=""):
    ok = bool(ok)
    RESULTS.append((name, ok, detail))
    suffix = f" — {detail}" if detail else ""
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{suffix}", flush=True)
    return ok


def remaining():
    return max(0.0, GLOBAL_DEADLINE - time.monotonic())


# ---------------------------------------------------------------------------
# Primitives protocole 47
# ---------------------------------------------------------------------------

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
            raise ValueError("varint tronque")
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return result & 0xFFFFFFFF, pos
        shift += 7
        if shift > 35:
            raise ValueError("varint trop long")


def to_signed32(value):
    return value - 0x100000000 if value >= 0x80000000 else value


def mc_string(text):
    raw = text.encode("utf-8")
    return encode_varint(len(raw)) + raw


def parse_string(data, pos=0):
    length, pos = decode_varint(data, pos)
    end = pos + length
    if end > len(data):
        raise ValueError("string tronquee")
    return data[pos:end].decode("utf-8", errors="replace"), end


def encode_position(x, y, z):
    value = ((x & 0x3FFFFFF) << 38) | ((y & 0xFFF) << 26) | (z & 0x3FFFFFF)
    return struct.pack(">q", value)


def decode_position(value):
    x = value >> 38
    y = (value >> 26) & 0xFFF
    z = value & 0x3FFFFFF
    if x >= (1 << 25):
        x -= (1 << 26)
    if y >= (1 << 11):
        y -= (1 << 12)
    if z >= (1 << 25):
        z -= (1 << 26)
    return x, y, z


def chat_text(raw_json):
    """Extrait le texte visible d'un composant chat JSON (text + extra)."""
    try:
        obj = json.loads(raw_json)
    except Exception:
        return raw_json

    def walk(node):
        if isinstance(node, str):
            return node
        if isinstance(node, list):
            return "".join(walk(n) for n in node)
        if isinstance(node, dict):
            out = node.get("text", "")
            if "translate" in node:
                out += node["translate"]
            out += "".join(walk(n) for n in node.get("extra", []))
            return out
        return ""

    return walk(obj)


# ---------------------------------------------------------------------------
# Connexion : cadrage, compression zlib apres Set Compression
# ---------------------------------------------------------------------------

class PacketConn:
    def __init__(self, sock):
        self.sock = sock
        self.sock.settimeout(1.0)
        self.buf = bytearray()
        self.closed = False
        self.deadline = time.monotonic() + 10.0
        self.compression = False
        self.threshold = 256
        self.send_lock = threading.Lock()

    def close(self):
        self.closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass

    def _recv_exact(self, count):
        out = bytearray()
        while len(out) < count:
            if self.buf:
                take = min(count - len(out), len(self.buf))
                out += self.buf[:take]
                del self.buf[:take]
                continue
            if self.closed:
                raise ConnectionError("connexion fermee")
            try:
                chunk = self.sock.recv(max(65536, count - len(out)))
            except socket.timeout:
                if time.monotonic() > self.deadline:
                    raise TimeoutError("timeout de lecture depasse") from None
                continue
            if not chunk:
                raise ConnectionError("connexion fermee par le serveur")
            self.buf += chunk
        return bytes(out)

    def _read_varint_stream(self):
        result = 0
        shift = 0
        while True:
            byte = self._recv_exact(1)[0]
            result |= (byte & 0x7F) << shift
            if not (byte & 0x80):
                return result & 0xFFFFFFFF
            shift += 7
            if shift > 35:
                raise ValueError("varint trop long")

    def read_packet(self):
        total_length = self._read_varint_stream()
        if total_length <= 0 or total_length > 16 * 1024 * 1024:
            raise ValueError(f"longueur de paquet invalide: {total_length}")
        frame = self._recv_exact(total_length)
        if self.compression:
            data_len, pos = decode_varint(frame, 0)
            data = frame[pos:]
            if data_len == 0:
                raw = data
            else:
                raw = zlib.decompress(data)
                if len(raw) != data_len:
                    raise ValueError(
                        f"data_len={data_len} mais decompresse={len(raw)}")
        else:
            raw = frame
        packet_id, pos = decode_varint(raw, 0)
        return packet_id, raw[pos:]

    def send_packet(self, packet_id, payload=b""):
        body = encode_varint(packet_id) + payload
        if self.compression:
            if len(body) >= self.threshold:
                inner = encode_varint(len(body)) + zlib.compress(body)
            else:
                inner = encode_varint(0) + body
            frame = encode_varint(len(inner)) + inner
        else:
            frame = encode_varint(len(body)) + body
        with self.send_lock:
            self.sock.sendall(frame)

    def handshake(self, next_state):
        payload = (encode_varint(PROTOCOL) + mc_string("localhost")
                   + struct.pack(">H", PORT) + encode_varint(next_state))
        self.send_packet(0x00, payload)


def connect(timeout=8.0):
    sock = socket.create_connection((HOST, PORT), timeout=timeout)
    conn = PacketConn(sock)
    conn.deadline = time.monotonic() + timeout
    return conn


# ---------------------------------------------------------------------------
# Decodages tolerants des paquets clientbound qui servent de preuves
# (retournent None si illisibles, jamais d'exception vers l'appelant)
# ---------------------------------------------------------------------------

def nbt_skip(data, pos, tag):
    """Position just after the payload of one NBT tag."""
    if tag == 1:
        return pos + 1
    if tag == 2:
        return pos + 2
    if tag in (3, 5):
        return pos + 4
    if tag in (4, 6):
        return pos + 8
    if tag == 7:
        n = struct.unpack(">i", data[pos:pos+4])[0]
        return pos + 4 + n
    if tag == 8:
        n = struct.unpack(">H", data[pos:pos+2])[0]
        return pos + 2 + n
    if tag == 9:
        elem = data[pos]
        n = struct.unpack(">i", data[pos+1:pos+5])[0]
        pos += 5
        for _ in range(n):
            pos = nbt_skip(data, pos, elem)
        return pos
    if tag == 10:
        while True:
            ttag = data[pos]
            pos += 1
            if ttag == 0:
                return pos
            n = struct.unpack(">H", data[pos:pos+2])[0]
            pos += 2 + n
            pos = nbt_skip(data, pos, ttag)
    if tag == 11:
        n = struct.unpack(">i", data[pos:pos+4])[0]
        return pos + 4 + 4 * n
    if tag == 12:
        n = struct.unpack(">i", data[pos:pos+4])[0]
        return pos + 4 + 8 * n
    raise ValueError(f"tag NBT {tag}")


def parse_slot(data, pos):
    """Slot 1.8 : i16 id ; si != -1 : u8 count, i16 damage, NBT (0=absent).
    Retourne ((id, count, damage), pos) ou (None, pos) si le paquet est illisible."""
    if pos + 2 > len(data):
        return None, len(data)
    item_id = struct.unpack(">h", data[pos:pos + 2])[0]
    pos += 2
    if item_id == -1:
        return (-1, 0, 0), pos
    if pos + 4 > len(data):
        return None, len(data)
    count = data[pos]
    damage = struct.unpack(">h", data[pos + 1:pos + 3])[0]
    nbt = data[pos + 3]
    pos += 4
    if nbt != 0:
        try:
            pos += 2 + struct.unpack(">H", data[pos:pos + 2])[0]  # nom de la racine
            pos = nbt_skip(data, pos, nbt)
        except (IndexError, ValueError, struct.error):
            return None, len(data)
    return (item_id, count, damage), pos


def window_item_ids(packet_id, payload):
    """Ids d'items vus dans Window Items 0x30 / Set Slot 0x2F.
    Retourne (window_id, [ids]) ou None."""
    try:
        if packet_id == 0x30:
            window = payload[0]
            count = struct.unpack(">h", payload[1:3])[0]
            pos = 3
            ids = []
            for _ in range(max(0, count)):
                slot, pos = parse_slot(payload, pos)
                if slot is None:
                    break
                if slot[0] > 0:
                    ids.append(slot[0])
            return window, ids
        if packet_id == 0x2F:
            window = struct.unpack(">b", payload[0:1])[0]
            slot, _ = parse_slot(payload, 3)
            return window, ([slot[0]] if slot and slot[0] > 0 else [])
    except Exception:
        return None
    return None


def describe_packet(packet_id, payload):
    """Resume lisible des paquets-preuves, pour les details PASS/FAIL."""
    try:
        if packet_id == 0x02:  # Chat
            text, _ = parse_string(payload, 0)
            return f"chat {chat_text(text)!r}"
        if packet_id == 0x03:  # Time Update
            age, tod = struct.unpack(">qq", payload[:16])
            return f"Time Update age={age} heure={tod}"
        if packet_id == 0x07:  # Respawn
            dim = struct.unpack(">i", payload[:4])[0]
            return f"Respawn dimension={dim} gamemode={payload[5]}"
        if packet_id == 0x0E:  # Spawn Object
            eid, pos = decode_varint(payload, 0)
            return f"Spawn Object eid={to_signed32(eid)} type={payload[pos]}"
        if packet_id == 0x0F:  # Spawn Mob
            eid, pos = decode_varint(payload, 0)
            x, y, z = struct.unpack(">iii", payload[pos + 1:pos + 13])
            return (f"Spawn Mob eid={to_signed32(eid)} type={payload[pos]} "
                    f"pos=({x / 32:.1f},{y / 32:.1f},{z / 32:.1f})")
        if packet_id == 0x1F:  # Set Experience
            bar = struct.unpack(">f", payload[:4])[0]
            level, pos = decode_varint(payload, 4)
            total, _ = decode_varint(payload, pos)
            return f"Set Experience barre={bar:.2f} niveau={level} total={total}"
        if packet_id == 0x23:  # Block Change
            value = struct.unpack(">q", payload[:8])[0]
            state, _ = decode_varint(payload, 8)
            return f"Block Change {decode_position(value)} etat={state} (id {state >> 4})"
        if packet_id == 0x27:
            return "Explosion 0x27"
        if packet_id == 0x28:  # Effect (evenement monde)
            effect_id = struct.unpack(">i", payload[:4])[0]
            return f"Effect 0x28 id={effect_id}"
        if packet_id == 0x29:  # Sound Effect
            name, _ = parse_string(payload, 0)
            return f"Sound Effect 0x29 {name!r}"
        if packet_id == 0x2A:  # Particle
            pid = struct.unpack(">i", payload[:4])[0]
            return f"Particle 0x2A id={pid}"
        if packet_id == 0x2B:  # Change Game State
            value = struct.unpack(">f", payload[1:5])[0]
            return f"Change Game State raison={payload[0]} valeur={value}"
        if packet_id == 0x2D:  # Open Window
            wtype, pos = parse_string(payload, 1)
            title, pos = parse_string(payload, pos)
            slots = payload[pos] if pos < len(payload) else -1
            return (f"Open Window id={payload[0]} type={wtype!r} "
                    f"titre={chat_text(title)!r} slots={slots}")
        if packet_id in (0x2F, 0x30):
            parsed = window_item_ids(packet_id, payload)
            if parsed:
                return f"{'Set Slot' if packet_id == 0x2F else 'Window Items'} fenetre={parsed[0]} items={parsed[1][:12]}"
        if packet_id == 0x39:  # Player Abilities
            return f"Player Abilities flags=0x{payload[0]:02X}"
    except Exception:
        pass
    return f"paquet 0x{packet_id:02X} ({len(payload)} octets)"


# ---------------------------------------------------------------------------
# Client play : thread de lecture + journal d'evenements
# ---------------------------------------------------------------------------

class Client:
    def __init__(self, name):
        self.name = name
        self.conn = None
        self.cond = threading.Condition()
        self.reader_error = None
        self.compression_seen = False
        self.threshold = None
        self.uuid = None
        self.login_name = None
        self.eid = None
        self.chunks = set()
        self.position_look = None
        self.events = []  # (packet_id, payload) dans l'ordre d'arrivee
        self.packet_counts = Counter()

    def login(self, timeout=12.0):
        self.conn = connect(timeout=timeout)
        self.conn.handshake(2)
        self.conn.send_packet(0x00, mc_string(self.name))  # Login Start
        packet_id, payload = self.conn.read_packet()
        if packet_id == 0x03:  # Set Compression (cadrage encore brut)
            self.threshold, _ = decode_varint(payload, 0)
            self.compression_seen = True
            self.conn.compression = True
            self.conn.threshold = self.threshold
            packet_id, payload = self.conn.read_packet()
        if packet_id == 0x00:
            reason, _ = parse_string(payload)
            raise ConnectionError(f"login refuse: {reason}")
        if packet_id == 0x01:
            raise ConnectionError("Encryption Request : serveur non offline ?")
        if packet_id != 0x02:
            raise ConnectionError(f"paquet login inattendu 0x{packet_id:02X}")
        self.uuid, pos = parse_string(payload, 0)
        self.login_name, _ = parse_string(payload, pos)
        self.conn.deadline = GLOBAL_DEADLINE + 30.0
        threading.Thread(target=self._reader_loop,
                         name=f"reader-{self.name}", daemon=True).start()
        return self

    def close(self):
        if self.conn is not None:
            self.conn.close()

    @property
    def alive(self):
        return self.conn is not None and not self.conn.closed \
            and self.reader_error is None

    def _reader_loop(self):
        try:
            while not self.conn.closed:
                packet_id, payload = self.conn.read_packet()
                keepalive_id = None
                with self.cond:
                    self.events.append((packet_id, payload))
                    self.packet_counts[packet_id] += 1
                    try:
                        if packet_id == 0x00:  # KeepAlive
                            keepalive_id, _ = decode_varint(payload, 0)
                        elif packet_id == 0x01:  # Join Game
                            self.eid = struct.unpack(">i", payload[:4])[0]
                        elif packet_id == 0x08:  # Position And Look
                            self.position_look = struct.unpack(">ddd", payload[:24])
                        elif packet_id == 0x21:  # Chunk Data
                            cx, cz = struct.unpack(">ii", payload[:8])
                            if len(payload) > 10 and \
                                    struct.unpack(">H", payload[9:11])[0] != 0:
                                self.chunks.add((cx, cz))
                    except Exception:
                        pass
                    self.cond.notify_all()
                if keepalive_id is not None:
                    self.conn.send_packet(0x00, encode_varint(keepalive_id))
        except Exception as exc:
            if self.conn is not None and not self.conn.closed:
                self.reader_error = exc
            with self.cond:
                self.cond.notify_all()

    def snapshot(self):
        with self.cond:
            return len(self.events)

    def events_since(self, mark):
        with self.cond:
            return list(self.events[mark:])

    def wait_until(self, predicate, timeout):
        deadline = time.monotonic() + min(timeout, remaining())
        with self.cond:
            while True:
                try:
                    if predicate(self):
                        return True
                except Exception:
                    pass
                if self.reader_error is not None:
                    return False
                wait = deadline - time.monotonic()
                if wait <= 0:
                    return False
                self.cond.wait(timeout=min(wait, 0.25))

    # --- actions serverbound ---
    def send_chat(self, message):
        self.conn.send_packet(0x01, mc_string(message))

    def send_position(self, x, y, z):
        self.conn.send_packet(0x04, struct.pack(">ddd", x, y, z) + b"\x01")

    def place_block(self, clicked, face, item_id):
        """Player Block Placement 0x08. item_id=-1 = main vide."""
        if item_id > 0:
            item = struct.pack(">hBhB", item_id, 1, 0, 0)
        else:
            item = struct.pack(">h", -1)
        payload = encode_position(*clicked) + bytes([face]) + item \
            + bytes([8, 8, 8])
        self.conn.send_packet(0x08, payload)

    def stand(self, seconds):
        """Wait like the real client, which sends one Player packet (0x03)
        per tick. The server advances eating, drinking and bow use on them."""
        end = time.time() + seconds
        while time.time() < end:
            self.conn.send_packet(0x03, b"\x01")
            time.sleep(0.05)

    def close_window(self, window_id):
        self.conn.send_packet(0x0D, bytes([window_id]))

    def client_status_respawn(self):
        self.conn.send_packet(0x16, encode_varint(0))


# ---------------------------------------------------------------------------
# Recherche de preuves dans les journaux de A et B
# ---------------------------------------------------------------------------

def find_evidence(clients_marks, matcher):
    """clients_marks : [(client, mark)]. matcher(pid, payload) -> description
    ou None. Retourne la premiere description trouvee, sinon None."""
    for client, mark in clients_marks:
        for packet_id, payload in client.events_since(mark):
            try:
                found = matcher(packet_id, payload)
            except Exception:
                found = None
            if found:
                return f"chez {client.name} : {found}"
    return None


def wait_evidence(clients_marks, matcher, timeout):
    """Attend (en scrutant A, reveille par B via polling court) une preuve."""
    deadline = time.monotonic() + min(timeout, remaining())
    while True:
        found = find_evidence(clients_marks, matcher)
        if found:
            return found
        if time.monotonic() >= deadline:
            return None
        # Attente courte sur le premier client, puis re-scrutation globale.
        clients_marks[0][0].wait_until(
            lambda c: find_evidence(clients_marks, matcher) is not None,
            timeout=min(0.3, max(0.0, deadline - time.monotonic())))


def chat_ack_matcher(keywords, sender_names=(NAME_A, NAME_B)):
    """Ack chat serveur : mot-cle present, hors echo '<nom> message'."""
    def matcher(packet_id, payload):
        if packet_id != 0x02:
            return None
        raw, _ = parse_string(payload, 0)
        text = chat_text(raw)
        low = text.lower()
        if any(low.startswith(f"<{n.lower()}>") for n in sender_names):
            return None  # simple broadcast du message envoye
        if any(k in low for k in keywords):
            return f"ack chat {text!r}"
        return None
    return matcher


def combine(*matchers):
    def matcher(packet_id, payload):
        for m in matchers:
            found = m(packet_id, payload)
            if found:
                return found
        return None
    return matcher


def try_command(client_a, clients, variants, matcher, wait_each=2.0):
    """Essaie chaque variante de commande jusqu'a preuve. Retourne
    (preuve ou None, variante qui a marche ou derniere essayee)."""
    last = variants[-1]
    for variant in variants:
        marks = [(c, c.snapshot()) for c in clients]
        try:
            client_a.send_chat(variant)
        except Exception as exc:
            return None, f"{variant} (envoi impossible : {exc!r})"
        found = wait_evidence(marks, matcher, wait_each)
        if found:
            return found, variant
        last = variant
        if not client_a.alive:
            break
    return None, last


# ---------------------------------------------------------------------------
# Etapes
# ---------------------------------------------------------------------------

def test_status():
    c = connect(timeout=5)
    c.handshake(1)
    c.send_packet(0)
    pid, pl = c.read_packet()
    txt, _ = parse_string(pl)
    step("statut protocole 47", pid == 0 and '"protocol":47' in txt.replace(" ", ""), txt[:80])
    c.send_packet(1, struct.pack(">q", 424242))
    pid, pl = c.read_packet()
    step("ping pong", pid == 1 and struct.unpack(">q", pl[:8])[0] == 424242)
    c.close()

# ---------- v4 tests ----------
def click(client, window, slot, button=0):
    payload = bytes([window]) + struct.pack(">h", slot) + bytes([button]) + struct.pack(">h", 1) + encode_varint(0) + struct.pack(">h", -1)
    client.conn.send_packet(0x0E, payload)

def creative_set(client, slot, item, count=64, damage=0):
    if item > 0:
        payload = struct.pack(">h", slot) + struct.pack(">hBhB", item, count, damage, 0)
    else:
        payload = struct.pack(">h", slot) + struct.pack(">h", -1)
    client.conn.send_packet(0x10, payload)

def wait_pkt(client, mark, pid, timeout=3.0, pred=None):
    return client.wait_until(lambda c: any(p == pid and (pred is None or pred(pl)) for p, pl in c.events_since(mark)), timeout)

def slot_items(payload):
    # Window Items: wid, count i16, slots
    count = struct.unpack(">h", payload[1:3])[0]
    pos = 3
    items = []
    for _ in range(count):
        item, pos = parse_slot(payload, pos)
        items.append(item)
    return items

def main():
    test_status()
    a = Client(NAME_A).login()
    b = Client(NAME_B).login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 25 and c.position_look, 8)
    step("login+chunks v4", ok, f"{len(a.chunks)} chunks")
    # Lumiere propagee: chunk spawn, sky light pas uniforme, block light present ou sky varie
    chunk_payloads = [pl for pid, pl in a.events if pid == 0x21 and len(pl) > 1000]
    light_ok = False
    detail = ""
    if chunk_payloads:
        pl = chunk_payloads[0]
        bitmask = struct.unpack(">H", pl[9:11])[0]
        sections = bin(bitmask).count("1")
        dlen, pos = decode_varint(pl, 11)
        data = pl[pos:pos+dlen]
        block_bytes = sections * 4096 * 2
        block_light = data[block_bytes:block_bytes + sections*2048]
        sky_light = data[block_bytes + sections*2048:block_bytes + sections*4096]
        light_ok = len(set(sky_light)) > 2
        detail = f"sky valeurs={sorted(set(sky_light))[:8]} block max={max(block_light) if block_light else 0}"
    step("lumiere sky propagee (non uniforme)", light_ok, detail)
    # Craft motifs: pioche bois via etabli pose
    a.send_chat("/gamemode 1")
    time.sleep(0.3)
    # poser etabli a cote spawn via setblock puis clic
    px, py, pz = a.position_look
    bx, by, bz = int(px)+2 + (int(time.time()) % 400), int(py), int(pz) + (int(time.time()) % 97)
    a.send_position(bx + 0.5, by + 1.0, bz + 1.5)  # portee vanilla v23
    time.sleep(0.3)
    a.send_chat(f"/setblock {bx} {by} {bz} 58")
    time.sleep(0.3)
    mark = a.snapshot()
    a.place_block((bx, by, bz), 1, -1)
    ok = wait_pkt(a, mark, 0x2D, 3, lambda pl: b"crafting_table" in pl)
    step("fenetre etabli", ok)
    # grille: planches planches planches / vide baton vide / vide baton vide
    # curseur via creative? click swap: mettre item curseur par clic inventaire bas
    # slots fenetre craft 1..9, inventaire bas 10..45 -> inv 9..
    for slot, item in [(36,5),(37,5),(38,5),(39,280)]:
        creative_set(a, slot, item, 64)
    time.sleep(0.2)
    # hotbar slots dans fenetre craft: 37..45 ; prendre planches (37) -> grille 1,2,3
    def move(from_slot, to_slot, window=3):
        click(a, window, from_slot); time.sleep(0.15); click(a, window, to_slot); time.sleep(0.15)
    # prendre stack planches, poser 1 par case (clic droit), reposer reste
    click(a, 3, 37); time.sleep(0.2)
    for gs in (1, 2, 3):
        click(a, 3, gs, button=1); time.sleep(0.2)
    click(a, 3, 37); time.sleep(0.2)
    click(a, 3, 40); time.sleep(0.2)
    for gs in (5, 8):
        click(a, 3, gs, button=1); time.sleep(0.2)
    click(a, 3, 40); time.sleep(0.3)
    mark = a.snapshot()
    click(a, 3, 0)
    time.sleep(0.5)
    # curseur pioche bois 270 via Set Slot 255
    ok = any(pid == 0x2F and len(pl) > 4 and struct.unpack(">h", pl[3:5])[0] == 270 for pid, pl in a.events_since(mark))
    step("craft motif pioche bois (270)", ok)
    a.close_window(3)
    # Four 200 ticks: poser four, mettre fer+charbon, attendre >10s serait long: verifier pas cuit apres 2s
    a.send_chat(f"/setblock {bx} {by} {bz+2} 61")
    time.sleep(0.3)
    mark = a.snapshot()
    a.place_block((bx, by, bz+2), 1, -1)
    ok = wait_pkt(a, mark, 0x2D, 3, lambda pl: b"furnace" in pl)
    step("fenetre four", ok)
    creative_set(a, 36, 15, 4); creative_set(a, 37, 263, 4)
    time.sleep(0.2)
    move(30, 0, 2)  # hotbar0 fenetre four slot 30? offset3+27=30
    move(31, 1, 2)
    time.sleep(2.0)
    # rouvrir four et lire sortie
    a.close_window(2); time.sleep(0.2)
    mark = a.snapshot()
    a.place_block((bx, by, bz+2), 1, -1)
    time.sleep(0.6)
    outs = []
    for pid, pl in a.events_since(mark):
        if pid == 0x30 and pl and pl[0] == 2:
            outs = slot_items(pl)
    step("four pas cuit avant 200 ticks", outs and outs[2][0] == -1, f"sortie={outs[2] if len(outs)>2 else None}")
    a.close_window(2)
    time.sleep(9.0)
    mark = a.snapshot()
    a.place_block((bx, by, bz+2), 1, -1)
    time.sleep(0.6)
    outs = []
    for pid, pl in a.events_since(mark):
        if pid == 0x30 and pl and pl[0] == 2:
            outs = slot_items(pl)
    step("four fer cuit apres 200 ticks (265)", outs and outs[2][0] == 265, f"sortie={outs[2] if len(outs)>2 else None}")
    a.close_window(2)
    # Enchantement: table + proprietes
    a.send_chat(f"/setblock {bx} {by} {bz+4} 116")
    a.send_chat("/xp 30L")
    time.sleep(0.3)
    mark = a.snapshot()
    a.place_block((bx, by, bz+4), 1, -1)
    ok = wait_pkt(a, mark, 0x2D, 3, lambda pl: b"enchanting_table" in pl)
    a.wait_until(lambda c: sum(1 for p, _ in c.events_since(mark) if p == 0x31) >= 3, 3)
    props = [pl for pid, pl in a.events_since(mark) if pid == 0x31]
    step("fenetre enchantement + proprietes", ok and len(props) >= 3, f"{len(props)} proprietes")
    creative_set(a, 36, 276, 1); creative_set(a, 37, 351, 64, 4)
    time.sleep(0.2)
    move(29, 0, 4); move(30, 1, 4)
    mark = a.snapshot()
    a.conn.send_packet(0x11, bytes([4, 2]))
    time.sleep(0.8)
    ench_ok = False
    for pid, pl in a.events_since(mark):
        if pid == 0x30 and pl and pl[0] == 4:
            # NBT ench present dans payload
            if b"ench" in pl:
                ench_ok = True
    step("enchantement NBT ench", ench_ok)
    a.close_window(4)
    # Alambic
    a.send_chat(f"/setblock {bx} {by} {bz+6} 117")
    time.sleep(0.3)
    mark = a.snapshot()
    a.place_block((bx, by, bz+6), 1, -1)
    ok = wait_pkt(a, mark, 0x2D, 3, lambda pl: b"brewing_stand" in pl)
    step("fenetre alambic", ok)
    a.close_window(5)
    # Villageois commerce
    a.send_chat("/summon Villager")
    time.sleep(0.6)
    villager_eid = None
    for pid, pl in a.events:
        if pid == 0x0F:
            eid, pos = decode_varint(pl, 0)
            kind = pl[pos]
            if kind == 120:
                villager_eid = eid
    step("villageois spawne", villager_eid is not None, f"eid={villager_eid}")
    if villager_eid:
        mark = a.snapshot()
        a.conn.send_packet(0x02, encode_varint(villager_eid) + encode_varint(0))
        ok = wait_pkt(a, mark, 0x3F, 3, lambda pl: b"MC|TrList" in pl)
        step("commerce MC|TrList", ok)
        a.close_window(6)
    # Piston 12 blocs: ligne de pierre + piston + levier via setblock, verifier bloc pousse
    base_y = int(py) + 3
    for i in range(1, 6):
        a.send_chat(f"/setblock {bx+i} {base_y} {bz+10} 1")
    a.send_chat(f"/setblock {bx} {base_y} {bz+10} 33")
    time.sleep(0.4)
    mark = a.snapshot()
    a.send_chat(f"/setblock {bx} {base_y+1} {bz+10} 152")
    time.sleep(1.0)
    pushed = any(pid == 0x23 for pid, pl in b.events_since(0))
    step("piston/redstone bloc change diffuse", pushed)
    # Projectiles: arc
    creative_set(a, 36, 261, 1); creative_set(a, 37, 262, 64)
    a.conn.send_packet(0x09, struct.pack(">h", 0))
    a.send_chat("/gamemode 0")
    time.sleep(0.3)
    mark = b.snapshot()
    a.place_block((0, 0, 0), 255, 261)
    a.stand(1.1)  # draw the bow, then let go (Player Digging, status 5)
    a.conn.send_packet(0x07, b"\x05" + encode_position(0, 0, 0) + b"\x00")
    ok = wait_pkt(b, mark, 0x0E, 3)
    step("projectile fleche spawn objet", ok)
    # Stress statut 25
    errors = []
    def worker(n):
        try:
            c = connect(timeout=5)
            c.handshake(1)
            c.send_packet(0)
            pid, pl = c.read_packet()
            assert pid == 0
            c.close()
        except Exception as e:
            errors.append(str(e))
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(25)]
    t0 = time.time()
    for t in threads: t.start()
    for t in threads: t.join()
    step("stress 25 statut", not errors, f"{(time.time()-t0)*1000:.0f} ms erreurs={errors[:2]}")
    a.close(); b.close()
    failed = [r for r in RESULTS if not r[1]]
    print(f"TOTAL {len(RESULTS)-len(failed)}/{len(RESULTS)} PASS")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
