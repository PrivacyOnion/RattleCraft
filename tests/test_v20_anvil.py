#!/usr/bin/env python3
"""RattleCraft v20-B : Anvil partiel + generique de fin + capes.

Hors-ligne (defaut, aucun serveur) :
    python3 test_v20_anvil.py --selftest
  Construit un monde synthetique (level.dat gzip, r.0.0.mca zlib,
  playerdata) avec un writer NBT independant, puis le relit avec le
  parseur ci-dessous : aller-retour format exact 1.8.9 (version 19133,
  pas de DataVersion, sections/nibbles, tile entity Chest, entite).

Monde reel exporte par le serveur (apres integration v20-parts) :
    python3 test_v20_anvil.py --world world
  Valide level.dat + toutes les regions + playerdata presents.

Faux client (serveur FRAIS dedie, jamais le serveur partage) :
    python3 test_v20_anvil.py <port> [--world world]
  Login offline, /export-anvil, ack chat attendu, puis validation des
  fichiers si --world donne (cwd du serveur). Generique de fin : /end
  puis position sur la fontaine (0,64,0) ; PASS seulement si 0x2B
  raison 4 recu (dragon deja vaincu requis, sinon SKIP explicite).
  Capes : verifie seulement que le Player List 0x38 recu parse et
  signale si une propriete textures est presente (rendu = vrai client).
"""
import gzip
import json
import os
import struct
import sys
import tempfile
import time
import zlib

RESULTS = []


