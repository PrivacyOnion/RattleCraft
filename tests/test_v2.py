#!/usr/bin/env python3
"""
Faux client Minecraft 1.8.9 (protocole 47) — tests du serveur RattleCraft v2.

Usage : python3 test_v2.py [port]        (defaut : 25566)

Spec testee :
  - Statut / ping (handshake etat 1).
  - Login (etat 2) : Set Compression (login 0x03, seuil 256) puis
    Login Success (0x02). Apres Set Compression, tout paquet, dans les
    deux sens, est cadre [longueur totale varint][data_len varint][donnees] :
    data_len = 0 -> donnees brutes (id + payload), sinon donnees =
    zlib(id + payload) et data_len = taille decompressee.
  - Play : Join Game 0x01, Spawn Position 0x05, 25 chunks 0x21 (5x5,
    vraie generation : herbe id 2 presente, terrain pas plat),
    Player Position And Look 0x08, Window Items 0x30, KeepAlive 0x00
    (repondu en serverbound 0x00 avec le meme id).
  - Chat : A envoie serverbound 0x01 "salut v2", B (second login) recoit
    clientbound 0x02 (JSON contenant le message et le nom de A),
    Spawn Player 0x0C (B voit A, ou A voit B) et Player List Item 0x38.
  - Mouvement : A envoie serverbound 0x04 deplace de +3 en x,
    B recoit Entity Teleport 0x18 (eid de A, x approximatif).
  - Blocs : pose de pierre (Player Block Placement serverbound 0x08,
    clic sur le dessus de (8,79,8), item 1 -> bloc en (8,80,8)) puis
    casse (Player Digging serverbound 0x07, status 0) ; B recoit les
    Block Change 0x23 correspondants (etat 16 puis etat 0).
  - Redstone basique : levier 69 en (10,80,8), fil 55 en (11,80,8),
    lampe en (12,80,8) ; B doit voir la lampe allumee (etat 124<<4,
    123<<4 = eteinte accepte avant l'allumage). Les Block Change sont
    collectes dans un dict position -> etat (dernier etat connu).
  - Stress leger : 10 clients statut en parallele.

Affiche PASS/FAIL par etape, code de sortie non nul si un test echoue.
Tous les timeouts sont bornes (aucun blocage infini).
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
EXPECTED_THRESHOLD = 256

# Borne globale : meme si chaque etape consomme tout son timeout,
# le test se termine. Les attentes individuelles sont plafonnees par ceci.
GLOBAL_DEADLINE = time.monotonic() + 180.0

NAME_A = "AliceV2"
NAME_B = "BobV2"

RESULTS = []  # liste de (nom, ok, detail)


def step(name, ok, detail=""):
    ok = bool(ok)
    RESULTS.append((name, ok, detail))
    suffix = f" — {detail}" if detail else ""
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{suffix}", flush=True)
    return ok


def remaining():
    return max(0.0, GLOBAL_DEADLINE - time.monotonic())


# ---------------------------------------------------------------------------
# Primitives protocole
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
    """Retourne (valeur non signee 32 bits, position suivante)."""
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
    """Position 1.8 : ((x & 0x3FFFFFF) << 38) | ((y & 0xFFF) << 26) | (z & 0x3FFFFFF)."""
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


# ---------------------------------------------------------------------------
# Connexion : cadrage des paquets, avec ou sans compression
# ---------------------------------------------------------------------------

class PacketConn:
    def __init__(self, sock):
        self.sock = sock
        self.sock.settimeout(1.0)  # reveils periodiques pour borner les attentes
        self.buf = bytearray()
        self.closed = False
        self.deadline = time.monotonic() + 10.0
        self.compression = False
        self.threshold = EXPECTED_THRESHOLD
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
                chunk = self.sock.recv(max(4096, count - len(out)))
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
        """Retourne (packet_id, payload). Gere le cadrage compresse si actif."""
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
                data = zlib.compress(body)
                inner = encode_varint(len(body)) + data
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


def connect(timeout=10.0):
    sock = socket.create_connection((HOST, PORT), timeout=timeout)
    conn = PacketConn(sock)
    conn.deadline = time.monotonic() + timeout
    return conn


# ---------------------------------------------------------------------------
# Client play : thread de lecture, etat collecte, reponse KeepAlive auto
# ---------------------------------------------------------------------------

class Client:
    def __init__(self, name):
        self.name = name
        self.conn = None
        self.cond = threading.Condition()
        self.reader = None
        self.reader_error = None

        # Login
        self.compression_seen = False
        self.threshold = None
        self.uuid = None
        self.login_name = None

        # Play (rempli par le thread de lecture)
        self.packet_counts = Counter()
        self.eid = None
        self.join_info = None
        self.spawn_position = None
        self.chunks = {}            # (cx, cz) -> payload brut 0x21
        self.position_look = None   # (x, y, z)
        self.window_items = []      # (window_id, count)
        self.keepalives = []        # ids recus
        self.chats = []             # chaines JSON brutes
        self.spawn_players = []     # eids
        self.player_lists = []      # payloads bruts 0x38
        self.teleports = []         # (eid, x, y, z)
        self.entity_moves = []      # (packet_id, eid) 0x15 / 0x17, diagnostic
        self.block_changes = []     # ((x, y, z), etat) dans l'ordre d'arrivee
        self.block_state = {}       # (x, y, z) -> dernier etat connu
        self.disconnect = None

    # --- login synchrone, puis demarrage du thread de lecture ---
    def login(self, timeout=15.0):
        self.conn = connect(timeout=timeout)
        self.conn.handshake(2)
        self.conn.send_packet(0x00, mc_string(self.name))  # Login Start

        packet_id, payload = self.conn.read_packet()
        if packet_id == 0x03:  # Set Compression (encore en cadrage brut)
            self.threshold, _ = decode_varint(payload, 0)
            self.compression_seen = True
            self.conn.compression = True
            self.conn.threshold = self.threshold
            packet_id, payload = self.conn.read_packet()
        if packet_id == 0x00:
            reason, _ = parse_string(payload)
            raise ConnectionError(f"login refuse (disconnect): {reason}")
        if packet_id == 0x01:
            raise ConnectionError("Encryption Request recu : serveur non offline ?")
        if packet_id != 0x02:
            raise ConnectionError(f"paquet login inattendu: id=0x{packet_id:02X}")
        self.uuid, pos = parse_string(payload, 0)
        self.login_name, _ = parse_string(payload, pos)

        # A partir d'ici, lecture en arriere-plan (KeepAlive repondus auto).
        self.conn.deadline = GLOBAL_DEADLINE + 30.0
        self.reader = threading.Thread(
            target=self._reader_loop, name=f"reader-{self.name}", daemon=True)
        self.reader.start()
        return self

    def close(self):
        if self.conn is not None:
            self.conn.close()

    def _reader_loop(self):
        try:
            while not self.conn.closed:
                packet_id, payload = self.conn.read_packet()
                keepalive_id = self._dispatch(packet_id, payload)
                if keepalive_id is not None:
                    # Serverbound KeepAlive 0x00, meme id (cadrage compresse).
                    self.conn.send_packet(0x00, encode_varint(keepalive_id))
        except Exception as exc:  # fin de connexion, timeout global, etc.
            if not self.conn.closed:
                self.reader_error = exc
            with self.cond:
                self.cond.notify_all()

    def _dispatch(self, packet_id, payload):
        """Met a jour l'etat collecte. Retourne l'id KeepAlive a repondre, ou None."""
        keepalive_id = None
        with self.cond:
            self.packet_counts[packet_id] += 1
            try:
                if packet_id == 0x00:  # KeepAlive
                    keepalive_id, _ = decode_varint(payload, 0)
                    self.keepalives.append(keepalive_id)
                elif packet_id == 0x01:  # Join Game
                    self.eid = struct.unpack(">i", payload[:4])[0]
                    self.join_info = payload
                elif packet_id == 0x02:  # Chat Message
                    text, _ = parse_string(payload, 0)
                    self.chats.append(text)
                elif packet_id == 0x05:  # Spawn Position
                    value = struct.unpack(">q", payload[:8])[0]
                    self.spawn_position = decode_position(value)
                elif packet_id == 0x08:  # Player Position And Look
                    self.position_look = struct.unpack(">ddd", payload[:24])
                elif packet_id == 0x0C:  # Spawn Player
                    eid, _ = decode_varint(payload, 0)
                    self.spawn_players.append(to_signed32(eid))
                elif packet_id == 0x18:  # Entity Teleport
                    eid, pos = decode_varint(payload, 0)
                    fx, fy, fz = struct.unpack(">iii", payload[pos:pos + 12])
                    self.teleports.append(
                        (to_signed32(eid), fx / 32.0, fy / 32.0, fz / 32.0))
                elif packet_id in (0x15, 0x17):  # Entity Relative Move (+ Look)
                    eid, _ = decode_varint(payload, 0)
                    self.entity_moves.append((packet_id, to_signed32(eid)))
                elif packet_id == 0x21:  # Chunk Data
                    cx, cz = struct.unpack(">ii", payload[:8])
                    self.chunks[(cx, cz)] = payload
                elif packet_id == 0x23:  # Block Change
                    value = struct.unpack(">q", payload[:8])[0]
                    state, _ = decode_varint(payload, 8)
                    position = decode_position(value)
                    self.block_changes.append((position, state))
                    self.block_state[position] = state
                elif packet_id == 0x30:  # Window Items
                    window_id = payload[0]
                    count = struct.unpack(">h", payload[1:3])[0]
                    self.window_items.append((window_id, count))
                elif packet_id == 0x38:  # Player List Item
                    self.player_lists.append(payload)
                elif packet_id == 0x40:  # Disconnect (play)
                    self.disconnect, _ = parse_string(payload, 0)
            except Exception:
                # Paquet mal forme : compte ci-dessus, ignore pour l'etat.
                pass
            self.cond.notify_all()
        return keepalive_id

    def wait_until(self, predicate, timeout):
        """Attend que predicate(self) soit vrai. Timeout borne (et global)."""
        deadline = time.monotonic() + min(timeout, remaining())
        with self.cond:
            while True:
                try:
                    if predicate(self):
                        return True
                except Exception:
                    pass
                wait = deadline - time.monotonic()
                if wait <= 0:
                    return False
                self.cond.wait(timeout=min(wait, 0.5))

    # --- actions serverbound ---
    def send_chat(self, message):
        self.conn.send_packet(0x01, mc_string(message))

    def send_position(self, x, y, z, on_ground=True):
        payload = struct.pack(">ddd", x, y, z) + bytes([1 if on_ground else 0])
        self.conn.send_packet(0x04, payload)

    def place_block(self, clicked, face, item_id):
        """Player Block Placement 0x08 : position cliquee, face, item tenu,
        curseur 3x u8. Item : i16 id, u8 count, i16 damage, u8 0 (NBT absent)."""
        payload = (encode_position(*clicked) + bytes([face])
                   + struct.pack(">hBhB", item_id, 1, 0, 0)
                   + bytes([8, 8, 8]))
        self.conn.send_packet(0x08, payload)

    def dig_block(self, position, face=1, status=0):
        """Player Digging 0x07 : status u8, position i64, face u8."""
        payload = bytes([status]) + encode_position(*position) + bytes([face])
        self.conn.send_packet(0x07, payload)


def wait_with_retries(observer, action, predicate, total_timeout=10.0,
                      retry_interval=3.5):
    """Execute action(), attend predicate(observer), reessaie si besoin.
    Utile si le premier envoi croise l'initialisation cote serveur.
    Les actions reessayees sont idempotentes (meme chat / position / bloc)."""
    deadline = time.monotonic() + min(total_timeout, remaining())
    while True:
        try:
            action()
        except Exception as exc:
            print(f"    envoi impossible : {exc!r}", flush=True)
            return False
        wait = min(retry_interval, max(0.0, deadline - time.monotonic()))
        if observer.wait_until(predicate, wait):
            return True
        if time.monotonic() >= deadline:
            return False


# ---------------------------------------------------------------------------
# Analyse des chunks 0x21
# ---------------------------------------------------------------------------

def analyse_chunks(chunk_payloads):
    """Decode les sections selon le bitmask (blocs u16 LE, id<<4 | meta).
    Retourne des statistiques : herbe, hauteurs de surface, ids vus."""
    stats = {
        "chunks": 0, "malformed": 0, "grass": 0, "block_ids": Counter(),
        "surface_heights": set(), "top_ids": Counter(),
    }
    for payload in chunk_payloads:
        try:
            # En-tete 1.8 : cx i32, cz i32, ground_up bool, bitmask u16,
            # taille des donnees varint, puis les donnees.
            bitmask = struct.unpack(">H", payload[9:11])[0]
            data_size, pos = decode_varint(payload, 11)
            data = payload[pos:pos + data_size]
            sections = [s for s in range(16) if bitmask & (1 << s)]
            if len(data) < len(sections) * 8192:
                raise ValueError("donnees de chunk trop courtes")
            columns = {}  # (x, z) local -> (hauteur max, id du bloc du dessus)
            for index, section in enumerate(sections):
                block_data = data[index * 8192:(index + 1) * 8192]
                values = struct.unpack("<4096H", block_data)
                base_y = section * 16
                for i, value in enumerate(values):
                    block_id = value >> 4
                    if block_id == 0:
                        continue
                    stats["block_ids"][block_id] += 1
                    if block_id == 2:
                        stats["grass"] += 1
                    y = base_y + (i >> 8)
                    column = (i & 0xF, (i >> 4) & 0xF)
                    if column not in columns or y > columns[column][0]:
                        columns[column] = (y, block_id)
            for height, top_id in columns.values():
                stats["surface_heights"].add(height)
                stats["top_ids"][top_id] += 1
            stats["chunks"] += 1
        except Exception:
            stats["malformed"] += 1
    return stats


# ---------------------------------------------------------------------------
# Etapes de test
# ---------------------------------------------------------------------------

def test_status():
    conn = connect(timeout=10.0)
    try:
        conn.handshake(1)
        conn.send_packet(0x00)  # Status Request
        packet_id, payload = conn.read_packet()
        if packet_id != 0x00:
            return False, f"reponse statut id=0x{packet_id:02X}, attendu 0x00"
        text, _ = parse_string(payload, 0)
        status = json.loads(text)
        protocol = status.get("version", {}).get("protocol")
        if protocol != PROTOCOL:
            return False, f"protocole annonce={protocol}, attendu {PROTOCOL} ({text[:120]})"
        conn.send_packet(0x01, struct.pack(">q", 123456789))  # Ping
        packet_id, payload = conn.read_packet()
        pong = struct.unpack(">q", payload[:8])[0] if len(payload) >= 8 else None
        if packet_id != 0x01 or pong != 123456789:
            return False, f"pong id=0x{packet_id:02X} valeur={pong}"
        players = status.get("players", {})
        return True, (f"protocole {protocol}, joueurs "
                      f"{players.get('online')}/{players.get('max')}, ping/pong OK")
    finally:
        conn.close()


def test_stress(count=10):
    errors = []

    def worker(n):
        try:
            conn = connect(timeout=10.0)
            try:
                conn.handshake(1)
                conn.send_packet(0x00)
                packet_id, payload = conn.read_packet()
                text, _ = parse_string(payload, 0)
                protocol = json.loads(text).get("version", {}).get("protocol")
                if packet_id != 0x00 or protocol != PROTOCOL:
                    errors.append(f"{n}: id=0x{packet_id:02X} protocole={protocol}")
            finally:
                conn.close()
        except Exception as exc:
            errors.append(f"{n}: {exc!r}")

    started = time.monotonic()
    threads = [threading.Thread(target=worker, args=(i,), daemon=True)
               for i in range(count)]
    for thread in threads:
        thread.start()
    deadline = started + min(20.0, remaining())
    for thread in threads:
        thread.join(timeout=max(0.0, deadline - time.monotonic()))
    alive = sum(1 for t in threads if t.is_alive())
    elapsed_ms = (time.monotonic() - started) * 1000
    if errors or alive:
        return False, f"erreurs={errors} threads_bloques={alive} en {elapsed_ms:.0f} ms"
    return True, f"{count} clients statut paralleles OK en {elapsed_ms:.0f} ms"


def describe_player_lists(client):
    names = []
    for payload in client.player_lists:
        for name in (NAME_A, NAME_B):
            if name.encode() in payload and name not in names:
                names.append(name)
    return names


def main():
    print(f"Tests RattleCraft v2 sur {HOST}:{PORT} (protocole {PROTOCOL})")
    client_a = None
    client_b = None
    try:
        # --- 1. Statut / ping ---
        try:
            ok, detail = test_status()
        except Exception as exc:
            ok, detail = False, repr(exc)
        step("statut + ping", ok, detail)

        # --- 2. Login A : compression puis Login Success ---
        client_a = Client(NAME_A)
        try:
            client_a.login()
            step("login A : Set Compression (0x03) avant Login Success (0x02)",
                 client_a.compression_seen
                 and client_a.threshold == EXPECTED_THRESHOLD
                 and client_a.login_name == NAME_A,
                 f"compression={client_a.compression_seen} "
                 f"seuil={client_a.threshold} (attendu {EXPECTED_THRESHOLD}) "
                 f"uuid={client_a.uuid} nom={client_a.login_name}")
        except Exception as exc:
            step("login A : Set Compression (0x03) avant Login Success (0x02)",
                 False, repr(exc))
            client_a = None

        # --- 3. Play initial A ---
        if client_a is not None:
            core_ready = client_a.wait_until(
                lambda c: (c.eid is not None and c.spawn_position is not None
                           and len(c.chunks) >= 25
                           and c.position_look is not None
                           and len(c.window_items) >= 1),
                timeout=15.0)
            # Le KeepAlive peut arriver juste apres le reste : attente dediee.
            client_a.wait_until(lambda c: len(c.keepalives) >= 1, timeout=10.0)

            step("play A : Join Game 0x01", client_a.eid is not None,
                 f"eid={client_a.eid}")
            step("play A : Spawn Position 0x05",
                 client_a.spawn_position is not None,
                 f"spawn={client_a.spawn_position}")
            coords = sorted(client_a.chunks)
            xs = sorted({cx for cx, _ in coords})
            zs = sorted({cz for _, cz in coords})
            step("play A : 25 chunks 0x21 (5x5)", len(client_a.chunks) >= 25,
                 f"{len(client_a.chunks)} chunks distincts, cx={xs}, cz={zs}")

            stats = analyse_chunks(list(client_a.chunks.values()))
            heights = sorted(stats["surface_heights"])
            not_flat = len(heights) >= 2
            step("play A : generation reelle (herbe id 2, pas que du plat)",
                 stats["grass"] > 0 and not_flat and stats["malformed"] == 0,
                 f"herbe={stats['grass']} blocs, hauteurs de surface "
                 f"min={heights[0] if heights else '-'} "
                 f"max={heights[-1] if heights else '-'} "
                 f"({len(heights)} distinctes), ids du dessus="
                 f"{dict(stats['top_ids'].most_common(5))}, "
                 f"chunks illisibles={stats['malformed']}")
            step("play A : Player Position And Look 0x08",
                 client_a.position_look is not None,
                 f"position={client_a.position_look}")
            step("play A : Window Items 0x30 (inventaire)",
                 len(client_a.window_items) >= 1,
                 f"fenetres={client_a.window_items}")
            step("play A : KeepAlive 0x00 recu (repondu automatiquement)",
                 len(client_a.keepalives) >= 1,
                 f"keepalives={client_a.keepalives[:5]}"
                 + ("" if core_ready else " ; paquets initiaux incomplets"))
        else:
            for name in ("play A : Join Game 0x01", "play A : Spawn Position 0x05",
                         "play A : 25 chunks 0x21 (5x5)",
                         "play A : generation reelle (herbe id 2, pas que du plat)",
                         "play A : Player Position And Look 0x08",
                         "play A : Window Items 0x30 (inventaire)",
                         "play A : KeepAlive 0x00 recu (repondu automatiquement)"):
                step(name, False, "saute : login A en echec")

        # --- 4. Login B + visibilite mutuelle ---
        if client_a is not None:
            a_spawns_before = len(client_a.spawn_players)
            a_lists_before = len(client_a.player_lists)
            client_b = Client(NAME_B)
            try:
                client_b.login()
                b_ready = client_b.wait_until(
                    lambda c: (c.eid is not None and c.position_look is not None
                               and len(c.chunks) >= 25),
                    timeout=15.0)
                step("login B + play initial (join, position, chunks)",
                     b_ready and client_b.login_name == NAME_B,
                     f"eid={client_b.eid} nom={client_b.login_name} "
                     f"compression={client_b.compression_seen} "
                     f"seuil={client_b.threshold} chunks={len(client_b.chunks)} "
                     f"position={client_b.position_look}")
            except Exception as exc:
                step("login B + play initial (join, position, chunks)",
                     False, repr(exc))
                client_b = None

            if client_b is not None:
                visible = client_b.wait_until(
                    lambda c: (client_a.eid in c.spawn_players
                               or client_b.eid in client_a.spawn_players[a_spawns_before:])
                    and len(c.player_lists) >= 1,
                    timeout=10.0)
                step("visibilite : Spawn Player 0x0C + Player List Item 0x38",
                     visible,
                     f"B voit spawn de {client_b.spawn_players} "
                     f"(eid A={client_a.eid}), A voit spawn de "
                     f"{client_a.spawn_players[a_spawns_before:]} "
                     f"(eid B={client_b.eid}), player lists B="
                     f"{len(client_b.player_lists)} "
                     f"(noms vus: {describe_player_lists(client_b)}), "
                     f"nouvelles chez A="
                     f"{len(client_a.player_lists) - a_lists_before}")
            else:
                step("visibilite : Spawn Player 0x0C + Player List Item 0x38",
                     False, "saute : login B en echec")
        else:
            step("login B + play initial (join, position, chunks)",
                 False, "saute : login A en echec")
            step("visibilite : Spawn Player 0x0C + Player List Item 0x38",
                 False, "saute : login A en echec")

        both = client_a is not None and client_b is not None

        # --- 5. Chat A -> B ---
        if both:
            chats_before = len(client_b.chats)
            received = wait_with_retries(
                client_b,
                action=lambda: client_a.send_chat("salut v2"),
                predicate=lambda c: any(
                    "salut v2" in text and NAME_A in text
                    for text in c.chats[chats_before:]),
                total_timeout=10.0)
            step("chat : A envoie 'salut v2', B recoit 0x02 avec le nom de A",
                 received,
                 f"chats recus par B={client_b.chats[chats_before:]}")
        else:
            step("chat : A envoie 'salut v2', B recoit 0x02 avec le nom de A",
                 False, "saute : A ou B absent")

        # --- 6. Mouvement A (+3 en x) vu par B ---
        if both and client_a.position_look is not None:
            base_x, base_y, base_z = client_a.position_look
            target_x = base_x + 3.0
            teleports_before = len(client_b.teleports)
            moved = wait_with_retries(
                client_b,
                action=lambda: client_a.send_position(target_x, base_y, base_z),
                predicate=lambda c: any(
                    eid == client_a.eid and abs(x - target_x) <= 0.75
                    for eid, x, _y, _z in c.teleports[teleports_before:]),
                total_timeout=10.0)
            step("mouvement : A avance de +3 en x, B recoit Entity Teleport 0x18",
                 moved,
                 f"de x={base_x} vers x={target_x}, teleports vus par B="
                 f"{client_b.teleports[teleports_before:]}, autres mouvements="
                 f"{client_b.entity_moves}")
        else:
            step("mouvement : A avance de +3 en x, B recoit Entity Teleport 0x18",
                 False, "saute : A ou B absent, ou position de A inconnue")

        # --- 7. Pose puis casse d'un bloc, vues par B ---
        if both:
            # v23 portee vanilla 8 blocs: se placer a cote de la cible
            client_a.send_position(10.5, 79.0, 8.5)
            time.sleep(0.5)
            target = (8, 80, 8)
            changes_before = len(client_b.block_changes)
            placed = wait_with_retries(
                client_b,
                # Clic sur le dessus (face=1) de (8,79,8), pierre id=1.
                action=lambda: client_a.place_block((8, 79, 8), face=1, item_id=1),
                predicate=lambda c: any(
                    position == target and state == (1 << 4)
                    for position, state in c.block_changes[changes_before:]),
                total_timeout=10.0)
            step("bloc : pose pierre en (8,80,8), B recoit Block Change 0x23 etat 16",
                 placed,
                 f"changements vus par B="
                 f"{[(p, s) for p, s in client_b.block_changes[changes_before:] if p == target]}")

            changes_before = len(client_b.block_changes)
            broken = wait_with_retries(
                client_b,
                action=lambda: client_a.dig_block(target, face=1, status=0),
                predicate=lambda c: any(
                    position == target and state == 0
                    for position, state in c.block_changes[changes_before:]),
                total_timeout=10.0)
            step("bloc : casse en (8,80,8), B recoit Block Change 0x23 etat 0",
                 broken,
                 f"changements vus par B="
                 f"{[(p, s) for p, s in client_b.block_changes[changes_before:] if p == target]}")
        else:
            step("bloc : pose pierre en (8,80,8), B recoit Block Change 0x23 etat 16",
                 False, "saute : A ou B absent")
            step("bloc : casse en (8,80,8), B recoit Block Change 0x23 etat 0",
                 False, "saute : A ou B absent")

        # --- 8. Redstone basique : levier -> fil -> lampe ---
        if both:
            lever_pos, wire_pos, lamp_pos = (10, 80, 8), (11, 80, 8), (12, 80, 8)
            lit_state = 124 << 4
            unlit_state = 123 << 4
            changes_before = len(client_b.block_changes)

            def place_and_ack(clicked, item_id, target, expected_ids):
                """Pose un bloc et attend son Block Change chez B (best effort :
                l'etape est jugee sur l'etat final de la lampe).
                v23 pose serveur-autoritaire: tenir l'item pour de vrai
                (levier hotbar 5, fil hotbar 4, lampe via creatif)."""
                import struct as _struct
                def _action():
                    if item_id == 69:
                        client_a.conn.send_packet(
                            0x09, _struct.pack(">h", 5))
                    elif item_id == 55:
                        client_a.conn.send_packet(
                            0x09, _struct.pack(">h", 4))
                    elif item_id == 124:
                        client_a.conn.send_packet(
                            0x10, _struct.pack(">h", 36)
                            + _struct.pack(">hBhB", 124, 64, 0, 0))
                        client_a.conn.send_packet(
                            0x09, _struct.pack(">h", 0))
                    time.sleep(0.2)
                    client_a.place_block(clicked, face=1,
                                         item_id=item_id)
                before = len(client_b.block_changes)
                acked = wait_with_retries(
                    client_b,
                    action=_action,
                    predicate=lambda c: any(
                        position == target and (state >> 4) in expected_ids
                        for position, state in c.block_changes[before:]),
                    total_timeout=7.0, retry_interval=3.5)
                print(f"    pose item {item_id} en {target} : "
                      f"ack B={'oui' if acked else 'non'} "
                      f"etat connu={client_b.block_state.get(target)}",
                      flush=True)
                return acked

            # Levier et fil exigent un support (vanilla) : deux pierres.
            client_a.send_chat("/setblock 10 79 8 1")
            client_a.send_chat("/setblock 11 79 8 1")
            time.sleep(0.5)
            place_and_ack((10, 79, 8), 69, lever_pos, {69})       # levier
            place_and_ack((11, 79, 8), 55, wire_pos, {55})        # fil
            place_and_ack((12, 79, 8), 124, lamp_pos, {123, 124})  # lampe
            # Un levier pose est eteint (vanilla) : clic droit pour l'actionner.
            client_a.place_block(lever_pos, face=1, item_id=124)

            # Timeout genereux : la lampe doit finir allumee et le rester
            # (on laisse 1,5 s de stabilisation apres son dernier changement,
            # pour ne pas valider un simple echo de pose suivi d'une extinction).
            deadline = time.monotonic() + min(15.0, remaining())
            lit = False
            while time.monotonic() < deadline:
                history = [(p, s) for p, s in
                           client_b.block_changes[changes_before:] if p == lamp_pos]
                if client_b.block_state.get(lamp_pos) == lit_state:
                    if client_b.wait_until(
                            lambda c: c.block_state.get(lamp_pos) != lit_state,
                            timeout=1.5):
                        continue  # elle s'est eteinte : on continue d'attendre
                    lit = True
                    break
                client_b.wait_until(
                    lambda c: c.block_state.get(lamp_pos) == lit_state,
                    timeout=min(2.0, max(0.0, deadline - time.monotonic())))
            history = [(p, s) for p, s in
                       client_b.block_changes[changes_before:]
                       if p in (lever_pos, wire_pos, lamp_pos)]
            step("redstone : levier 69 + fil 55 -> lampe allumee (etat 124<<4)",
                 lit,
                 f"historique levier/fil/lampe={history}, etats finaux "
                 f"levier={client_b.block_state.get(lever_pos)} "
                 f"fil={client_b.block_state.get(wire_pos)} "
                 f"lampe={client_b.block_state.get(lamp_pos)} "
                 f"(allumee={lit_state}, eteinte={unlit_state})")
        else:
            step("redstone : levier 69 + fil 55 -> lampe allumee (etat 124<<4)",
                 False, "saute : A ou B absent")

        # --- 9. Stress leger ---
        try:
            ok, detail = test_stress(10)
        except Exception as exc:
            ok, detail = False, repr(exc)
        step("stress : 10 clients statut paralleles", ok, detail)

    finally:
        for client in (client_a, client_b):
            if client is not None:
                client.close()

    passed = sum(1 for _name, ok, _detail in RESULTS if ok)
    print(f"\n{passed}/{len(RESULTS)} etapes PASS")
    if passed == len(RESULTS):
        print("TOUS LES TESTS PASSENT")
        return 0
    print("ECHECS :", ", ".join(name for name, ok, _d in RESULTS if not ok))
    return 1


if __name__ == "__main__":
    sys.exit(main())
