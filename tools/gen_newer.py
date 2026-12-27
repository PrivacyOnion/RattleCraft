#!/usr/bin/env python3
"""Builds src/newer.txt, newer_items.txt and newer_recipes.txt: 1.13 to 1.21.

Their ids start at 256, past the last 1.12 block, and each block's item is its
id + 744. An id never changes once written: worlds and inventories keep it.
Run tools/gen_modern.py first, then:

    python3 tools/gen_newer.py node_modules/minecraft-data/minecraft-data/data

One block per line, fields separated by spaces:

    <id> <name> <kind> <hardness> <resistance> <material> <level> <sound>
    <light> <1.8 state shown to 1.8.9> <drop id:meta:min:max or ->
    <1.21.1 item id> <meta=1.21.1 state,...>
    [fences and walls: the 16 linked states]
"""
import bisect
import json
import sys
from pathlib import Path

DATA = Path(sys.argv[1]) / "pc" / "1.21.1"
SRC = Path(__file__).resolve().parent.parent / "src"
FIRST, ITEM_OFFSET = 256, 744
FIRST_ITEM = 1500  # items that are not blocks


def load(name):
    return json.loads((DATA / name).read_text())


BLOCKS = load("blocks.json")
ITEMS = load("items.json")
ITEM_NAMES = {i["id"]: i["name"] for i in ITEMS}
ITEM_IDS = {i["name"]: i["id"] for i in ITEMS}
MODERN = (SRC / "modern.txt").read_text().split("\n")

# Modern states and items the server already has for its 1.8 to 1.12 content.
STATES = sorted(int(line.split()[2]) for line in MODERN if line.startswith("B "))
OLD_ITEMS = {}
for line in MODERN:
    if line.startswith("I "):
        _, item, meta, modern = line.split()
        OLD_ITEMS.setdefault(int(modern), (int(item), int(meta)))


def known(block):
    at = bisect.bisect_left(STATES, block["minStateId"])
    return at < len(STATES) and STATES[at] <= block["maxStateId"]


# ------------------------------------------------------------- which blocks
CUBES = """planks bamboo_mosaic _ore soul_soil packed_mud mud_bricks pumpkin dried_kelp_block _coral_block
blue_ice cartography_table fletching_table smithing_table _nylium warped_wart_block shroomlight
honeycomb_block netherite_block ancient_debris crying_obsidian lodestone blackstone quartz_bricks
_nether_bricks amethyst tuff calcite sculk copper dripstone_block moss_block rooted_dirt mud
deepslate smooth_basalt raw_iron_block raw_copper_block raw_gold_block sculk_catalyst""".split()
NOT_CUBES = ("_wall", "_door", "_trapdoor", "_bulb", "_grate", "_bud", "_cluster", "sculk_sensor",
             "sculk_shrieker", "lightning_rod", "pointed_dripstone", "_carpet", "suspicious")
GLASS = ("_grate", "tinted_glass", "cherry_leaves", "mangrove_leaves", "azalea_leaves",
         "flowering_azalea_leaves")


def kind_of(block):
    name = block["name"]
    props = [p["name"] for p in block["states"]]
    for suffix, kind in (("_fence_gate", "gate"), ("_fence", "fence"), ("_wall", "wall"),
                         ("_trapdoor", "trapdoor"), ("_door", "door")):
        if name.endswith(suffix):
            return kind
    if name.endswith("_stairs"):
        return "stairs"
    if name.endswith("_slab"):
        return "slab"
    if name.endswith(GLASS) or name in GLASS:
        return "glass"
    if block["boundingBox"] != "block":
        return None
    if props == ["axis"]:
        return "pillar"
    if any(word in name for word in NOT_CUBES):
        return None
    if any(name == word or name.endswith(word) or (word in ("amethyst", "tuff", "blackstone", "deepslate",
           "copper") and word in name) for word in CUBES):
        if props in ([], ["lit"], ["bloom"]):
            return "cube"
    return None


