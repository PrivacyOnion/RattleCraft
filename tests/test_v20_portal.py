#!/usr/bin/env python3
"""Rattlestone v20-A : liaison portails + boussole/horloge + grottes
Nether (faux client Minecraft 1.8.9, protocole 47).

A lancer APRES integration de v20-parts/portal-nether.txt, sur un
serveur FRAIS dedie (etat vierge, jamais le serveur partage) :
    python3 test_v20_portal.py <port>          # port != 25566
Validation hors-ligne des parseurs (aucun serveur) :
    python3 test_v20_portal.py --selftest
Observation d'un puits du desert a des coordonnees connues
(1/1000 chunk desert : introuvable sans balayage prealable) :
    python3 test_v20_portal.py <port> --well <x> <z>

Couvre :
  - Spawn Position 0x05 au login, /setworldspawn -> nouveau 0x05
    diffuse (cible boussole), restauration du spawn d'origine ;
  - portail Overworld (801,70,800) sans jumeau : voyage /8,
    Respawn 0x07 dimension -1, cadre 4x5 cree a <=16 blocs de
    (100,70,100) relu dans les chunks 0x21 (90 meta 1/2 + obsidienne) ;
  - grottes du Nether : poches d'air dans le solide des chunks
    Nether recus (0 avant v20 : sol/plafond pleins) ;
  - boussole 345 / horloge 347 dans le Nether : lecture serveur
    "does not work", aucune heure/coordonnee exacte ; le spin reel de
    l'aiguille est cote client vanilla (dim -1 dans Respawn =
    precondition verifiee ici, rendu non observable en faux client) ;
  - retour par le cadre cree : recherche Overworld rayon 128,
    arrivee sur le portail d'origine (pas de nouveau cadre) ;
  - liaison a un portail preexistant decale : jumeau plante a
    (308,66,300) + leurre a (290,70,300), portail Overworld
    (2401,70,2400) -> destination (300,70,300) : arrivee sur le
    plus proche des deux, pas de creation au point theorique.
"""
import os
import struct
import sys
import time

SELFTEST = "--selftest" in sys.argv
WELL = None
if "--well" in sys.argv:
    i = sys.argv.index("--well")
    WELL = (int(sys.argv[i + 1]), int(sys.argv[i + 2]))
    sys.argv = sys.argv[:i]

if SELFTEST:
    sys.argv = [sys.argv[0], "1"]  # test_v4 lit le port dans argv[1]
elif len(sys.argv) < 2 or not sys.argv[1].isdigit():
    print("usage: python3 test_v20_portal.py <port> [--well x z]")
    print("       python3 test_v20_portal.py --selftest")
    sys.exit(2)
elif int(sys.argv[1]) == 25566:
    print("refus: 25566 = serveur partage, utiliser un port dedie")
    sys.exit(2)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t


# ---------------------------------------------------------------- parseurs
def respawns(client, mark):
    """[(dim, gamemode)] des Respawn 0x07 recus apres mark."""
    out = []
    for pid, pl in client.events_since(mark):
        if pid == 0x07 and len(pl) >= 6:
            out.append((struct.unpack(">i", pl[:4])[0], pl[5]))
    return out


def positions(client, mark):
    """[(x,y,z)] des Player Position And Look 0x08 apres mark."""
    return [struct.unpack(">ddd", pl[:24])
            for pid, pl in client.events_since(mark)
            if pid == 0x08 and len(pl) >= 24]


def spawn_positions(client, mark=0):
    """[(x,y,z)] des Spawn Position 0x05 apres mark."""
    out = []
    for pid, pl in client.events_since(mark):
        if pid == 0x05 and len(pl) >= 8:
            out.append(t.decode_position(struct.unpack(">q", pl[:8])[0]))
    return out


def time_updates(client, mark=0):
    """[(age, heure_du_jour)] des Time Update 0x03 apres mark."""
    return [struct.unpack(">qq", pl[:16])
            for pid, pl in client.events_since(mark)
            if pid == 0x03 and len(pl) >= 16]


def chats(client, mark):
    out = []
    for pid, pl in client.events_since(mark):
        if pid == 0x02:
            raw, _ = t.parse_string(pl, 0)
            out.append(t.chat_text(raw))
    return out


