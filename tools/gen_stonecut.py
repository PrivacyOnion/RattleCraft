#!/usr/bin/env python3
"""Writes src/stonecut.txt: what the stonecutter makes, as in 1.21.1.

A line is "input result count name": input and result are "id:meta" for a block
of 1.8, or the name of a newer block; name is the 1.21.1 name of the result,
which orders the options the way the official client lists them.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 1.8 blocks, by their 1.21.1 name.
OLD = {
    "stone": "1:0", "granite": "1:1", "polished_granite": "1:2", "diorite": "1:3",
    "polished_diorite": "1:4", "andesite": "1:5", "polished_andesite": "1:6",
    "cobblestone": "4:0", "mossy_cobblestone": "48:0", "cobblestone_wall": "139:0",
    "mossy_cobblestone_wall": "139:1", "stone_bricks": "98:0", "mossy_stone_bricks": "98:1",
    "chiseled_stone_bricks": "98:3", "stone_brick_stairs": "109:0", "stone_brick_slab": "44:5",
    "cobblestone_slab": "44:3", "cobblestone_stairs": "67:0", "smooth_stone": "43:8",
    "smooth_stone_slab": "44:0", "sandstone": "24:0", "chiseled_sandstone": "24:1",
    "cut_sandstone": "24:2", "sandstone_slab": "44:1", "sandstone_stairs": "128:0",
    "red_sandstone": "179:0", "chiseled_red_sandstone": "179:1", "cut_red_sandstone": "179:2",
    "red_sandstone_slab": "182:0", "red_sandstone_stairs": "180:0", "bricks": "45:0",
    "brick_slab": "44:4", "brick_stairs": "108:0", "nether_bricks": "112:0",
    "nether_brick_slab": "44:6", "nether_brick_stairs": "114:0", "quartz_block": "155:0",
    "chiseled_quartz_block": "155:1", "quartz_pillar": "155:2", "quartz_slab": "44:7",
    "quartz_stairs": "156:0", "prismarine": "168:0", "prismarine_bricks": "168:1",
    "dark_prismarine": "168:2", "smooth_sandstone": "43:9", "smooth_red_sandstone": "181:8",
    "smooth_quartz": "43:15", "end_stone": "121:0", "end_stone_bricks": "206:0",
    "purpur_block": "201:0", "purpur_pillar": "202:0", "purpur_stairs": "203:0",
    "purpur_slab": "205:0", "red_nether_bricks": "215:0",
}

NEWER = {line.split()[1] for line in (ROOT / "src/newer.txt").read_text().splitlines() if line}


def family(sources, results):
    for source in sources:
        for result in results:
            if result != source:
                yield source, result


def shapes(stem, wall=True):
    """slab, stairs and wall of a stone, under whichever of them exist."""
    for part in ("_slab", "_stairs") + (("_wall",) if wall else ()):
        name = stem + part
        if name in OLD or name in NEWER:
            yield name


RECIPES = []


def add(sources, results):
    RECIPES.extend(family(sources, results))


add(["stone"], [*shapes("stone", False), "stone_bricks", "chiseled_stone_bricks",
                *shapes("stone_brick")])
add(["stone_bricks"], ["chiseled_stone_bricks", *shapes("stone_brick")])
add(["mossy_stone_bricks"], [*shapes("mossy_stone_brick")])
add(["cobblestone"], [*shapes("cobblestone")])
add(["mossy_cobblestone"], [*shapes("mossy_cobblestone")])
add(["smooth_stone"], ["smooth_stone_slab"])
for stone in ("granite", "diorite", "andesite"):
    polished = "polished_" + stone
    add([stone], [polished, *shapes(stone), *shapes(polished, False)])
    add([polished], [*shapes(polished, False)])
for sand in ("sandstone", "red_sandstone"):
    add([sand], ["cut_" + sand, "chiseled_" + sand, *shapes(sand), "cut_" + sand + "_slab"])
    add(["cut_" + sand], ["cut_" + sand + "_slab"])
    add(["smooth_" + sand], [*shapes("smooth_" + sand, False)])
add(["bricks"], [*shapes("brick")])
add(["nether_bricks"], ["chiseled_nether_bricks", *shapes("nether_brick")])
add(["red_nether_bricks"], [*shapes("red_nether_brick")])
add(["quartz_block"], ["quartz_bricks", "quartz_pillar", "chiseled_quartz_block", *shapes("quartz", False)])
add(["smooth_quartz"], [*shapes("smooth_quartz", False)])
add(["prismarine"], [*shapes("prismarine")])
add(["prismarine_bricks"], [*shapes("prismarine_brick", False)])
add(["dark_prismarine"], [*shapes("dark_prismarine", False)])
add(["end_stone"], ["end_stone_bricks", *shapes("end_stone_brick")])
add(["end_stone_bricks"], [*shapes("end_stone_brick")])
add(["purpur_block"], ["purpur_pillar", *shapes("purpur", False)])
add(["mud_bricks"], [*shapes("mud_brick")])
add(["basalt"], ["polished_basalt"])

# Deepslate: each step can be cut into everything after it.
deep = [("cobbled_deepslate", "cobbled_deepslate"), ("polished_deepslate", "polished_deepslate"),
        ("deepslate_bricks", "deepslate_brick"), ("deepslate_tiles", "deepslate_tile")]
for step, (source, _) in enumerate(deep):
    results = ["chiseled_deepslate"] if step == 0 else []
    for block, stem in deep[step:]:
        results += [block, *shapes(stem)]
    add([source], results)

black = [("blackstone", "blackstone"), ("polished_blackstone", "polished_blackstone"),
         ("polished_blackstone_bricks", "polished_blackstone_brick")]
for step, (source, _) in enumerate(black):
    results = ["chiseled_polished_blackstone"] if step < 2 else []
    for block, stem in black[step:]:
        results += [block, *shapes(stem)]
    add([source], results)

tuff = [("tuff", "tuff"), ("polished_tuff", "polished_tuff"), ("tuff_bricks", "tuff_brick")]
for step, (source, _) in enumerate(tuff):
    results = ["chiseled_tuff"] if step == 0 else []
    results += ["chiseled_tuff_bricks"]
    for block, stem in tuff[step:]:
        results += [block, *shapes(stem)]
    add([source], results)

# Copper gives four of everything, eight slabs.
for wax in ("", "waxed_"):
    for stage in ("", "exposed_", "weathered_", "oxidized_"):
        whole = wax + (stage + "copper" if stage else "copper_block")
        cut = wax + stage + "cut_copper"
        parts = [cut + "_slab", cut + "_stairs"]
        add([whole], [cut, *parts, wax + stage + "chiseled_copper", wax + stage + "copper_grate"])
        add([cut], [*parts, wax + stage + "chiseled_copper"])


def token(name):
    if name in OLD:
        return OLD[name]
    assert name in NEWER, name
    return name


def count(source, result):
    n = 2 if result.endswith("_slab") else 1
    if "copper" in source and "cut" not in source:
        n *= 4
    return n


lines = [f"{token(s)} {token(r)} {count(s, r)} {r}" for s, r in dict.fromkeys(RECIPES)]
(ROOT / "src/stonecut.txt").write_text("\n".join(lines) + "\n")
print(len(lines), "recipes")
