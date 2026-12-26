#!/usr/bin/env python3
"""RattleCraft v19-A: lumiere ponctuelle + village/portes (faux client 1.8.9).

A lancer APRES integration de v19-parts/light-village.txt, sur un
serveur FRAIS dedie (jamais le serveur partage) :
    python3 test_v19_light.py <port>
Validation hors-ligne du parseur chunk (aucun serveur) :
    python3 test_v19_light.py --selftest

Couvre :
  - blocklight torche 14 -> 13/11 en Manhattan, sky 0 en boite fermee,
    sky 15 dehors (payload Chunk Data 0x21 relu apres relogin) ;
  - glowstone 15, torche redstone 7 (emissions exactes) ;
  - pose porte bois 324 -> 64 bas (meta 0..7) + haut (meta 8/9),
    toggle main bas et haut (bit 4) + son random.door_* ;
  - porte epicea 427 -> 193 ; porte fer 330 -> 71, pas de toggle main,
    ouverture redstone (bloc 152 adjacent) ;
  - casse du bas en creatif -> les 2 moities a 0 ;
  - village : 6 portes valides (toit d'un cote) + 2 villageois
    nourris au pain au sol (3 pains chacun = 12 pts) -> bebe
    (Spawn Mob 0x0F type 120, metadata age < 0) sous ~40 s.
    Cap vanilla : pop 2 < 35% de 6 portes = 2.1, donc 1 bebe max.
"""
import os
import struct
import sys
import time

SELFTEST = "--selftest" in sys.argv
if SELFTEST:
    sys.argv = [sys.argv[0]]  # test_v4 lit le port dans argv[1]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t


# ---------------------------------------------------------------- chunk 0x21
def parse_chunk(payload):
    """Retourne (cx, cz, sections, data) ou None. Format serveur v18 :
    cx i32, cz i32, groundUp u8, bitmask u16, varint taille, data =
    blocs (sections*4096 u16 LE), blocklight nibbles, skylight nibbles
    (Overworld seulement apres v19), biomes 256."""
    if len(payload) < 12:
        return None
    cx, cz = struct.unpack(">ii", payload[:8])
    bitmask = struct.unpack(">H", payload[9:11])[0]
    if bitmask == 0:
        return None
    dlen, pos = t.decode_varint(payload, 11)
    data = payload[pos:pos + dlen]
    sections = bin(bitmask).count("1")
    if len(data) < sections * (8192 + 2048):
        return None
    return cx, cz, sections, data