# ------------------------------------------------------------- block states
def values(prop):
    if prop["type"] == "bool":
        return ["true", "false"]
    return [str(v) for v in prop.get("values", range(prop["num_values"]))]


def state_of(block, wanted):
    """The state id with these properties, the others as the default has them."""
    rest = block["defaultState"] - block["minStateId"]
    default = {}
    for prop in reversed(block["states"]):
        options = values(prop)
        default[prop["name"]] = options[rest % len(options)]
        rest //= len(options)
    index = 0
    for prop in block["states"]:
        options = values(prop)
        index = index * len(options) + options.index(wanted.get(prop["name"], default[prop["name"]]))
    return block["minStateId"] + index


def states(block, kind):
    if kind == "stairs":
        # 1.8 stair meta: facing east, west, south, north; bit 4 upside down.
        return [(meta, state_of(block, {"facing": ["east", "west", "south", "north"][meta & 3],
                                        "half": "top" if meta & 4 else "bottom",
                                        "shape": "straight", "waterlogged": "false"}))
                for meta in range(8)]
    if kind == "slab":
        return [(meta, state_of(block, {"type": name, "waterlogged": "false"}))
                for meta, name in ((0, "bottom"), (8, "top"), (1, "double"))]
    if kind == "pillar":
        return [(meta, state_of(block, {"axis": axis})) for meta, axis in ((0, "y"), (4, "x"), (8, "z"))]
    sides = ["north", "south", "west", "east"]
    if kind == "gate":
        # 1.8 gate meta: facing south, west, north, east; bit 4 open.
        return [(meta, state_of(block, {"facing": ["south", "west", "north", "east"][meta & 3],
                                        "open": "true" if meta & 4 else "false",
                                        "in_wall": "false", "powered": "false"}))
                for meta in range(8)]
    if kind == "trapdoor":
        return [(meta, state_of(block, {"facing": sides[meta & 3], "half": "top" if meta & 8 else "bottom",
                                        "open": "true" if meta & 4 else "false",
                                        "powered": "false", "waterlogged": "false"}))
                for meta in range(16)]
    if kind == "door":
        # Lower half: facing east, south, west, north, bit 4 open. Upper (8):
        # bit 1 hinge, bit 2 powered. The server joins both halves.
        low = [(meta, state_of(block, {"facing": ["east", "south", "west", "north"][meta & 3], "half": "lower",
                                       "open": "true" if meta & 4 else "false", "hinge": "right",
                                       "powered": "false"}))
               for meta in range(8)]
        return low + [(meta, state_of(block, {"half": "upper", "facing": "east", "open": "false",
                                              "hinge": "right" if meta & 1 else "left",
                                              "powered": "true" if meta & 2 else "false"}))
                      for meta in range(8, 12)]
    if kind in ("fence", "wall"):
        return [(0, joined(block, kind, 0))]
    wanted = {"waterlogged": "false", "persistent": "true"}
    return [(0, state_of(block, {k: v for k, v in wanted.items() if k in [p["name"] for p in block["states"]]}))]


def joined(block, kind, mask):
    """A fence or wall linked on these sides: 1 north, 2 south, 4 west, 8 east."""
    wanted = {"waterlogged": "false"}
    for bit, side in enumerate(("north", "south", "west", "east")):
        linked = bool(mask >> bit & 1)
        wanted[side] = ("low" if linked else "none") if kind == "wall" else ("true" if linked else "false")
    if kind == "wall":
        wanted["up"] = "false" if mask in (3, 12) else "true"
    return state_of(block, wanted)


# ------------------------------------------------------------ tools and sound
def tool(block):
    """blocks.txt material letter and harvest level."""
    material = block.get("material") or ""
    tools = [ITEM_NAMES[int(i)] for i in (block.get("harvestTools") or {})]
    level = 0
    if tools:
        for level, tier in enumerate(("wooden", "stone", "iron", "diamond")):
            if f"{tier}_pickaxe" in tools:
                break
    name = block["name"]
    if "leaves" in name:
        return "l", 0
    if "pickaxe" in material or material.startswith("incorrect_for") or (tools and "pickaxe" in tools[0]):
        return "r", level
    if "axe" in material:
        return "w", 0
    if "shovel" in material:
        return "d", 0
    if block.get("harvestTools"):
        return "r", level
    return "n", 0


