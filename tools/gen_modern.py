#!/usr/bin/env python3
"""Builds src/modern.txt, the tables that let 1.20.6 and 1.21.1 clients play.

The numbers come from PrismarineJS minecraft-data (MIT), which is not part of
this repository:

    npm install minecraft-data
    python3 tools/gen_modern.py node_modules/minecraft-data/minecraft-data/data

One line per table entry, the first word says what it is:

    B <1.8 state, id*16+meta> <1.21.1 block state>
    I <1.8 item id> <meta> <1.21.1 item id>
    E <1.8 mob id | o+object type> <1.21.1 entity type>
    M <1.8 biome id> <index in the biome registry sent at login>
    N <1.8 enchantment> <index in the enchantment registry sent at login>
    C <1.21.1 block state> <block> <family> <mask>   states that join their neighbours
    R <hex>   body of one Registry Data packet
    T <hex>   body of the Update Tags packet

1.20.6 shares the packet, block and entity numbers of 1.21.1. What differs:

    O <1.21.1 item id> <1.20.6 item id>
    n <1.8 enchantment> <1.20.6 enchantment id>   (built into the client there)
    r <hex>   body of one Registry Data packet for 1.20.6
"""
import json
import struct
import sys
from pathlib import Path

DATA = Path(sys.argv[1])
ROOT = Path(__file__).resolve().parent.parent


def load(path):
    return json.loads((DATA / "pc" / path).read_text())


LEGACY = load("common/legacy.json")
BLOCKS = {b["name"]: b for b in load("1.21.1/blocks.json")}
ITEMS = {i["name"]: i["id"] for i in load("1.21.1/items.json")}
ENTITIES = {e["name"]: e["id"] for e in load("1.20.5/entities.json")}
CODEC = load("1.21.1/loginPacket.json")["dimensionCodec"]

# Names that changed between 1.13 (legacy.json) and 1.21.
RENAMED = {
    "grass": "short_grass", "grass_path": "dirt_path", "sign": "oak_sign",
    "wall_sign": "oak_wall_sign", "stone_slab": "smooth_stone_slab",
    "melon": "melon", "zombie_pigman_spawn_egg": "zombified_piglin_spawn_egg",
    "cactus_green": "green_dye", "dandelion_yellow": "yellow_dye",
    "rose_red": "red_dye", "scute": "turtle_scute",
}


# ------------------------------------------------------------- block states
def prop_values(p):
    if p["type"] == "bool":
        return ["true", "false"]
    if "values" in p:
        return [str(v) for v in p["values"]]
    return [str(i) for i in range(p["num_values"])]


def decode_state(block, state):
    n = state - block["minStateId"]
    out = {}
    for p in reversed(block["states"]):
        values = prop_values(p)
        out[p["name"]] = values[n % len(values)]
        n //= len(values)
    return out


def encode_state(block, props):
    n = 0
    for p in block["states"]:
        values = prop_values(p)
        n = n * len(values) + values.index(props[p["name"]])
    return block["minStateId"] + n


def parse(spec):
    spec = spec.removeprefix("minecraft:")
    name, _, rest = spec.partition("[")
    props = dict(kv.split("=") for kv in rest.rstrip("]").split(",") if kv)
    return RENAMED.get(name, name), props


def state_of(spec):
    name, props = parse(spec)
    block = BLOCKS.get(name)
    if block is None:
        return None
    full = decode_state(block, block["defaultState"])
    if name.endswith("_stairs"):
        props["shape"] = "straight"
    for k, v in props.items():
        if k in full and v in prop_values(next(p for p in block["states"] if p["name"] == k)):
            full[k] = v
    return encode_state(block, full)


def block_table():
    legacy = LEGACY["blocks"]
    out, unknown = {}, set()
    for bid in range(256):
        # A metadata the list does not name looks like the block's first one.
        first = next((legacy[f"{bid}:{m}"] for m in range(16) if f"{bid}:{m}" in legacy), None)
        for meta in range(16):
            spec = legacy.get(f"{bid}:{meta}") or legacy.get(f"{bid}:0") or first
            if spec is None:
                continue
            state = state_of(spec)
            if state is None:
                unknown.add(spec)
                state = BLOCKS["stone"]["defaultState"] if bid else 0
            if state:
                out[bid * 16 + meta] = state
    if unknown:
        print("blocks without a 1.21.1 name:", sorted(unknown), file=sys.stderr)
    return out