def step(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


# ---------------------------------------------------------------- NBT
class NbtError(Exception):
    pass


def _read(fmt, data, pos):
    size = struct.calcsize(fmt)
    if pos + size > len(data):
        raise NbtError("NBT tronque")
    return struct.unpack_from(fmt, data, pos)[0], pos + size


def nbt_parse(data, pos=0, depth=0):
    """Racine compound -> dict. Tags 1..12, bornes strictes."""
    if depth > 32 or pos >= len(data):
        raise NbtError("profondeur/pos")
    tag = data[pos]
    pos += 1
    if tag != 10:
        raise NbtError(f"racine tag {tag} != 10")
    name_len, pos = _read(">h", data, pos)
    pos += name_len
    value, pos = _nbt_value(data, pos, 10, depth)
    if pos != len(data):
        raise NbtError(f"octets surnumeraires {len(data) - pos}")
    return value


def _nbt_value(data, pos, tag, depth):
    if depth > 32:
        raise NbtError("profondeur")
    if tag == 1:
        v, pos = _read(">b", data, pos)
        return v, pos
    if tag == 2:
        return _read(">h", data, pos)
    if tag == 3:
        return _read(">i", data, pos)
    if tag == 4:
        return _read(">q", data, pos)
    if tag == 5:
        return _read(">f", data, pos)
    if tag == 6:
        return _read(">d", data, pos)
    if tag == 7:
        n, pos = _read(">i", data, pos)
        if n < 0 or pos + n > len(data):
            raise NbtError("bytearray")
        return data[pos:pos + n], pos + n
    if tag == 8:
        n, pos = _read(">h", data, pos)
        if n < 0 or pos + n > len(data):
            raise NbtError("string")
        return data[pos:pos + n].decode("utf-8", "replace"), pos + n
    if tag == 9:
        if pos >= len(data):
            raise NbtError("list")
        elem = data[pos]
        n, pos = _read(">i", data, pos + 1)
        if n < 0 or n > 1000000 or (n > 0 and not 1 <= elem <= 12):
            raise NbtError("list header")
        out = []
        for _ in range(n):
            v, pos = _nbt_value(data, pos, elem, depth + 1)
            out.append(v)
        return out, pos
    if tag == 10:
        out = {}
        while True:
            if pos >= len(data):
                raise NbtError("compound sans fin")
            t = data[pos]
            pos += 1
            if t == 0:
                return out, pos
            if not 1 <= t <= 12:
                raise NbtError(f"tag {t}")
            n, pos = _read(">h", data, pos)
            if n < 0 or pos + n > len(data):
                raise NbtError("nom")
            name = data[pos:pos + n].decode("utf-8", "replace")
            pos += n
            out[name], pos = _nbt_value(data, pos, t, depth + 1)
    if tag == 11:
        n, pos = _read(">i", data, pos)
        if n < 0 or pos + 4 * n > len(data):
            raise NbtError("intarray")
        return list(struct.unpack_from(f">{n}i", data, pos)), pos + 4 * n
    if tag == 12:
        n, pos = _read(">i", data, pos)
        if n < 0 or pos + 8 * n > len(data):
            raise NbtError("longarray")
        return list(struct.unpack_from(f">{n}q", data, pos)), pos + 8 * n
    raise NbtError(f"tag inconnu {tag}")


# Writer independant (fixture selftest seulement).
def _w_name(tag, name):
    b = name.encode()
    return bytes([tag]) + struct.pack(">h", len(b)) + b


def w_byte(n, v):
    return _w_name(1, n) + struct.pack(">b", v)


def w_short(n, v):
    return _w_name(2, n) + struct.pack(">h", v)


def w_int(n, v):
    return _w_name(3, n) + struct.pack(">i", v)


def w_long(n, v):
    return _w_name(4, n) + struct.pack(">q", v)


def w_float(n, v):
    return _w_name(5, n) + struct.pack(">f", v)


def w_double(n, v):
    return _w_name(6, n) + struct.pack(">d", v)


def w_string(n, v):
    b = v.encode()
    return _w_name(8, n) + struct.pack(">h", len(b)) + b


def w_bytes(n, v):
    return _w_name(7, n) + struct.pack(">i", len(v)) + bytes(v)


def w_ints(n, v):
    return _w_name(11, n) + struct.pack(">i", len(v)) + struct.pack(f">{len(v)}i", *v)


def w_list(n, elem, items):
    return _w_name(9, n) + bytes([elem]) + struct.pack(">i", len(items)) + b"".join(items)


def w_compound(n, body):
    return _w_name(10, n) + body + b"\x00"


def nibbles(values):
    out = bytearray(2048)
    for i, v in enumerate(values):
        if i % 2 == 0:
            out[i // 2] |= v & 15
        else:
            out[i // 2] |= (v & 15) << 4
    return bytes(out)


def nibble_at(arr, i):
    b = arr[i // 2]
    return (b & 15) if i % 2 == 0 else (b >> 4)


# ------------------------------------------------------------- region
def parse_region(path):
    """-> {(cx, cz): Level dict}. Leve NbtError si incoherent."""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) < 8192 or len(data) % 4096 != 0:
        raise NbtError(f"{path}: taille {len(data)} non multiple de 4096")
    base = os.path.basename(path)
    parts = base.split(".")
    if len(parts) != 4 or parts[0] != "r" or parts[3] != "mca":
        raise NbtError(f"nom region {base}")
    rx, rz = int(parts[1]), int(parts[2])
    chunks = {}
    for idx in range(1024):
        off = int.from_bytes(data[idx * 4:idx * 4 + 3], "big")
        sectors = data[idx * 4 + 3]
        if off == 0 and sectors == 0:
            continue
        if off < 2 or sectors == 0 or (off + sectors) * 4096 > len(data):
            raise NbtError(f"chunk idx {idx}: offset/secteurs invalides")
        start = off * 4096
        length = struct.unpack_from(">i", data, start)[0]
        if length < 1 or 4 + length > sectors * 4096:
            raise NbtError(f"chunk idx {idx}: longueur {length}")
        compression = data[start + 4]
        payload = data[start + 5:start + 4 + length]
        if compression == 2:
            nbt = zlib.decompress(payload)
        elif compression == 1:
            nbt = gzip.decompress(payload)
        else:
            raise NbtError(f"compression {compression} non supportee")
        root = nbt_parse(nbt)
        if "DataVersion" in root:
            raise NbtError("DataVersion present (pas 1.8.9)")
        level = root.get("Level")
        if not isinstance(level, dict):
            raise NbtError("Level absent")
        cx, cz = level.get("xPos"), level.get("zPos")
        expect = (rx * 32 + idx % 32, rz * 32 + idx // 32)
        if (cx, cz) != expect:
            raise NbtError(f"xPos/zPos {(cx, cz)} != index {expect}")
        chunks[(cx, cz)] = level
    return chunks


def chunk_block(level, x, y, z):
    """(id, meta) monde -> section/nibbles, ou None si section absente."""
    cx, cz = level["xPos"], level["zPos"]
    lx, lz = x - cx * 16, z - cz * 16
    if not (0 <= lx < 16 and 0 <= lz < 16 and 0 <= y < 256):
        return None
    for section in level.get("Sections", []):
        if section.get("Y") == y // 16:
            i = ((y % 16) * 16 + lz) * 16 + lx
            block_id = section["Blocks"][i]
            if "Add" in section:
                block_id |= nibble_at(section["Add"], i) << 8
            return block_id, nibble_at(section["Data"], i)
    return 0, 0


def validate_chunk(level):
    errs = []
    if level.get("V") != 1:
        errs.append("V != 1")
    if len(level.get("Biomes", b"")) != 256:
        errs.append("Biomes != 256")
    if len(level.get("HeightMap", [])) != 256:
        errs.append("HeightMap != 256")
    seen_y = set()
    for section in level.get("Sections", []):
        y = section.get("Y")
        if y in seen_y or not 0 <= y <= 15:
            errs.append(f"section Y {y}")
        seen_y.add(y)
        if len(section.get("Blocks", b"")) != 4096:
            errs.append("Blocks != 4096")
        for key in ("Data", "BlockLight", "SkyLight"):
            if len(section.get(key, b"")) != 2048:
                errs.append(f"{key} != 2048")
        if "Add" in section and len(section["Add"]) != 2048:
            errs.append("Add != 2048")
    return errs


def validate_world(root):
    """Valide un dossier monde exporte. Retourne (ok, detail)."""
    problems = []
    level_path = os.path.join(root, "level.dat")
    try:
        with open(level_path, "rb") as fh:
            raw = fh.read()
        if raw[:2] != b"\x1f\x8b":
            problems.append("level.dat pas gzip")
        data = nbt_parse(gzip.decompress(raw)).get("Data", {})
        if data.get("version") != 19133:
            problems.append(f"version={data.get('version')} != 19133")
        if "DataVersion" in data:
            problems.append("DataVersion dans level.dat (pas 1.8.9)")
        for key in ("RandomSeed", "SpawnX", "SpawnY", "SpawnZ", "Time",
                    "DayTime", "GameRules"):
            if key not in data:
                problems.append(f"level.dat sans {key}")
    except Exception as exc:  # noqa: BLE001 - rapport, pas crash
        problems.append(f"level.dat: {exc}")
    n_chunks = 0
    for sub in ("region", os.path.join("DIM-1", "region"),
                os.path.join("DIM1", "region")):
        folder = os.path.join(root, sub)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".mca"):
                continue
            try:
                chunks = parse_region(os.path.join(folder, name))
                n_chunks += len(chunks)
                for (cx, cz), level in chunks.items():
                    for err in validate_chunk(level):
                        problems.append(f"{sub}/{name} chunk {(cx, cz)}: {err}")
            except Exception as exc:  # noqa: BLE001
                problems.append(f"{sub}/{name}: {exc}")
    if n_chunks == 0:
        problems.append("aucun chunk dans les regions")
    n_players = 0
    pdir = os.path.join(root, "playerdata")
    if os.path.isdir(pdir):
        for name in sorted(os.listdir(pdir)):
            if not name.endswith(".dat"):
                continue
            try:
                with open(os.path.join(pdir, name), "rb") as fh:
                    player = nbt_parse(gzip.decompress(fh.read()))
                if len(player.get("Pos", [])) != 3:
                    problems.append(f"playerdata/{name}: Pos invalide")
                if "Inventory" not in player or "playerGameType" not in player:
                    problems.append(f"playerdata/{name}: champs manquants")
                n_players += 1
            except Exception as exc:  # noqa: BLE001
                problems.append(f"playerdata/{name}: {exc}")
    detail = f"{n_chunks} chunks, {n_players} playerdata"
    if problems:
        detail += " ; " + " ; ".join(problems[:6])
    return not problems, detail


# ------------------------------------------------------------ fixture
def build_fixture(root):
    os.makedirs(os.path.join(root, "region"))
    os.makedirs(os.path.join(root, "playerdata"))
    blocks = bytearray(4096)
    data = [0] * 4096
    sky = [15] * 4096
    blk = [0] * 4096

    def put(lx, ly, lz, block_id, meta=0, light=0):
        i = (ly * 16 + lz) * 16 + lx
        blocks[i] = block_id
        data[i] = meta
        blk[i] = light

    for lx in range(16):
        for lz in range(16):
            put(lx, 0, lz, 7)          # bedrock y=64 (section 4)
            put(lx, 1, lz, 121)        # end stone
    put(3, 2, 5, 89, 0, 15)            # glowstone (67, x=3, z=5)
    put(4, 2, 5, 54, 2)                # coffre meta 2
    section = (w_byte("Y", 4) + w_bytes("Blocks", blocks)
               + w_bytes("Data", nibbles(data))
               + w_bytes("BlockLight", nibbles(blk))
               + w_bytes("SkyLight", nibbles(sky)) + b"\x00")
    item = (w_byte("Slot", 0) + w_short("id", 264) + w_byte("Count", 3)
            + w_short("Damage", 0) + b"\x00")
    chest = (w_string("id", "Chest") + w_int("x", 4) + w_int("y", 66)
             + w_int("z", 5) + w_list("Items", 10, [item]) + b"\x00")
    zombie = (w_string("id", "Zombie")
              + w_list("Pos", 6, [struct.pack(">d", v)
                                  for v in (8.5, 66.0, 8.5)])
              + w_float("Health", 20.0) + b"\x00")
    level = (w_int("xPos", 0) + w_int("zPos", 0) + w_long("LastUpdate", 6000)
             + w_byte("LightPopulated", 1) + w_byte("TerrainPopulated", 1)
             + w_byte("V", 1) + w_long("InhabitedTime", 0)
             + w_bytes("Biomes", bytes([9] * 256))
             + w_ints("HeightMap", [66] * 256)
             + w_list("Sections", 10, [section])
             + w_list("Entities", 10, [zombie])
             + w_list("TileEntities", 10, [chest]) + b"\x00")
    chunk_nbt = b"\x0a\x00\x00" + w_compound("Level", level[:-1]) + b"\x00"
    comp = zlib.compress(chunk_nbt)
    record = struct.pack(">i", len(comp) + 1) + b"\x02" + comp
    record += b"\x00" * ((-len(record)) % 4096)
    header = bytearray(8192)
    header[0:4] = bytes([0, 0, 2, len(record) // 4096])
    struct.pack_into(">i", header, 4096, 1700000000)
    with open(os.path.join(root, "region", "r.0.0.mca"), "wb") as fh:
        fh.write(header + record)
    rules = w_string("keepInventory", "false") + w_string("randomTickSpeed", "3")
    level_dat = (w_int("version", 19133) + w_byte("initialized", 1)
                 + w_string("LevelName", "world")
                 + w_string("generatorName", "default")
                 + w_long("RandomSeed", 424242) + w_long("Time", 6000)
                 + w_long("DayTime", 6000)
                 + w_int("SpawnX", 8) + w_int("SpawnY", 65) + w_int("SpawnZ", 8)
                 + w_compound("GameRules", rules))
    with open(os.path.join(root, "level.dat"), "wb") as fh:
        fh.write(gzip.compress(b"\x0a\x00\x00"
                               + w_compound("Data", level_dat) + b"\x00"))
    player = (w_list("Pos", 6, [struct.pack(">d", v)
                                for v in (8.5, 65.0, 8.5)])
              + w_int("Dimension", 0) + w_float("Health", 20.0)
              + w_int("foodLevel", 20) + w_int("playerGameType", 1)
              + w_list("Inventory", 10, [item])
              + w_list("EnderItems", 10, []))
    uuid = "12345678-1234-3123-8123-123456789abc"
    with open(os.path.join(root, "playerdata", uuid + ".dat"), "wb") as fh:
        fh.write(gzip.compress(b"\x0a\x00\x00" + player + b"\x00"))
    return uuid


def selftest():
    with tempfile.TemporaryDirectory() as root:
        build_fixture(root)
        ok, detail = validate_world(root)
        step("fixture monde valide (level+region+playerdata)", ok, detail)
        chunks = parse_region(os.path.join(root, "region", "r.0.0.mca"))
        level = chunks.get((0, 0), {})
        step("chunk (0,0) present, V=1, biome End 9",
             level.get("V") == 1 and level.get("Biomes", b"")[:1] == b"\x09")
        step("glowstone 89 relue en (3,66,5), coffre 54 meta 2 en (4,66,5)",
             chunk_block(level, 3, 66, 5) == (89, 0)
             and chunk_block(level, 4, 66, 5) == (54, 2),
             f"{chunk_block(level, 3, 66, 5)} {chunk_block(level, 4, 66, 5)}")
        tiles = level.get("TileEntities", [])
        step("tile entity Chest + item 264 x3",
             len(tiles) == 1 and tiles[0].get("id") == "Chest"
             and tiles[0]["Items"][0].get("id") == 264
             and tiles[0]["Items"][0].get("Count") == 3)
        ents = level.get("Entities", [])
        step("entite Zombie Pos/Health",
             len(ents) == 1 and ents[0].get("id") == "Zombie"
             and ents[0].get("Pos") == [8.5, 66.0, 8.5])
        with open(os.path.join(root, "level.dat"), "rb") as fh:
            data = nbt_parse(gzip.decompress(fh.read()))["Data"]
        step("level.dat version 19133, seed, pas de DataVersion",
             data.get("version") == 19133
             and data.get("RandomSeed") == 424242
             and "DataVersion" not in data)
        # Negatifs : parseur strict, pas de faux positif.
        bad = os.path.join(root, "region", "r.1.0.mca")
        with open(bad, "wb") as fh:
            fh.write(b"\x00" * 4096)
        try:
            parse_region(bad)
            step("region tronquee rejetee", False)
        except NbtError:
            step("region tronquee rejetee", True)
        try:
            nbt_parse(b"\x0a\x00\x00\x03\x00\x01x\x00")
            step("NBT tronque rejete", False)
        except NbtError:
            step("NBT tronque rejete", True)
    failed = [r for r in RESULTS if not r[1]]
    print(f"TOTAL {len(RESULTS) - len(failed)}/{len(RESULTS)} PASS")
    return 1 if failed else 0


# ---------------------------------------------------------------- live
def live(port, world_dir):
    sys.argv = [sys.argv[0], str(port)]  # test_v4 lit le port en argv[1]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import test_v4 as t

    client = t.Client("V20Anvil").login()
    try:
        time.sleep(1.0)
        # Capes : Player List 0x38 parse + propriete textures signalee.
        textures_seen = False
        list_seen = False
        for pid, payload in client.events_since(0):
            if pid != 0x38:
                continue
            list_seen = True
            if b"textures" in payload:
                textures_seen = True
        step("Player List 0x38 recu (capes: propriete textures "
             + ("presente" if textures_seen else "absente, offline normal")
             + ")", list_seen)
        mark = client.snapshot()
        client.send_chat("/export-anvil")
        ack = t.wait_pkt(client, mark, 0x02, 20.0,
                         lambda p: "Anvil" in t.chat_text(t.parse_string(p)[0]))
        step("/export-anvil ack chat", ack,
             "commande absente si FAIL (module non integre ?)")
        if world_dir:
            ok, detail = validate_world(world_dir)
            step(f"monde exporte valide ({world_dir})", ok, detail)
        # Generique de fin : seulement si dragon deja vaincu + portail
        # 119 pose sur la fontaine. Sinon SKIP, jamais faux PASS.
        mark = client.snapshot()
        client.send_chat("/end")
        time.sleep(1.0)
        for _ in range(6):
            client.send_position(0.5, 64.0, 0.5)
            time.sleep(0.5)
        credits = t.wait_pkt(
            client, mark, 0x2B, 2.0,
            lambda p: len(p) >= 5 and p[0] == 4
            and struct.unpack(">f", p[1:5])[0] == 0.0)
        if credits:
            step("generique de fin 0x2B raison 4", True)
            client.conn.send_packet(0x16, t.encode_varint(0))
            respawn = t.wait_pkt(
                client, client.snapshot(), 0x07, 3.0,
                lambda p: len(p) >= 4
                and struct.unpack(">i", p[:4])[0] == 0)
            step("respawn Overworld apres credits (0x07 dim 0)", respawn)
        else:
            print("SKIP generique de fin : dragon non vaincu ou portail "
                  "de sortie absent sur ce serveur frais")
    finally:
        client.close()
    failed = [r for r in RESULTS if not r[1]]
    print(f"TOTAL {len(RESULTS) - len(failed)}/{len(RESULTS)} PASS")
    return 1 if failed else 0


def main():
    args = sys.argv[1:]
    world_dir = None
    if "--world" in args:
        i = args.index("--world")
        world_dir = args[i + 1] if i + 1 < len(args) else "world"
        args = args[:i] + args[i + 2:]
    if "--selftest" in args or not args:
        if world_dir and "--selftest" not in args:
            ok, detail = validate_world(world_dir)
            step(f"monde exporte valide ({world_dir})", ok, detail)
            print(f"TOTAL {1 if ok else 0}/1 PASS")
            return 0 if ok else 1
        return selftest()
    return live(int(args[0]), world_dir)


if __name__ == "__main__":
    sys.exit(main())