WOODS = ("cherry", "mangrove", "bamboo", "crimson", "warped")


def sound(name):
    if "leaves" in name or "moss" in name:
        return "grass"
    if name.startswith(WOODS) and "nylium" not in name and "wart" not in name or "stripped" in name \
            or name.endswith("_table"):
        return "wood"
    if name in ("mud", "soul_soil", "rooted_dirt"):
        return "gravel"
    if "glass" in name:
        return "glass"
    return "stone"


# ------------------------------------------------------- the 1.8.9 look-alike
def old(state_id, meta=0):
    return state_id * 16 + meta


def looks_like(name, kind):
    """A 1.8 state (meta 0 for stairs and slabs, their own meta is added)."""
    wood = {"cherry": (135, 2, 17, 2), "mangrove": (163, 4, 162, 0), "bamboo": (135, 2, 17, 2),
            "crimson": (164, 5, 162, 1), "warped": (134, 1, 17, 1), "oak": (53, 0, 17, 0),
            "spruce": (134, 1, 17, 1), "birch": (135, 2, 17, 2), "jungle": (136, 3, 17, 3),
            "acacia": (163, 4, 162, 0), "dark_oak": (164, 5, 162, 1)}
    bare = name.replace("stripped_", "").replace("waxed_", "")
    family = next((wood[w] for w in sorted(wood, key=len, reverse=True) if bare.startswith(w + "_")), None)
    woody = family and not any(x in name for x in ("nylium", "wart", "leaves"))
    if kind in ("fence", "gate", "door", "trapdoor"):
        shade = family[1] if family else 4          # copper looks like acacia
        if kind == "fence":
            return old([188, 188, 189, 190, 192, 191][shade] if family else 192)
        if kind == "gate":
            return old([183, 183, 184, 185, 187, 186][shade] if family else 187)
        if kind == "door":
            return old([193, 193, 194, 195, 196, 197][shade] if family else 196)
        return old(96)
    if kind == "wall":
        return old(139, 1 if "mossy" in name else 0)
    if kind == "stairs":
        if woody:
            return old(family[0])
        for word, block in (("red_sandstone", 180), ("sandstone", 128), ("quartz", 156), ("nether", 114),
                            ("brick", 109), ("purpur", 203)):
            if word in name:
                return old(block)
        return old(67)
    if kind == "slab":
        if woody:
            return old(126, family[1])
        for word, block, meta in (("red_sandstone", 182, 0), ("sandstone", 44, 1), ("quartz", 44, 7),
                                  ("nether", 44, 6), ("brick", 44, 5), ("stone_slab", 44, 0),
                                  ("smooth_stone", 44, 0)):
            if word in name:
                return old(block, meta)
        return old(44, 3)
    if kind == "pillar":
        if woody:
            bark = 12 if name.endswith(("_wood", "_hyphae")) else 0
            return old(family[2], family[3] | bark)
        for word, block, meta in (("basalt", 159, 15), ("deepslate", 159, 9), ("froglight", 89, 0),
                                  ("bamboo", 170, 0), ("roots", 3, 1)):
            if word in name:
                return old(block, meta)
        return old(1)
    if name.endswith("planks"):
        return old(5, family[1] if family else 0)
    if name == "bamboo_mosaic":
        return old(5, 2)
    ores = {"coal": 16, "iron": 15, "gold": 14, "lapis": 21, "diamond": 56, "emerald": 129, "redstone": 73}
    if name.endswith("_ore"):
        if name == "nether_gold_ore":
            return old(153)
        return next((old(v) for k, v in ores.items() if k in name), old(1, 1))
    coral = {"tube": 11, "brain": 6, "bubble": 10, "fire": 14, "horn": 4}
    if name.endswith("_coral_block"):
        return old(35, 8 if name.startswith("dead_") else coral[name.split("_")[0]])
    if "copper" in name and "raw" not in name:
        for word, meta in (("oxidized", 9), ("weathered", 13), ("exposed", 8)):
            if word in name:
                return old(159, meta)
        return old(159, 1)
    for word, block, meta in (
            ("reinforced", 49, 0), ("blackstone", 159, 15), ("basalt", 159, 15), ("deepslate", 159, 9),
            ("tinted_glass", 95, 7), ("grate", 20, 0), ("leaves", 18, 4), ("tuff", 1, 5),
            ("calcite", 155, 0), ("amethyst", 35, 10), ("netherite", 173, 0), ("ancient_debris", 87, 0),
            ("crying_obsidian", 49, 0), ("nylium", 87, 0), ("shroomlight", 89, 0), ("warped_wart", 35, 9),
            ("soul_soil", 88, 0), ("mud_bricks", 98, 0), ("packed_mud", 3, 0), ("mud", 3, 1),
            ("moss", 35, 13), ("sculk", 35, 15), ("dripstone", 159, 12), ("rooted_dirt", 3, 0),
            ("blue_ice", 174, 0), ("dried_kelp", 35, 13), ("honeycomb", 35, 4), ("pumpkin", 86, 0),
            ("quartz", 155, 0), ("nether_bricks", 112, 0), ("_table", 58, 0), ("lodestone", 98, 3),
            ("raw_iron", 159, 8), ("raw_copper", 159, 1), ("raw_gold", 41, 0)):
        if word in name:
            return old(block, meta)
    return old(1)