# ------------------------------------------------ fences, panes, walls, bars
def connecting_states():
    """(state, block, family, mask of joined sides: 1 north, 2 south, 4 west, 8 east)."""
    out = []
    for name, block in sorted(BLOCKS.items()):
        if name in ("oak_fence", "nether_brick_fence", "spruce_fence", "birch_fence",
                    "jungle_fence", "dark_oak_fence", "acacia_fence"):
            family = 2 if name == "nether_brick_fence" else 1
        elif name == "iron_bars" or name.endswith("glass_pane"):
            family = 3
        elif name in ("cobblestone_wall", "mossy_cobblestone_wall"):
            family = 4
        else:
            continue
        base = decode_state(block, block["defaultState"])
        group = block["id"]
        for mask in range(16):
            props = dict(base)
            for bit, side in enumerate(("north", "south", "west", "east")):
                joined = bool(mask >> bit & 1)
                if family == 4:
                    props[side] = "low" if joined else "none"
                else:
                    props[side] = "true" if joined else "false"
            if family == 4:
                props["up"] = "false" if mask in (3, 12) else "true"
            out.append((encode_state(block, props), group, family, mask))
    return out


# -------------------------------------------------------------------- items
def item_table():
    out, unknown = [], set()
    for key, spec in LEGACY["items"].items():
        iid, meta = map(int, key.split(":"))
        name, _ = parse(spec)
        if name not in ITEMS:
            unknown.add(name)
            continue
        out.append((iid, meta, ITEMS[name]))
    if unknown:
        print("items without a 1.21.1 name:", sorted(unknown), file=sys.stderr)
    return sorted(out)


# ----------------------------------------------------------------- entities
MOBS = {
    50: "creeper", 51: "skeleton", 52: "spider", 53: "giant", 54: "zombie", 55: "slime",
    56: "ghast", 57: "zombified_piglin", 58: "enderman", 59: "cave_spider", 60: "silverfish",
    61: "blaze", 62: "magma_cube", 63: "ender_dragon", 64: "wither", 65: "bat", 66: "witch",
    67: "endermite", 68: "guardian", 90: "pig", 91: "sheep", 92: "cow", 93: "chicken",
    94: "squid", 95: "wolf", 96: "mooshroom", 97: "snow_golem", 98: "ocelot",
    99: "iron_golem", 100: "horse", 101: "rabbit", 120: "villager",
}
OBJECTS = {
    1: "oak_boat", 2: "item", 10: "minecart", 50: "tnt", 51: "end_crystal", 60: "arrow",
    61: "snowball", 62: "egg", 63: "fireball", 64: "small_fireball", 65: "ender_pearl",
    66: "wither_skull", 70: "falling_block", 71: "item_frame", 72: "eye_of_ender",
    73: "potion", 75: "experience_bottle", 76: "firework_rocket", 77: "leash_knot",
    78: "armor_stand", 90: "fishing_bobber",
}


def entity_table():
    out = []
    for prefix, table in (("", MOBS), ("o", OBJECTS)):
        for old, name in sorted(table.items()):
            if name == "oak_boat" and name not in ENTITIES:
                name = "boat"
            out.append((f"{prefix}{old}", ENTITIES[name]))
    out.append(("player", ENTITIES["player"]))
    out.append(("lightning", ENTITIES["lightning_bolt"]))
    # la fusee qui pousse un joueur en elytres ; sans elle le client voit un allay
    out.append(("firework_rocket", ENTITIES["firework_rocket"]))
    return out