def parse_chunk(payload):
    """(cx, cz, sections, data) ou None. Format 1.8.9 du serveur :
    cx,cz i32, groundUp u8, bitmask u16, varint taille, blocs
    (sections*4096 u16 LE), blocklight, skylight (Overworld), biomes."""
    if len(payload) < 12:
        return None
    cx, cz = struct.unpack(">ii", payload[:8])
    bitmask = struct.unpack(">H", payload[9:11])[0]
    if bitmask == 0:
        return None
    dlen, pos = t.decode_varint(payload, 11)
    data = payload[pos:pos + dlen]
    sections = bin(bitmask).count("1")
    if len(data) < sections * 8192:
        return None
    return cx, cz, sections, data


def chunk_cell(chunk, x, y, z):
    """State (id<<4|meta) en (x,y,z) ou None hors chunk."""
    cx, cz, sections, data = chunk
    lx, lz = x - cx * 16, z - cz * 16
    if not (0 <= lx < 16 and 0 <= lz < 16 and 0 <= y < sections * 16):
        return None
    section, ly = y // 16, y % 16
    idx = ly * 256 + lz * 16 + lx
    return struct.unpack_from("<H", data, section * 8192 + idx * 2)[0]


def latest_chunks(client, mark=0):
    """Dernier payload 0x21 par (cx,cz) depuis mark."""
    out = {}
    for pid, pl in client.events_since(mark):
        if pid == 0x21:
            parsed = parse_chunk(pl)
            if parsed:
                out[(parsed[0], parsed[1])] = parsed
    return out


def scan_blocks(chunks, want_id):
    """[(x,y,z,state)] de tous les blocs want_id des chunks donnes."""
    out = []
    for (cx, cz), chunk in chunks.items():
        sections = chunk[2]
        for y in range(sections * 16):
            for lz in range(16):
                for lx in range(16):
                    x, z = cx * 16 + lx, cz * 16 + lz
                    state = chunk_cell(chunk, x, y, z)
                    if state is not None and state >> 4 == want_id:
                        out.append((x, y, z, state))
    return out


def cave_air_cells(chunks):
    """Cellules d'air enclavees dans le solide (grotte) : air avec
    bloc solide au-dessus ET en dessous, y 6..30 ou 95..120
    (sol/plafond du Nether, hors cavite centrale ouverte)."""
    solid = lambda s: s is not None and (s >> 4) not in (0, 8, 9, 10, 11)
    n = 0
    for (cx, cz), chunk in chunks.items():
        for y in list(range(6, 31)) + list(range(95, 121)):
            for lz in range(16):
                for lx in range(16):
                    x, z = cx * 16 + lx, cz * 16 + lz
                    if chunk_cell(chunk, x, y, z) == 0 \
                            and solid(chunk_cell(chunk, x, y + 1, z)) \
                            and solid(chunk_cell(chunk, x, y - 1, z)):
                        n += 1
    return n


# ---------------------------------------------------------------- actions
def setblock(client, x, y, z, block, meta=0):
    client.send_chat(f"/setblock {x} {y} {z} {block} {meta}")


def build_portal(client, ix, iy, iz, axis=0):
    """Cadre 4x5 complet + interieur 2x3, bas-gauche interieur
    (ix,iy,iz). axis 0 = plan X, 1 = plan Z."""
    meta = 1 if axis == 0 else 2
    for a in range(-1, 3):
        for dy in range(-1, 4):
            x, z = (ix + a, iz) if axis == 0 else (ix, iz + a)
            border = a in (-1, 2) or dy in (-1, 3)
            setblock(client, x, iy + dy, z,
                     49 if border else 90, 0 if border else meta)
    time.sleep(1.0)


def enter_portal(client, x, y, z, want_dim, timeout=25.0):
    """Envoie la position dans le portail jusqu'au Respawn vise.
    Retourne (dim, arrivee) ou (None, None). Le cooldown v20
    (10 paquets de mouvement) est absorbe par la repetition."""
    mark = client.snapshot()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        client.send_position(x, y, z)
        time.sleep(0.15)
        for dim, _gm in respawns(client, mark):
            if dim == want_dim:
                # Respawn precede les chunks + Position 0x08 dans
                # send_dimension : attendre la position, pas un delai.
                client.wait_until(lambda c: bool(positions(c, mark)),
                                  15.0)
                time.sleep(1.0)  # fin de streaming des chunks
                pos = positions(client, mark)
                return dim, (pos[-1] if pos else None)
    return None, None