def drop_of(name, items):
    raw = {"deepslate_iron_ore": "raw_iron:1:1", "deepslate_gold_ore": "raw_gold:1:1",
           "copper_ore": "raw_copper:2:5", "deepslate_copper_ore": "raw_copper:2:5"}
    if name in raw:
        item, low, high = raw[name].split(":")
        return f"{items[item]}:0:{low}:{high}"
    for word, what in (("deepslate_coal_ore", "263:0:1:1"), ("deepslate_diamond_ore", "264:0:1:1"),
                       ("deepslate_emerald_ore", "388:0:1:1"), ("deepslate_lapis_ore", "351:4:4:9"),
                       ("deepslate_redstone_ore", "331:0:4:5"), ("nether_gold_ore", "371:0:2:6"),
                       ("leaves", "0:0:0:0"), ("budding_amethyst", "0:0:0:0"), ("reinforced", "0:0:0:0")):
        if word in name:
            return what
    return "-"


# ---------------------------------------------------------- the other items
def old_item(name):
    """The 1.8.9 item a 1.8.9 client holds in place of this one."""
    if name.startswith("netherite_"):
        piece = {"sword": 276, "shovel": 277, "pickaxe": 278, "axe": 279, "hoe": 293, "helmet": 310,
                 "chestplate": 311, "leggings": 312, "boots": 313}.get(name.split("_", 1)[1])
        if piece:
            return piece, 0
    for word, item, meta in (
            ("sweet_berries", 260, 0), ("glow_berries", 260, 0), ("dried_kelp", 297, 0), ("honey_bottle", 297, 0),
            ("spawn_egg", 383, 90), ("music_disc", 2256, 0), ("_boat", 333, 0), ("sherd", 336, 0),
            ("smithing_template", 339, 0), ("banner_pattern", 339, 0), ("netherite_ingot", 405, 0),
            ("netherite_scrap", 405, 0), ("copper_ingot", 265, 0), ("raw_gold", 371, 0), ("raw_", 265, 0),
            ("shard", 406, 0), ("crystal", 406, 0), ("dye", 351, 0), ("potion", 373, 0), ("arrow", 262, 0),
            ("bucket", 325, 0), ("sign", 323, 0), ("nugget", 371, 0), ("seeds", 295, 0), ("pod", 295, 0),
            ("bow", 261, 0), ("spear", 267, 0), ("trident", 267, 0), ("mace", 258, 0), ("brush", 280, 0),
            ("spyglass", 280, 0), ("rod", 369, 0), ("charge", 385, 0), ("minecart", 328, 0)):
        if word in name:
            return item, meta
    return 339, 0