# ------------------------------------------------------------------- biomes
BIOMES = {
    0: "ocean", 1: "plains", 2: "desert", 3: "windswept_hills", 4: "forest", 5: "taiga",
    6: "swamp", 7: "river", 8: "nether_wastes", 9: "the_end", 10: "frozen_ocean",
    11: "frozen_river", 12: "snowy_plains", 13: "snowy_slopes", 14: "mushroom_fields",
    15: "mushroom_fields", 16: "beach", 17: "desert", 18: "forest", 19: "taiga",
    20: "windswept_hills", 21: "jungle", 22: "jungle", 23: "sparse_jungle", 24: "deep_ocean",
    25: "stony_shore", 26: "snowy_beach", 27: "birch_forest", 28: "birch_forest",
    29: "dark_forest", 30: "snowy_taiga", 31: "snowy_taiga", 32: "old_growth_pine_taiga",
    33: "old_growth_pine_taiga", 34: "windswept_forest", 35: "savanna", 36: "savanna_plateau",
    37: "badlands", 38: "wooded_badlands", 39: "badlands",
    129: "sunflower_plains", 130: "desert", 131: "windswept_gravelly_hills",
    132: "flower_forest", 133: "taiga", 134: "swamp", 140: "ice_spikes", 149: "jungle",
    151: "sparse_jungle", 155: "old_growth_birch_forest", 156: "old_growth_birch_forest",
    157: "dark_forest", 158: "snowy_taiga", 160: "old_growth_spruce_taiga",
    161: "old_growth_spruce_taiga", 162: "windswept_gravelly_hills", 163: "windswept_savanna",
    164: "windswept_savanna", 165: "eroded_badlands", 166: "wooded_badlands",
    167: "eroded_badlands",
}


# ---------------------------------------------------------------- registries
TAG_IDS = {"end": 0, "byte": 1, "short": 2, "int": 3, "long": 4, "float": 5, "double": 6,
           "byteArray": 7, "string": 8, "list": 9, "compound": 10, "intArray": 11,
           "longArray": 12}


def nbt_string(s):
    raw = s.encode()
    return struct.pack(">H", len(raw)) + raw


def nbt_payload(kind, value):
    if kind in ("byte", "short", "int", "float", "double"):
        fmt = {"byte": ">b", "short": ">h", "int": ">i", "float": ">f", "double": ">d"}[kind]
        return struct.pack(fmt, value)
    if kind == "long":
        if isinstance(value, list):
            return struct.pack(">ii", *value)
        return struct.pack(">q", value)
    if kind == "string":
        return nbt_string(value)
    if kind == "compound":
        out = b""
        for name, tag in value.items():
            out += bytes([TAG_IDS[tag["type"]]]) + nbt_string(name) + nbt_payload(tag["type"], tag["value"])
        return out + b"\0"
    if kind == "list":
        inner, items = value["type"], value["value"]
        out = bytes([TAG_IDS[inner]]) + struct.pack(">i", len(items))
        return out + b"".join(nbt_payload(inner, v) for v in items)
    raise ValueError(kind)


def varint(n):
    out = b""
    while True:
        byte = n & 0x7F
        n >>= 7
        if n:
            out += bytes([byte | 0x80])
        else:
            return out + bytes([byte])


def string(s):
    raw = s.encode()
    return varint(len(raw)) + raw


def untag(value):
    """Registry entries must not point at tags the client has not received yet."""
    if isinstance(value, dict):
        out = {k: untag(v) for k, v in value.items()}
        if "biomes" in out and out["biomes"].get("type") == "string":
            out["biomes"] = {"type": "string", "value": "minecraft:plains"}
        return out
    return value


def plain_enchantment(value):
    """An enchantment without its references to tags: the client only needs names and levels."""
    fields = dict(value["value"])
    for gone in ("exclusive_set", "primary_items"):
        fields.pop(gone, None)
    fields["supported_items"] = {"type": "string", "value": "minecraft:stick"}
    effects = fields.pop("effects", None)
    if effects and "minecraft:attributes" in effects["value"]:
        # Kept: the client predicts digging and swimming speeds from these.
        fields["effects"] = {"type": "compound",
                             "value": {"minecraft:attributes": effects["value"]["minecraft:attributes"]}}
    return {"type": "compound", "value": fields}


# 1.8.9 enchantment numbers.
ENCHANTMENTS = {
    0: "protection", 1: "fire_protection", 2: "feather_falling", 3: "blast_protection",
    4: "projectile_protection", 5: "respiration", 6: "aqua_affinity", 7: "thorns", 8: "depth_strider",
    16: "sharpness", 17: "smite", 18: "bane_of_arthropods", 19: "knockback", 20: "fire_aspect", 21: "looting",
    32: "efficiency", 33: "silk_touch", 34: "unbreaking", 35: "fortune", 48: "power", 49: "punch",
    50: "flame", 51: "infinity", 61: "luck_of_the_sea", 62: "lure",
}