def read_item(client, item):
    """Clic droit dans l'air avec l'item en main -> chats recus."""
    t.creative_set(client, 36, item, 1)
    client.conn.send_packet(0x09, struct.pack(">h", 0))
    time.sleep(0.3)
    mark = client.snapshot()
    client.place_block((0, 0, 0), 255, item)
    client.wait_until(lambda c: len(chats(c, mark)) > 0, 3.0)
    return chats(client, mark)


def selftest():
    # Chunk synthetique 1 section : portail 90 meta 1 en (8,1,8).
    sections = 1
    data = bytearray(sections * 8192 + sections * 4096 + 256)
    idx = 1 * 256 + 8 * 16 + 8
    struct.pack_into("<H", data, idx * 2, (90 << 4) | 1)
    payload = struct.pack(">ii", 0, 0) + b"\x01" + struct.pack(">H", 1)
    payload += t.encode_varint(len(data)) + bytes(data)
    chunk = parse_chunk(payload)
    assert chunk is not None
    assert chunk_cell(chunk, 8, 1, 8) == (90 << 4) | 1
    assert chunk_cell(chunk, 0, 0, 0) == 0
    assert chunk_cell(chunk, 99, 0, 0) is None
    assert scan_blocks({(0, 0): chunk}, 90) == [(8, 1, 8, (90 << 4) | 1)]
    # Mathematique de liaison 1.8.9 (miroir du module, sanity).
    assert (801.5 / 8, 800.5 / 8) == (100.1875, 100.0625)
    assert abs((308 - 300) ** 2 + (66 - 70) ** 2) < \
        abs((290 - 300) ** 2 + (70 - 70) ** 2)  # plante < leurre
    # Parseurs paquets sur payloads synthetiques.
    class Fake:
        events = [(0x07, struct.pack(">i", -1) + bytes([1, 1])),
                  (0x05, t.encode_position(8, 65, 8)),
                  (0x03, struct.pack(">qq", 24000, -1000))]
        def events_since(self, mark):
            return self.events[mark:]
    fake = Fake()
    assert respawns(fake, 0) == [(-1, 1)]
    assert spawn_positions(fake) == [(8, 65, 8)]
    assert time_updates(fake) == [(24000, -1000)]
    print("selftest parseurs + liaison OK")
    return 0