def items():
    """Every item that is neither a block nor already there; ids never change."""
    table = SRC / "newer_items.txt"
    ids = {}
    if table.exists():
        for line in table.read_text().split("\n"):
            if line:
                ids[line.split()[1]] = int(line.split()[0])
    block_names = {b["name"] for b in BLOCKS}
    lines = {}
    for item in ITEMS:
        name = item["name"]
        if item["id"] in OLD_ITEMS or name in block_names or name == "splash_potion":
            continue
        number = ids.get(name)
        if number is None:
            number = max(list(ids.values()) + [FIRST_ITEM - 1]) + 1
            ids[name] = number
        shown, meta = old_item(name)
        lines[number] = (f"{number} {name} {item['stackSize']} {item.get('maxDurability', 0)} {item['id']} "
                         f"{shown}:{meta}")
    gone = [name for name, number in ids.items() if number not in lines]
    assert not gone, f"these ids would be lost: {gone}"
    table.write_text("".join(lines[n] + "\n" for n in sorted(lines)))
    return {name: number for name, number in ids.items()}


# ------------------------------------------------------------------- write
def main():
    table = SRC / "newer.txt"
    ids = {}
    if table.exists():
        for line in table.read_text().split("\n"):
            if line:
                ids[line.split()[1]] = int(line.split()[0])
    others = items()
    lines = {}
    for block in BLOCKS:
        name = block["name"]
        kind = kind_of(block)
        if known(block) or kind is None or name not in ITEM_IDS:
            continue
        number = ids.get(name)
        if number is None:
            number = max(list(ids.values()) + [FIRST - 1]) + 1
            ids[name] = number
        material, level = tool(block)
        hardness = block["hardness"] if block["hardness"] is not None else -1
        lines[number] = " ".join(str(v) for v in (
            number, name, kind, hardness, block["resistance"], material, level, sound(name),
            block["emitLight"], looks_like(name, kind), drop_of(name, others), ITEM_IDS[name],
            ",".join(f"{meta}={state}" for meta, state in states(block, kind))))
        if kind in ("fence", "wall"):
            lines[number] += " " + ",".join(str(joined(block, kind, mask)) for mask in range(16))
    gone = [name for name, number in ids.items() if number not in lines]
    assert not gone, f"these ids would be lost: {gone}"
    table.write_text("".join(lines[n] + "\n" for n in sorted(lines)))
    new = {ITEM_IDS[line.split()[1]]: int(line.split()[0]) + ITEM_OFFSET for line in lines.values()}
    new.update({ITEM_IDS[name]: number for name, number in others.items()})
    recipes(new)
    print(len(lines), "blocks, up to id", max(lines), "and", len(others), "items")


def recipes(new):
    """Every crafting recipe that makes or takes one of the new blocks or items."""
    def legacy(modern):
        if modern in new:
            return new[modern], 0
        return OLD_ITEMS.get(modern)

    def text(item):
        return "." if item is None else f"{item[0]}:{item[1]}"

    out = []
    for result, variants in load("recipes.json").items():
        for recipe in variants:
            shape = recipe.get("inShape")
            used = [i for row in shape for i in row] if shape else recipe.get("ingredients", [])
            made = recipe["result"]
            if not any(i in new for i in used + [made["id"]]):
                continue
            if legacy(made["id"]) is None or any(i is not None and legacy(i) is None for i in used):
                continue
            body = "/".join(",".join(text(None if i is None else legacy(i)) for i in row) for row in shape) \
                if shape else ",".join(text(legacy(i)) for i in used)
            out.append(f"{'S' if shape else 'L'} {body} {text(legacy(made['id']))}x{made['count']}")
    (SRC / "newer_recipes.txt").write_text("".join(line + "\n" for line in sorted(set(out))))
    print(len(set(out)), "recipes")


main()
