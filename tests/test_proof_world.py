#!/usr/bin/env python3
"""Live proofs of overworld generation: biomes, vegetation, underground, structures.

Every coordinate below is a chunk of the proof seed (424242) that holds what its
proof describes.
"""
import time
from collections import Counter

from prooflib import Arena, check, main, proof

AIR, STONE, GRASS, DIRT, WATER_F, WATER, LAVA_F, LAVA, SAND, LOG, LEAVES = 0, 1, 2, 3, 8, 9, 10, 11, 12, 17, 18
PLANTS = {0, 17, 18, 31, 32, 37, 38, 39, 40, 78, 99, 100, 106, 161, 162, 175}


class Land:
    """The generated chunks around one chunk, as the client received them."""

    def __init__(self, a, cx, cz, around=1):
        want = [(cx + dx, cz + dz) for dx in range(-around, around + 1) for dz in range(-around, around + 1)]
        a.tp(cx * 16 + 8.5, 200, cz * 16 + 8.5, 0.2)
        a.wait_until(lambda c: all(k in c.chunks for k in want), 20)
        check(all(k in a.chunks for k in want), f"chunks around {(cx, cz)} never arrived")
        self.cx, self.cz, self.around = cx, cz, around
        self.cells, biomes = {}, {}
        for key in want:
            ch = a.chunks[key]
            raw = memoryview(ch["blocks_raw"]).cast("H")
            column = [0] * (16 * 256 * 16)
            for i, sec in enumerate(ch["sec_ys"]):
                column[sec * 4096:sec * 4096 + 4096] = raw[i * 4096:(i + 1) * 4096]
            self.cells[key] = column
            biomes[key] = ch["biomes"]
        self.biomes = biomes

    def state(self, x, y, z):
        column = self.cells.get((x // 16, z // 16))
        return column[y * 256 + (z % 16) * 16 + x % 16] if column and 0 <= y < 256 else 0

    def id(self, x, y, z):
        return self.state(x, y, z) >> 4

    def columns(self):
        for cx, cz in self.cells:
            for dz in range(16):
                for dx in range(16):
                    yield cx * 16 + dx, cz * 16 + dz

    def biome(self, x, z):
        return self.biomes[(x // 16, z // 16)][(z % 16) * 16 + x % 16]

    def top(self, x, z, skip=PLANTS):
        for y in range(140, 0, -1):
            if self.id(x, y, z) not in skip:
                return self.id(x, y, z), y
        return 0, 0

    def surface(self):
        tops = [self.top(x, z) for x, z in self.columns()]
        return Counter(b for b, _ in tops), [y for _, y in tops], len(tops)

    def count(self):
        """(id, meta) of every block, and the positions of each id."""
        total = Counter()
        for column in self.cells.values():
            for st, n in Counter(column).items():
                if st:
                    total[(st >> 4, st & 15)] += n
        return total

    def find(self, bid, meta=None, low=0, high=160):
        out = []
        for (cx, cz), column in self.cells.items():
            for i in range(low * 256, high * 256):
                st = column[i]
                if st >> 4 == bid and (meta is None or st & 15 == meta):
                    out.append((cx * 16 + i % 16, i // 256, cz * 16 + i // 16 % 16))
        return out


def world(**props):
    return Arena(size=4, view_distance=3, **props)


def ids(total, bid):
    return sum(n for (b, _), n in total.items() if b == bid)


def biome_share(land, *wanted):
    cols = list(land.columns())
    return sum(land.biome(x, z) in wanted for x, z in cols) / len(cols)


@proof("Biome plaines")
def plains():
    with world() as w:
        land = Land(w.a, 3, 2)
        check(biome_share(land, 1) > 0.9, "not a plain")
        top, heights, n = land.surface()
        check(top[GRASS] > n * 0.9, f"a plain is covered in grass: {top.most_common(4)}")
        ground = sorted(heights)
        low, high = ground[n // 20], ground[n - n // 20]
        check(high - low <= 14, f"a plain is flat: {low}..{high}")
        total = land.count()
        flowers = ids(total, 37) + ids(total, 38)
        check(total[(31, 1)] >= 40 and flowers >= 5, f"tall grass {total[(31, 1)]}, flowers {flowers}")
        check(ids(total, LOG) < 80, f"trees are rare on a plain: {ids(total, LOG)} logs")
        return f"{top[GRASS]}/{n} grass columns, {total[(31, 1)]} tall grass, {flowers} flowers, {ids(total, LOG)} logs"


@proof("Biome forêt")
def forest():
    with world() as w:
        land = Land(w.a, 33, -21)
        check(biome_share(land, 4) > 0.9, "not a forest")
        total = land.count(); top, _, n = land.surface()
        oak, birch = total[(LOG, 0)], total[(LOG, 2)]
        check(oak >= 60 and birch >= 5 and oak > birch * 2, f"a forest is mostly oak with some birch: {oak} / {birch}")
        check(ids(total, LEAVES) >= 800, f"no canopy: {ids(total, LEAVES)} leaves")
        check(top[GRASS] > n * 0.7, f"forest floor: {top.most_common(3)}")
        return f"{oak} oak and {birch} birch logs, {ids(total, LEAVES)} leaves on grass"


@proof("Terrain sans blocs impossibles")
def sound_terrain():
    with world() as w:
        stuck = loose = hanging = air = deep = 0
        for cx, cz in ((9, -6), (-41, 8), (-18, 8), (3, 2)):
            land = Land(w.a, cx, cz)
            for x, z in land.columns():
                inner = 0 < x - (cx - 1) * 16 < 47 and 0 < z - (cz - 1) * 16 < 47
                for y in range(1, 100):
                    b = land.id(x, y, z)
                    if y < 50:
                        deep += 1
                        air += b == AIR
                    if b in (SAND, 13):
                        loose += land.id(x, y - 1, z) in (AIR, WATER_F, WATER)
                    elif b == WATER:
                        hanging += land.id(x, y - 1, z) == AIR
                    elif b == 81 and inner:
                        stuck += any(land.id(x + i, y, z + j) != AIR for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        share = 100 * air / deep
        check(stuck == 0, f"{stuck} cactus touch a block")
        check(loose <= 10, f"{loose} sand or gravel blocks hang over nothing")
        check(hanging <= 25, f"{hanging} water sources hang over air")
        check(share < 9, f"{share:.1f}% of the underground is open (vanilla: about 4%)")
        return f"{stuck} stuck cactus, {loose} loose sand or gravel, {hanging} hanging water, {share:.1f}% air under y=50"


@proof("Biome désert")
def desert():
    with world() as w:
        land = Land(w.a, 9, -6)
        check(biome_share(land, 2) > 0.9, "not a desert")
        total = land.count(); top, _, n = land.surface()
        check(top[SAND] > n * 0.85 and top[GRASS] == 0, f"desert surface: {top.most_common(4)}")
        cactus, bushes = ids(total, 81), ids(total, 32)
        check(ids(total, 24) >= 500 and cactus >= 5 and bushes >= 5, f"sandstone {ids(total, 24)}, cactus {cactus}, dead bushes {bushes}")
        check(ids(total, LOG) == 0 and ids(total, 31) == 0, "nothing green grows in a desert")
        return f"{top[SAND]}/{n} sand columns on sandstone, {cactus} cactus blocks, {bushes} dead bushes"


@proof("Autres biomes vanilla (taïga, jungle, marais, savane, mesa, neige, champignons, extrême…)")
def other_biomes():
    seen = []
    with world() as w:
        def visit(name, at, biomes, ok):
            land = Land(w.a, *at)
            check(biome_share(land, *biomes) > 0.9, f"{name}: wrong biome at {at}")
            total = land.count()
            check(ok(land, total), f"{name} at {at} lacks its own ground or plants")
            seen.append(name)

        visit("taiga", (21, 75), [5], lambda l, t: t[(LOG, 1)] >= 100 and t[(31, 2)] >= 20 and t[(LOG, 0)] == 0)
        visit("jungle", (-5, -145), [21], lambda l, t: t[(LOG, 3)] >= 200 and ids(t, 103) >= 1)
        visit("swamp", (-7, 42), [6], lambda l, t: ids(t, 111) >= 10 and ids(t, 106) >= 20 and t[(38, 1)] >= 1 and ids(t, LOG) >= 10)
        visit("savanna", (-4, -6), [35], lambda l, t: t[(162, 0)] >= 20 and t[(161, 0)] >= 100)
        visit("mesa", (-254, 122), [37, 39], lambda l, t: ids(t, 172) + ids(t, 159) >= 2000 and ids(t, GRASS) == 0)
        visit("snow", (-35, 166), [12, 11], lambda l, t: ids(t, 78) >= 500 and ids(t, 79) >= 100)
        visit("mushroom island", (42, 299), [14], lambda l, t: ids(t, 110) >= 1500 and ids(t, 99) + ids(t, 100) >= 100 and ids(t, LOG) == 0)
        visit("extreme hills", (30, 32), [3], lambda l, t: ids(t, 129) >= 10 and max(l.surface()[1]) >= 90)
    return f"{len(seen)} biomes with their own ground and plants: {', '.join(seen)}"


@proof("Transitions de biomes, température/humidité par biome")
def transitions():
    with world() as w:
        coast = Land(w.a, 0, 0, 2)
        here = Counter(coast.biome(x, z) for x, z in coast.columns())
        check(here[1] and here[16] and here[7], f"plains, beach and river should meet here: {here}")
        beach = [coast.top(x, z) for x, z in coast.columns() if coast.biome(x, z) == 16]
        sandy = sum(b in (SAND, WATER) for b, _ in beach) / len(beach)
        check(sandy > 0.9, f"a beach is sand against the water: {sandy:.2f}")
        valley = Land(w.a, 5, 10)
        river = [valley.top(x, z) for x, z in valley.columns() if valley.biome(x, z) == 7]
        check(river, "no river here")
        wet = sum(b == WATER for b, _ in river) / len(river)
        check(wet > 0.4, f"a river carries water: {wet:.2f}")
        cold = Land(w.a, -35, 166)
        frozen = sum(cold.top(x, z, skip=PLANTS - {78})[0] in (78, 79) for x, z in cold.columns())
        warm = Land(w.a, 9, -6)
        check(frozen > 1000 and ids(warm.count(), 78) + ids(warm.count(), 79) == 0, f"cold froze {frozen} columns")
    return f"beaches {sandy:.0%} sand, rivers {wet:.0%} water, {frozen} frozen columns in the cold and none in the desert"


@proof("Autres arbres (épicéa, jungle, acacia, chêne noir)")
def other_trees():
    with world() as w:
        out = []
        for name, at, log, leaf in [("spruce", (21, 75), (LOG, 1), (LEAVES, 1)), ("jungle", (-5, -145), (LOG, 3), (LEAVES, 3)),
                                    ("acacia", (-4, -6), (162, 0), (161, 0)), ("dark oak", (36, 13), (162, 1), (161, 1))]:
            total = Land(w.a, *at).count()
            check(total[log] >= 20 and total[leaf] >= 100, f"{name}: {total[log]} logs, {total[leaf]} leaves")
            out.append(f"{name} {total[log]}/{total[leaf]}")
    return "logs/leaves of each: " + ", ".join(out)


@proof("Autres fleurs/plantes (tulipes, orchidée, buissons, fougères…)")
def plants():
    with world() as w:
        tulips = Land(w.a, 3, 2).count()
        meadow = sum(tulips[(38, m)] for m in (3, 4, 5, 6, 7, 8))
        orchids = Land(w.a, -7, 42).count()[(38, 1)]
        bushes = ids(Land(w.a, 9, -6).count(), 32)
        ferns = Land(w.a, 21, 75).count()[(31, 2)]
        woods = Land(w.a, 33, -21)
        tall = [p for p in woods.find(175) if woods.state(*p) & 8 == 0]
        check(meadow >= 3 and orchids >= 3 and bushes >= 5 and ferns >= 20, f"{meadow} {orchids} {bushes} {ferns}")
        check(len(tall) >= 5 and all(woods.state(x, y + 1, z) >> 4 == 175 and woods.state(x, y + 1, z) & 8 for x, y, z in tall),
              "double plants need both halves")
    return f"{meadow} plains flowers, {orchids} blue orchids, {bushes} dead bushes, {ferns} ferns, {len(tall)} two-block flowers"


def pockets(land, low=10, high=50):
    """Sizes of the connected underground air pockets."""
    free = set(land.find(AIR, low=low, high=high))
    sizes = []
    while free:
        stack = [free.pop()]; size = 1
        while stack:
            x, y, z = stack.pop()
            for n in ((x + 1, y, z), (x - 1, y, z), (x, y + 1, z), (x, y - 1, z), (x, y, z + 1), (x, y, z - 1)):
                if n in free:
                    free.remove(n); stack.append(n); size += 1
        sizes.append((size))
    return sorted(sizes, reverse=True)


@proof("Grottes (bruit 3D)")
def caves():
    with world() as w:
        found = []
        for at in [(20, 20), (-20, -20), (-8, 10)]:
            sizes = pockets(Land(w.a, *at))
            check(sizes and sizes[0] >= 500, f"no cave system at {at}: {sizes[:5]}")
            found.append(sizes[0])
    return f"connected caves of {', '.join(map(str, found))} blocks under three places"


@proof("Ravins, mines abandonnées")
def ravines_and_mines():
    with world() as w:
        land = Land(w.a, 2, -14, 1)
        best = (0, None)
        for x, z in land.columns():
            run = 0
            for y in range(20, 64):
                run = run + 1 if land.id(x, y, z) == AIR else 0
                if run > best[0]:
                    best = (run, (x, y, z))
        check(best[0] >= 25, f"no ravine: deepest drop {best}")
        x, y, z = best[1]
        width = sum(land.id(x + d, y - 12, z) == AIR for d in range(-6, 7))
        mine = Land(w.a, 2, -7)
        rails, fences, planks, webs = (len(mine.find(b, high=50)) for b in (66, 85, 5, 30))
        check(rails >= 5 and fences >= 4 and planks >= 10 and webs >= 1, f"mine: {rails} rails {fences} fences {planks} planks {webs} webs")
    return f"a ravine drops {best[0]} blocks at {best[1]} (width {width}); a mine holds {rails} rails, {fences} fences, {planks} planks, {webs} cobwebs"


@proof("Minerai d'émeraude")
def emeralds():
    with world() as w:
        hills = Land(w.a, 30, 32).find(129)
        flat = Land(w.a, 3, 2).find(129)
        check(len(hills) >= 10 and not flat, f"{len(hills)} in the hills, {len(flat)} on the plain")
        check(all(y <= 32 for _, y, _ in hills), f"emerald above y=32: {max(y for _, y, _ in hills)}")
    return f"{len(hills)} emerald ores under the extreme hills (all below y=33), none under plains"


def residents(a, kind, at, reach=40):
    x, z = at[0] * 16 + 8, at[1] * 16 + 8
    return [m for m in a.mobs(kind) if abs(m["x"] - x) <= reach and abs(m["z"] - z) <= reach]


@proof("Villages")
def villages():
    with world() as w:
        a = w.a; out = []
        for name, at, wall in [("plains", (-27, 41), 5), ("desert", (10, 5), 24)]:
            land = Land(a, *at)
            total = land.count()
            crops, doors = ids(total, 59), ids(total, 64)
            check(crops >= 36 and doors == 12 and ids(total, wall) >= 40, f"{name}: crops {crops}, doors {doors}, walls {ids(total, wall)}")
            # Walk from each door to the central road, including chunk seams.
            cx, cz = at[0] * 16 + 8, at[1] * 16 + 8
            check(land.find(47) and land.find(61) and land.find(35, 14), f"{name}: missing library, forge or market")
            check(any(x == cx and z == cz for x, _, z in land.find(9, low=64)), f"{name}: dry well")
            for x, y, z in land.find(64):
                if land.state(x, y, z) & 8:
                    continue
                check(land.state(x, y + 1, z) == (64 << 4) + 8, f"{name}: incomplete door")
                step = 1 if z < cz else -1
                for pz in range(z + step, cz + step, step):
                    check(land.id(x, y - 1, pz) in (4, 13, 24), f"{name}: missing path at {x},{y-1},{pz}")
                    check(land.id(x, y, pz) == land.id(x, y + 1, pz) == 0, f"{name}: blocked path at {x},{y},{pz}")
            check(a.wait_until(lambda c: len(residents(c, 120, at)) >= 4, 6), f"{name}: villagers {len(residents(a, 120, at))}")
            out.append(f"{name}: {crops} crops, {doors} door halves, {len(residents(a, 120, at))} villagers")
    return "; ".join(out)


def loot(a, pos):
    """Open the chest at pos and count what lies in it."""
    a.tp(pos[0] + .5, pos[1] + 1, pos[2] + .5, 0.6)
    a.open(pos, "minecraft:chest")
    stacks = [s for s in a.win[2][:27] if s[0] > 0]
    a.close_window()
    return len(stacks)


@proof("Temples (désert, jungle), hutte de sorcière")
def temples():
    with world() as w:
        a = w.a
        sandy = Land(a, -19, -12)
        tnt, chests = sandy.find(46), sandy.find(54, high=60)
        check(len(tnt) == 9 and len(chests) == 4 and sandy.find(159), f"desert temple: {len(tnt)} TNT, {len(chests)} chests")
        items = loot(a, chests[0])
        check(items >= 1, "the temple chest is empty")
        jungle = Land(a, 4, -149)
        hooks, strings, chest = jungle.find(131), jungle.find(132), jungle.find(54)
        check(len(hooks) == 2 and len(strings) >= 3 and chest and len(jungle.find(48)) >= 100,
              f"jungle temple: {len(hooks)} hooks, {len(strings)} wires, {len(chest)} chests")
        hut = Land(a, 52, 6)
        check(hut.find(118) and len(hut.find(5, high=80)) >= 40, "no witch hut")
        check(a.wait_until(lambda c: residents(c, 66, (52, 6)), 6), "nobody lives in the hut")
    return f"desert temple (9 TNT, 4 chests, {items} loot stacks), jungle temple with tripwire, witch hut with its witch"


@proof("Donjons (spawner + coffres)")
def dungeon():
    with Arena(size=4, view_distance=3, spawn_monsters="true", difficulty=2) as w:
        a = w.a
        land = Land(a, -5, 1)
        cages, chests, mossy = land.find(52, high=50), land.find(54, high=50), land.find(48, high=50)
        check(len(cages) == 1 and len(chests) == 2 and len(mossy) >= 10, f"{len(cages)} spawner, {len(chests)} chests, {len(mossy)} mossy")
        since = time.monotonic()          # the cage wakes as soon as someone is near
        items = loot(a, chests[0])
        check(items >= 1, "dungeon chest is empty")
        x, y, z = cages[0]
        a.tp(x + 2.5, y, z + .5, 0.2); a.survive(); a.cmd("/effect Anna resistance 60 4")
        near = lambda c: [m for m in c.mobs(54, since=since) if abs(m["x"] - x) < 8 and abs(m["z"] - z) < 8]
        check(a.wait_until(near, 25), "the spawner never produced a zombie")
        born = len(near(a))
    return f"one spawner and two chests ({items} stacks) in mossy cobblestone at y={y}; {born} zombie(s) born from the cage"


@proof("Forteresse (stronghold) et portail de l'End")
def stronghold():
    with world() as w:
        a = w.a
        land = Land(a, 18, 37)
        frames, cages = sorted(land.find(120)), land.find(52, high=50)
        check(len(frames) == 12 and cages, f"{len(frames)} frames, {len(cages)} spawners")
        y = frames[0][1]
        xs, zs = [f[0] for f in frames], [f[2] for f in frames]
        inside = [(x, y, z) for x in range(min(xs) + 1, max(xs)) for z in range(min(zs) + 1, max(zs))]
        check(len(inside) == 9, f"the ring surrounds {len(inside)} cells")
        a.tp(min(xs) - 1.5, y + 2, min(zs) - 1.5, 0.3); a.give(36, 381, 16); a.hold(0)
        for i, f in enumerate(frames):
            a.tp(f[0] + .5, y + 2, f[2] + .5, 0.15)
            a.use(*f, 1, (381, 16 - i, 0, b"")); time.sleep(0.15)
        portal = lambda c: all(c.block(*p)[0] == 119 for p in inside)
        check(a.wait_until(portal, 4), f"the portal stays closed: {[a.block(*p) for p in inside][:4]}")
        a.tp(inside[4][0] + .5, y + .2, inside[4][2] + .5, 1.5)
        check(a.wait_until(lambda c: c.dim == 1, 6), f"stepping in leads nowhere: dimension {a.dim}")
    return f"12 frames at y={y} by a silverfish spawner; twelve eyes open a 3x3 portal that leads to the End"


@proof("Monument océanique")
def monument():
    with world() as w:
        a = w.a
        land = Land(a, -26, 6)
        total = land.count()
        check(ids(total, 168) >= 400 and ids(total, 169) >= 4 and ids(total, 41) == 8 and ids(total, 19) >= 1,
              f"prismarine {ids(total, 168)}, lanterns {ids(total, 169)}, gold {ids(total, 41)}, sponge {ids(total, 19)}")
        gold = land.find(41)[0]
        check(land.id(gold[0], 60, gold[2]) == WATER, "a monument sits under the sea")
        check(a.wait_until(lambda c: len(residents(c, 68, (-26, 6))) >= 7, 8), f"guardians: {len(residents(a, 68, (-26, 6)))}")
        elders = [m for m in residents(a, 68, (-26, 6)) if a.ents[m["eid"]].get("meta", {}).get(16, 0) & 4]
        check(len(elders) == 3, f"{len(elders)} elder guardians")
    return f"{ids(total, 168)} prismarine under water, 8 gold blocks, 3 elder guardians and their escort"


@proof("Puits du désert, igloo (1.9+, hors 1.8.9)")
def desert_well():
    with world() as w:
        land = Land(w.a, 164, -4)
        check(biome_share(land, 2, 17) > 0.3, "not a desert")
        water = [p for p in land.find(WATER, low=55, high=90)]
        slabs = land.find(44, 1, low=55, high=90)
        check(len(water) >= 5 and len(slabs) >= 9 and len(land.find(24, low=55, high=90)) >= 20,
              f"well: {len(water)} water, {len(slabs)} sandstone slabs")
    return f"a sandstone well with {len(water)} water blocks and {len(slabs)} sandstone slabs (1.8.9 has no igloo)"


def pool(land, fluid, y):
    cells = set(land.find(fluid, low=y, high=y + 1))
    best = 0
    while cells:
        stack = [cells.pop()]; size = 1
        while stack:
            x, _, z = stack.pop()
            for n in ((x + 1, y, z), (x - 1, y, z), (x, y, z + 1), (x, y, z - 1)):
                if n in cells:
                    cells.remove(n); stack.append(n); size += 1
        best = max(best, size)
    return best


@proof("Lacs de lave de surface/souterrains")
def lava_lakes():
    with world() as w:
        top = Land(w.a, 4, 4)
        surface = [p for p in top.find(LAVA, low=60, high=110)]
        check(surface and pool(top, LAVA, surface[0][1]) >= 9, f"no lava lake in the open: {len(surface)}")
        sky = sum(top.id(x, y + 1, z) == AIR for x, y, z in surface)
        check(sky >= 9, "the surface lake is not open to the sky")
        deep = Land(w.a, -2, -1)
        layers = Counter(y for _, y, _ in deep.find(LAVA, low=10, high=52))
        level = max(layers, key=lambda y: pool(deep, LAVA, y))
        check(pool(deep, LAVA, level) >= 12, f"no underground lake: {layers}")
    return f"a {pool(top, LAVA, surface[0][1])}-block lake at the surface (y={surface[0][1]}) and one of {pool(deep, LAVA, level)} underground (y={level})"


@proof("Sources d'eau/lave dans les grottes")
def springs():
    with world() as w:
        a = w.a
        land = Land(a, 20, 20)
        found = []
        for x, y, z in land.find(WATER, 0, low=9, high=56) + land.find(WATER_F, 0, low=9, high=56):
            around = [(x + 1, y, z), (x - 1, y, z), (x, y, z + 1), (x, y, z - 1)]
            opening = [p for p in around if land.id(*p) in (AIR, WATER_F)]
            if len(opening) == 1 and sum(land.id(*p) == STONE for p in around) == 3 and land.id(x, y + 1, z) == STONE:
                found.append(((x, y, z), opening[0]))
        check(len(found) >= 3, f"{len(found)} springs in the cave walls")
        time.sleep(2.0)
        running = sum(a.block(*out)[0] in (WATER_F, WATER) for _, out in found)
        check(running >= len(found) // 2 and running >= 2, f"only {running} of {len(found)} springs run")
    return f"{len(found)} water springs set in cave walls, {running} of them pouring into the cave"


@proof("Types de monde (plat, amplifié, grandes biomes, personnalisé)")
def world_types():
    def measure(**props):
        with world(**props) as w:
            land = Land(w.a, 6, 6, 2)
            biomes = Counter(land.biome(x, z) for x, z in land.columns())
            return [y for _, y in [land.top(x, z, skip=PLANTS | {WATER, WATER_F}) for x, z in land.columns()]], biomes

    normal, normal_b = measure()
    flat, _ = measure(level_type="FLAT")
    tall, _ = measure(level_type="AMPLIFIED")
    wide, wide_b = measure(level_type="LARGEBIOMES")
    custom, _ = measure(level_type="CUSTOMIZED")
    check(len(set(flat)) == 1, f"flat is not flat: {sorted(set(flat))[:6]}")
    check(max(tall) > max(normal) + 30, f"amplified peaks at {max(tall)}, normal at {max(normal)}")
    check(wide != normal and len(wide_b) <= len(normal_b), f"large biomes: {len(wide_b)} against {len(normal_b)}")
    check(custom != normal and len(set(custom)) > 1, "customized changes nothing")
    return (f"flat at {flat[0]}, amplified up to {max(tall)} (normal {max(normal)}), "
            f"large biomes {len(wide_b)} biomes where normal has {len(normal_b)}, customized differs")


if __name__ == "__main__":
    main()