def enchantment_table():
    names = [e["key"].removeprefix("minecraft:") for e in CODEC["minecraft:enchantment"]["entries"]]
    return [(old, names.index(name)) for old, name in sorted(ENCHANTMENTS.items())]


def older_items():
    """1.21.1 item ids that 1.20.6 numbers differently; items it lacks look like stone."""
    old = {i["name"]: i["id"] for i in load("1.20.5/items.json")}
    return [(new, old.get(name, old["stone"])) for name, new in sorted(ITEMS.items(), key=lambda e: e[1])
            if old.get(name, old["stone"]) != new]


def older_enchantments():
    old = {e["name"]: e["id"] for e in load("1.20.5/enchantments.json")}
    return [(number, old[name]) for number, name in sorted(ENCHANTMENTS.items())]


def registries(codec=CODEC):
    for rid, reg in codec.items():
        entries = reg["entries"]
        body = string(rid) + varint(len(entries))
        for e in entries:
            tag = untag(e["value"]) if rid == "minecraft:wolf_variant" else e["value"]
            if rid == "minecraft:enchantment":
                tag = plain_enchantment(tag)
            body += string(e["key"]) + b"\x01"
            body += bytes([TAG_IDS[tag["type"]]]) + nbt_payload(tag["type"], tag["value"])
        yield body


def biome_table():
    names = [e["key"].removeprefix("minecraft:") for e in CODEC["minecraft:worldgen/biome"]["entries"]]
    return [(old, names.index(new)) for old, new in sorted(BIOMES.items())]


# --------------------------------------------------------------------- tags
def tags():
    """The client needs these to swim, climb and dig at the right speed."""
    by_tag = {}
    for b in BLOCKS.values():
        for material in (b.get("material") or "").split(";"):
            if material.startswith("mineable/"):
                by_tag.setdefault("minecraft:" + material, []).append(b["id"])
    by_tag["minecraft:climbable"] = [BLOCKS[n]["id"] for n in ("ladder", "vine")]
    for name, blocks in (("overworld", ["netherrack", "magma_block"]),
                         ("nether", ["netherrack", "magma_block"]),
                         ("end", ["bedrock", "netherrack", "magma_block"])):
        by_tag[f"minecraft:infiniburn_{name}"] = [BLOCKS[n]["id"] for n in blocks]
    fluids = {"minecraft:water": [1, 2], "minecraft:lava": [3, 4]}

    def group(registry, content):
        out = string(registry) + varint(len(content))
        for name, ids in sorted(content.items()):
            out += string(name) + varint(len(ids)) + b"".join(map(varint, ids))
        return out

    return varint(2) + group("minecraft:block", by_tag) + group("minecraft:fluid", fluids)


def main():
    lines = [f"B {old} {new}" for old, new in sorted(block_table().items())]
    lines += [f"I {i} {m} {n}" for i, m, n in item_table()]
    lines += [f"E {k} {v}" for k, v in entity_table()]
    lines += [f"M {old} {new}" for old, new in biome_table()]
    lines += [f"N {old} {new}" for old, new in enchantment_table()]
    lines += [f"C {s} {g} {f} {m}" for s, g, f, m in connecting_states()]
    lines += [f"R {body.hex()}" for body in registries()]
    lines.append(f"T {tags().hex()}")
    lines += [f"O {new} {old}" for new, old in older_items()]
    lines += [f"n {number} {new}" for number, new in older_enchantments()]
    older = load("1.20.5/loginPacket.json")["dimensionCodec"]
    for rid in ("minecraft:worldgen/biome", "minecraft:dimension_type"):
        # the M table and the dimension numbers are shared by both versions
        assert [e["key"] for e in older[rid]["entries"]] == [e["key"] for e in CODEC[rid]["entries"]], rid
    lines += [f"r {body.hex()}" for body in registries(older)]
    (ROOT / "src" / "modern.txt").write_text("\n".join(lines) + "\n")
    print(f"src/modern.txt: {len(lines)} lines")


if __name__ == "__main__":
    main()