def chunk_cell(chunk, x, y, z):
    """(block_state, block_light, sky_light) pour un bloc du monde.
    sky_light vaut -1 si le tableau est absent (Nether/End)."""
    cx, cz, sections, data = chunk
    lx, lz = x - cx * 16, z - cz * 16
    if not (0 <= lx < 16 and 0 <= lz < 16 and 0 <= y < sections * 16):
        return None
    section, ly = y // 16, y % 16
    idx = ly * 256 + lz * 16 + lx
    state = struct.unpack_from("<H", data, section * 8192 + idx * 2)[0]

    def nibble(base):
        byte = data[base + section * 2048 + idx // 2]
        return (byte & 0x0F) if idx % 2 == 0 else (byte >> 4)

    blk = nibble(sections * 8192)
    sky_base = sections * 8192 + sections * 2048
    sky = nibble(sky_base) if len(data) >= sky_base + sections * 2048 + 256 else -1
    return state, blk, sky


def latest_chunk(client, cx, cz):
    found = None
    for pid, pl in client.events:
        if pid == 0x21:
            parsed = parse_chunk(pl)
            if parsed and parsed[0] == cx and parsed[1] == cz:
                found = parsed
    return found


def block_changes(client, mark):
    """[(x,y,z,state)] depuis les Block Change 0x23 recus apres mark."""
    out = []
    for pid, pl in client.events_since(mark):
        if pid == 0x23 and len(pl) >= 9:
            packed = struct.unpack(">q", pl[:8])[0]
            x, y, z = t.decode_position(packed)
            state, _ = t.decode_varint(pl, 8)
            out.append((x, y, z, state))
    return out


def sounds(client, mark):
    return [pl for pid, pl in client.events_since(mark) if pid == 0x29]


def setblock(client, x, y, z, block, meta=None):
    cmd = f"/setblock {x} {y} {z} {block}"
    if meta is not None:
        cmd += f" {meta}"
    client.send_chat(cmd)


def build_box(client, cx, cy, cz, half=3, height=4):
    """Boite pierre fermee, interieur vide, centre (cx,cy,cz) au sol+1."""
    for dx in range(-half, half + 1):
        for dz in range(-half, half + 1):
            setblock(client, cx + dx, cy - 1, cz + dz, 1)          # sol
            setblock(client, cx + dx, cy + height, cz + dz, 1)     # toit
            for dy in range(height):
                wall = abs(dx) == half or abs(dz) == half
                setblock(client, cx + dx, cy + dy, cz + dz, 1 if wall else 0)
    time.sleep(4.0)


def relogin_chunk(name, cx, cz):
    """Nouveau client : relit le chunk frais (cache versionne par edits)."""
    c = t.Client(name).login()
    c.wait_until(lambda cl: (cx, cz) in cl.chunks, 10.0)
    time.sleep(0.5)
    chunk = latest_chunk(c, cx, cz)
    c.close()
    return chunk


def selftest():
    # Chunk synthetique 1 section : torche 50 meta5 en (8,1,8),
    # blocklight 14, sky 0 ; nibble pair/impair verifies.
    sections = 1
    data = bytearray(sections * 8192 + sections * 4096 + 256)
    idx = 1 * 256 + 8 * 16 + 8
    struct.pack_into("<H", data, idx * 2, (50 << 4) | 5)
    blk_base = sections * 8192
    data[blk_base + idx // 2] |= 14 if idx % 2 == 0 else 14 << 4
    payload = struct.pack(">ii", 0, 0) + b"\x01" + struct.pack(">H", 1)
    payload += t.encode_varint(len(data)) + bytes(data)
    chunk = parse_chunk(payload)
    assert chunk is not None
    state, blk, sky = chunk_cell(chunk, 8, 1, 8)
    assert (state >> 4, state & 15, blk, sky) == (50, 5, 14, 0), (state, blk, sky)
    assert chunk_cell(chunk, 0, 0, 0) == (0, 0, 0)
    assert chunk_cell(chunk, 99, 0, 0) is None
    print("selftest parseur chunk OK")
    return 0


def main():
    if SELFTEST:
        return selftest()
    a = t.Client("AliceV19").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look and c.eid, 12.0)
    t.step("login v19", ok, f"{a.position_look}")
    if not ok:
        return 1
    px, py, pz = a.position_look
    a.send_chat("/op AliceV19")
    a.send_chat("/gamemode 1")
    a.send_chat("/time set 1000")
    time.sleep(0.5)

    # ---- Lumiere ponctuelle dans une boite fermee (chunk du spawn) ----
    cx = int(px) // 16 * 16 + 8
    cz = int(pz) // 16 * 16 + 8
    cy = int(py) + 1
    build_box(a, cx, cy, cz)
    setblock(a, cx, cy, cz, 50, 5)  # torche debout, emission 14
    time.sleep(2.0)
    chunk = relogin_chunk("BobV19", cx // 16, cz // 16)
    t.step("chunk relu apres relogin", chunk is not None)
    if chunk:
        cell = chunk_cell(chunk, cx, cy, cz)
        t.step("torche blocklight 14", cell and cell[1] == 14, f"{cell}")
        cell = chunk_cell(chunk, cx + 1, cy, cz)
        t.step("torche +1 bloc = 13", cell and cell[1] == 13, f"{cell}")
        cell = chunk_cell(chunk, cx + 2, cy + 1, cz)
        t.step("torche Manhattan 3 = 11", cell and cell[1] == 11, f"{cell}")
        cell = chunk_cell(chunk, cx - 2, cy, cz - 2)
        t.step("interieur boite sky 0", cell and cell[2] == 0, f"{cell}")
        cell = chunk_cell(chunk, cx, cy + 6, cz)
        t.step("dessus du toit sky 15", cell and cell[2] == 15, f"{cell}")
    # Emissions exactes : glowstone 15 puis torche redstone 7.
    for block, meta, want, label in ((89, None, 15, "glowstone 15"),
                                     (76, 5, 7, "torche redstone 7")):
        setblock(a, cx, cy, cz, block, meta)
        time.sleep(0.4)
        chunk = relogin_chunk("CarolV19", cx // 16, cz // 16)
        cell = chunk_cell(chunk, cx, cy, cz) if chunk else None
        t.step(f"emission {label}", cell and cell[1] == want, f"{cell}")
    setblock(a, cx, cy, cz, 0)

    # ---- Portes : pose / toggle / fer / casse ----
    dx, dy, dz = cx + 5, cy, cz + 5
    for ox in (0, 2, 4):  # 3 emplacements : bois, epicea, fer
        setblock(a, dx + ox, dy - 1, dz, 1)
        setblock(a, dx + ox, dy, dz, 0)
        setblock(a, dx + ox, dy + 1, dz, 0)
    time.sleep(0.4)
    a.send_position(dx + 0.5, dy, dz + 2.5)

    def place_door(item, ox):
        t.creative_set(a, 36, item, 1)
        a.conn.send_packet(0x09, struct.pack(">h", 0))
        time.sleep(0.2)
        mark = a.snapshot()
        a.place_block((dx + ox, dy - 1, dz), 1, item)
        changes = {}
        deadline = time.time() + 8    # a loaded machine answers late
        while time.time() < deadline:
            time.sleep(0.2)
            changes = {(x, y, z): s for x, y, z, s in block_changes(a, mark)}
            if (dx + ox, dy, dz) in changes and (dx + ox, dy + 1, dz) in changes:
                break
        return changes

    changes = place_door(324, 0)
    lo = changes.get((dx, dy, dz), 0)
    hi = changes.get((dx, dy + 1, dz), 0)
    t.step("porte bois posee 2 moities",
           lo >> 4 == 64 and lo & 15 <= 7 and hi >> 4 == 64 and hi & 15 in (8, 9),
           f"bas={lo} haut={hi}")
    # Toggle main sur le bas, puis sur le haut.
    for target_y, want_open, label in ((dy, True, "ouvre (bas)"),
                                       (dy + 1, False, "ferme (haut)")):
        mark = a.snapshot()
        a.place_block((dx, target_y, dz), 3, -1)
        time.sleep(1.5)
        ch = {(x, y, z): s for x, y, z, s in block_changes(a, mark)}
        state = ch.get((dx, dy, dz), 0)
        t.step(f"porte bois toggle main {label}",
               state >> 4 == 64 and bool(state & 4) == want_open,
               f"etat={state}")
        t.step(f"son random.door_* {label}",
               any(b"random.door_" in s for s in sounds(a, mark)))
    changes = place_door(427, 2)
    lo = changes.get((dx + 2, dy, dz), 0)
    hi = changes.get((dx + 2, dy + 1, dz), 0)
    t.step("porte epicea 427 -> 193",
           lo >> 4 == 193 and hi >> 4 == 193 and hi & 15 in (8, 9),
           f"bas={lo} haut={hi}")
    changes = place_door(330, 4)
    lo = changes.get((dx + 4, dy, dz), 0)
    t.step("porte fer 330 -> 71", lo >> 4 == 71, f"bas={lo}")
    mark = a.snapshot()
    a.place_block((dx + 4, dy, dz), 3, -1)
    time.sleep(0.6)
    ch = {(x, y, z): s for x, y, z, s in block_changes(a, mark)}
    t.step("porte fer : pas de toggle main",
           not (ch.get((dx + 4, dy, dz), 0) & 4), f"{ch}")
    mark = a.snapshot()
    setblock(a, dx + 5, dy, dz, 152)  # bloc de redstone adjacent
    deadline = time.time() + 8
    ch = {}
    while time.time() < deadline and not ch.get((dx + 4, dy, dz), 0) & 4:
        time.sleep(0.2)
        ch = {(x, y, z): s for x, y, z, s in block_changes(a, mark)}
    t.step("porte fer : ouverture redstone",
           ch.get((dx + 4, dy, dz), 0) >> 4 == 71
           and bool(ch.get((dx + 4, dy, dz), 0) & 4), f"{ch}")
    setblock(a, dx + 5, dy, dz, 0)
    # Casse du bas (creatif, dig status 0) : les 2 moities partent.
    mark = a.snapshot()
    a.conn.send_packet(0x07, b"\x00" + t.encode_position(dx, dy, dz) + b"\x01")
    time.sleep(1.5)
    ch = {(x, y, z): s for x, y, z, s in block_changes(a, mark)}
    t.step("casse porte : 2 moities a 0",
           ch.get((dx, dy, dz), -1) == 0 and ch.get((dx, dy + 1, dz), -1) == 0,
           f"{ch}")

    # ---- Village : 6 portes valides + nourriture -> bebe ----
    # Portes facing nord (meta 3) en ligne, toit pierre cote sud
    # (interieur sky 0), cote nord a ciel ouvert (sky 15).
    vx, vy, vz = cx - 6, cy, cz + 10
    for i in range(6):
        x = vx + i * 2
        setblock(a, x, vy - 1, vz, 1)
        setblock(a, x, vy, vz, 64, 3)
        setblock(a, x, vy + 1, vz, 64, 8)
        for dz2 in (1, 2, 3, 4, 5):  # toit interieur cote sud
            setblock(a, x, vy + 2, vz + dz2, 1)
            setblock(a, x, vy, vz + dz2, 0)
            setblock(a, x, vy + 1, vz + dz2, 0)
    time.sleep(4.0)
    a.send_chat("/kill @e")
    time.sleep(0.4)
    start = a.snapshot()
    a.send_chat(f"/summon Villager {vx + 2} {vy} {vz + 2}")
    a.send_chat(f"/summon Villager {vx + 4} {vy} {vz + 2}")
    time.sleep(0.6)
    t.creative_set(a, 36, 297, 64)  # pain
    a.conn.send_packet(0x09, struct.pack(">h", 0))
    time.sleep(0.2)
    mark = a.snapshot()

    def villagers():
        """eid -> derniere position connue (Spawn Mob puis teleportations)."""
        where = {}
        for pid, pl in a.events_since(start):
            if pid not in (0x0F, 0x18):
                continue
            eid, pos = t.decode_varint(pl, 0)
            if pid == 0x0F:
                if pl[pos] != 120:
                    continue
                pos += 1
            elif eid not in where:
                continue
            where[eid] = tuple(v / 32 for v in struct.unpack_from(">iii", pl, pos))
        return where

    # Les villageois se promenent et ne partagent que le pain a 8 blocs : on le
    # jette a leurs pieds, a tour de role. Scan village toutes les 200 ticks.
    deadline = time.monotonic() + 40.0
    baby = False
    turn = 0
    while time.monotonic() < deadline and not baby:
        parents = sorted(villagers().items())[:2]
        if parents and turn < 16:  # 3 pains par villageois suffisent, marge 8
            x, y, z = parents[turn % len(parents)][1]
            a.send_chat(f"/tp AliceV19 {x:.2f} {y:.2f} {z:.2f}")
            time.sleep(0.2)
            # Dig status 4 = jeter 1 item (handler 0x07 existant).
            a.conn.send_packet(0x07, b"\x04" + t.encode_position(0, 0, 0) + b"\x00")
            turn += 1
        time.sleep(0.3)
        for pid, pl in a.events_since(mark):
            if pid == 0x0F and len(pl) > 2:
                _eid, pos = t.decode_varint(pl, 0)
                if pos < len(pl) and pl[pos] == 120:
                    baby = True
    t.step("village 6 portes + pain -> bebe villageois", baby)

    a.close()
    passed = sum(1 for _, ok, _ in t.RESULTS if ok)
    print(f"\n{passed}/{len(t.RESULTS)} PASS")
    return 0 if passed == len(t.RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