def well_mode(client, x, z):
    client.send_position(x + 0.5, 90.0, z + 0.5)
    time.sleep(2.0)
    chunks = latest_chunks(client)
    found = []
    for (wx, wy, wz, _s) in scan_blocks(chunks, 9):
        def cell(dx, dy, dz):
            ch = chunks.get(((wx + dx) // 16, (wz + dz) // 16))
            return chunk_cell(ch, wx + dx, wy + dy, wz + dz) if ch else None
        cross = all((cell(dx, 0, dz) or 0) >> 4 == 9
                    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        ring = (cell(2, 0, 0) or 0) == ((44 << 4) | 1)
        pillars = all((cell(dx, 1, dz) or 0) >> 4 == 24
                      for dx, dz in ((1, 1), (1, -1), (-1, 1), (-1, -1)))
        if cross and ring and pillars:
            found.append((wx, wy, wz))
    t.step("puits du desert observe", bool(found), f"{found[:3]}")
    return 0 if found else 1


def main():
    if SELFTEST:
        return selftest()
    a = t.Client("AliceV20").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look
                      and c.eid, 12.0)
    t.step("login v20", ok, f"{a.position_look}")
    if not ok:
        return 1
    a.send_chat("/op AliceV20")
    a.send_chat("/gamemode 1")
    time.sleep(0.5)
    if WELL:
        rc = well_mode(a, *WELL)
        a.close()
        return rc

    # ---- Spawn monde / boussole Overworld ----
    spawns = spawn_positions(a)
    t.step("Spawn Position 0x05 au login", bool(spawns), f"{spawns}")
    home = spawns[-1] if spawns else (8, 65, 8)
    times = time_updates(a)
    t.step("Time Update 0x03 sane",
           bool(times) and all(-24000 < tod < 24000
                               for _age, tod in times),
           f"{times[-1] if times else None}")
    mark = a.snapshot()
    a.send_chat("/setworldspawn 100 70 100")
    got = a.wait_until(lambda c: (100, 70, 100) in spawn_positions(c, mark),
                       4.0)
    t.step("/setworldspawn diffuse 0x05 (100,70,100)", got,
           f"{spawn_positions(a, mark)}")
    msgs = read_item(a, 345)
    t.step("boussole Overworld vise le nouveau spawn",
           any("100,100" in m for m in msgs), f"{msgs}")
    a.send_chat(f"/setworldspawn {home[0]} {home[1]} {home[2]}")
    time.sleep(0.5)

    # ---- Voyage 1 : creation du jumeau Nether ----
    build_portal(a, 801, 70, 800, axis=0)
    a.send_position(801.5, 70.0, 804.5)
    time.sleep(0.5)
    mark = a.snapshot()
    dim, arrival = enter_portal(a, 801.5, 70.0, 800.5, want_dim=-1)
    t.step("voyage OW->Nether Respawn dim -1", dim == -1,
           f"arrivee={arrival}")
    if arrival is None:
        return 1
    ax, ay, az = arrival
    t.step("arrivee a <=17 blocs de la destination (100,70,100)",
           abs(ax - 100) <= 17 and abs(az - 100) <= 17 and 3 <= ay <= 121,
           f"arrivee=({ax:.1f},{ay:.1f},{az:.1f})")
    stray = [s for s in spawn_positions(a, mark) if s != home]
    t.step("aucun Spawn Position Nether (boussole reste OW)",
           not stray, f"{stray}")
    chunks = latest_chunks(a, mark)
    portals = scan_blocks(chunks, 90)
    obsidian = scan_blocks(chunks, 49)
    t.step("cadre cree relu dans les chunks (90 meta 1/2)",
           len(portals) >= 6
           and all(s & 15 in (1, 2) for _x, _y, _z, s in portals),
           f"90={portals[:8]}")
    t.step("obsidienne du cadre cree presente",
           len(obsidian) >= 14, f"{len(obsidian)} blocs")
    caves = cave_air_cells(chunks)
    t.step("grottes du Nether (air enclave dans le solide)",
           caves > 0, f"{caves} cellules sur {len(chunks)} chunks")

    # ---- Boussole / horloge dans le Nether ----
    for _ in range(3):
        a.send_position(ax, ay, az + 4.0)
        time.sleep(0.15)
    msgs = read_item(a, 345)
    t.step("boussole dereglee dans le Nether",
           any("does not work" in m for m in msgs)
           and not any("spawn" in m for m in msgs), f"{msgs}")
    msgs = read_item(a, 347)
    t.step("horloge dereglee dans le Nether (pas d'heure exacte)",
           any("does not work" in m for m in msgs)
           and not any(m.startswith("Time:") for m in msgs), f"{msgs}")

    # ---- Retour : recherche Overworld, portail d'origine ----
    dim, back = enter_portal(a, ax, ay, az, want_dim=0)
    t.step("retour Nether->OW Respawn dim 0", dim == 0 and back,
           f"arrivee={back}")
    if back:
        t.step("retour sur le portail d'origine (801,70,800)",
               abs(back[0] - 801.5) <= 2.5 and abs(back[2] - 800.5) <= 2.5
               and abs(back[1] - 70) <= 1.5, f"arrivee={back}")

    # ---- Voyage 2 : jumeau preexistant decale, plus proche gagne ----
    a.send_chat("/nether")
    a.wait_until(lambda c: any(d == -1 for d, _g in respawns(c, 0)), 6.0)
    time.sleep(1.0)
    a.send_position(308.5, 66.0, 304.5)
    time.sleep(0.5)
    build_portal(a, 307, 66, 300, axis=0)   # centre (308,66,300.5)
    build_portal(a, 289, 70, 300, axis=0)   # leurre centre (290,70,300.5)
    a.send_chat("/overworld")
    time.sleep(1.0)
    build_portal(a, 2401, 70, 2400, axis=0)
    a.send_position(2401.5, 70.0, 2404.5)
    time.sleep(0.5)
    dim, arrival2 = enter_portal(a, 2401.5, 70.0, 2400.5, want_dim=-1)
    t.step("voyage 2 OW->Nether", dim == -1, f"arrivee={arrival2}")
    if arrival2:
        t.step("liaison au jumeau preexistant le plus proche (308,66,300)",
               abs(arrival2[0] - 308) <= 2.0
               and abs(arrival2[1] - 66) <= 1.5
               and abs(arrival2[2] - 300.5) <= 2.0,
               f"arrivee={arrival2} (theorique 300,70,300)")

    a.close()
    failed = [name for name, ok_, _d in t.RESULTS if not ok_]
    print(f"v20 portail: {len(t.RESULTS) - len(failed)}/"
          f"{len(t.RESULTS)} PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
