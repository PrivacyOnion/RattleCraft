#!/usr/bin/env python3
"""Proofs: hunger, health, combat, armour, saves (FEATURES.md sections 18, 19 and 25)."""
from prooflib import *
import math
import struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _savefile import read_save

Y = FLOOR + 1


def drain(a, food, limit=20):
    """Lower hunger with the Hunger effect, then stop it."""
    a.cmd("/effect Anna hunger 60 60")
    a.wait_until(lambda c: c.food <= food, limit)
    a.cmd("/effect Anna clear"); time.sleep(0.2)
    check(a.food <= food, f"food is still {a.food}")


@proof("Faim qui baisse avec le temps")
def hunger_sprint():
    with Arena(size=12, difficulty=2) as w:
        a = w.a; a.survive(); a.action(3)
        x, z = 8.5, 8.5; dist = 0.0; end = time.monotonic() + 58
        while a.food == 20 and time.monotonic() < end:
            for dx, dz in ((10, 0), (0, 10), (-10, 0), (0, -10)):
                a.walk(a.pos[0] + dx / 2, a.pos[2] + dz / 2, speed=0.33); dist += 5
                if a.food < 20: break
        check(a.food == 19, f"food={a.food} after {dist} m of sprint")
        # 5 points of saturation, 4 exhaustion each, 0.1 per sprinted metre: 240 m. A dash is about that.
        near(dist, 240, 20, "metres sprinted before losing one food point")
        return f"food 20 -> 19 after {dist:.0f} m of sprint (vanilla 240)"


@proof("Saturation et épuisement vanilla")
def saturation():
    with Arena(difficulty=2) as w:
        a = w.a; a.survive()
        # Hunger 80 = 0.025 * 80 = 2 exhaustion per tick: one point every 2 ticks,
        # and the 5 points of saturation go first.
        t = time.monotonic(); a.chat("/effect Anna hunger 60 79")
        a.wait_until(lambda c: c.food == 19, 5); t19 = time.monotonic() - t
        a.wait_until(lambda c: c.food <= 9, 8); t9 = time.monotonic() - t
        check(a.food <= 9, f"food={a.food}")
        near((t9 - t19) / 10, 0.1, 0.03, "seconds per food point")
        near(t19, 0.6, 0.25, "seconds before the first food point (saturation first)")
        sat = [struct.unpack_from(">f", b, 5)[0] for pid, b in a.events if pid == 6]
        check(sat[0] == 5.0 and 0.0 in sat, f"saturation values {sat[:8]}")
        return f"saturation 5 -> 0 in {t19:.2f} s, then 1 food per {(t9 - t19) / 10:.2f} s"


@proof("Régénération si faim ≥ 18, dégâts de famine si faim = 0")
def regen_and_starve():
    with Arena(difficulty=3) as w:
        a = w.a; a.survive()
        a.fall(9); a.pos = (8.5, FLOOR + 1, 8.5)
        a.wait_until(lambda c: c.health < 20, 2)
        low = a.health; check(low < 19, f"no fall damage, health={low}")
        t = time.monotonic(); a.wait_until(lambda c: c.health >= low + 2, 12); dt = time.monotonic() - t
        check(a.health >= low + 2, f"no natural healing, health={a.health}")
        near(dt, 8, 2.6, "seconds for 2 health points (one per 4 s)")
        drain(a, 0)
        h = a.health; n = len(a.healths); t = time.monotonic()
        a.wait_until(lambda c: c.health <= h - 2, 14)
        check(a.health <= h - 2, f"no starvation, health {h} -> {a.health}, food={a.food}")
        near(time.monotonic() - t, 8, 2.6, "seconds for 2 points of starvation")
        return f"+2 health in {dt:.1f} s at full hunger; starvation {h} -> {a.health} at 0"


@proof("Manger pour restaurer la faim")
def eating():
    with Arena(difficulty=2) as w:
        a = w.a; a.give(36, 364, 3); a.give(37, 260, 3); a.survive(); drain(a, 8); f0 = a.food
        a.hold(0); a.use(); time.sleep(0.8)
        check(a.food == f0, f"food changed before the 1.6 s of eating: {a.food}")
        a.wait_until(lambda c: c.food > f0, 2.5)
        check(a.food == f0 + 8, f"steak: {f0} -> {a.food}, expected +8")
        check(a.count(364) == 2, f"steaks left {a.count(364)}")
        f1 = a.food; a.hold(1); a.use(); a.wait_until(lambda c: c.food > f1, 2.5)
        check(a.food == min(20, f1 + 4), f"apple: {f1} -> {a.food}, expected +4")
        return f"steak {f0}->{f1}, apple {f1}->{a.food}, one item used each"


@proof("Sprint conditionné par la faim")
def sprint_needs_food():
    with Arena(difficulty=2) as w:
        a = w.a; b = w.player("Bob"); b.tp(8.5, FLOOR + 1, 12.5); a.survive()
        flag = lambda: b.ents.get(a.eid, {}).get("meta", {}).get(0, 0) & 8
        a.action(3); a.wait_until(lambda c: flag(), 2); check(flag(), "sprint is not shown to the other player")
        a.action(4); a.wait_until(lambda c: not flag(), 2); check(not flag(), "sprint stop is not shown")
        drain(a, 6); a.action(3); time.sleep(0.6)
        check(not flag(), f"still sprinting with food={a.food}")
        return f"sprint shown at food 20, refused at food {a.food}"


@proof("Hardcore, régénération naturelle désactivable (gamerules)")
def hardcore_and_gamerule():
    with Arena(hardcore="true") as w:
        a = w.a
        gm = [b[4] for pid, b in a.events if pid == 1][0]
        check(gm & 8, f"join game mode byte {gm} has no hardcore bit")
        a.cmd("/gamerule naturalRegeneration false"); a.survive(); a.fall(9); a.pos = (8.5, FLOOR + 1, 8.5); time.sleep(0.3)
        h = a.health; check(h < 19, f"no fall damage, health={h}"); time.sleep(5.5)
        check(a.health == h, f"healed with naturalRegeneration=false: {h} -> {a.health}")
        a.cmd("/gamerule naturalRegeneration true"); a.wait_until(lambda c: c.health > h, 6)
        check(a.health > h, "no healing after turning the rule on again")
        a.cmd("/kill"); a.wait_until(lambda c: c.dead, 3); check(a.dead, "still alive after /kill"); a.respawn(); time.sleep(0.4)
        mode = [v for r, v in a.game_states if r == 3]; resp = [b[5] for pid, b in a.events if pid == 7]
        gone = a.closed_by_server
        check(gone or (mode and mode[-1] == 3) or (resp and resp[-1] & 7 == 3), f"can still play after a hardcore death (modes {mode}, respawn {resp})")
        return f"rule off: {h} for 5.5 s, on: healed; hardcore death ends the game"


def punch_bob(w, item=None, ench=None, crit=False, block=False, armor=()):
    """Damage Anna's hit does to Bob."""
    a, b = w.a, w.b
    b.cmd("/gamemode 1"); a.cmd("/gamemode 1")
    for s in (5, 6, 7, 8): b.give(s, -1)
    for s, it in armor: b.give(s, it)
    if item: a.give(36, item, 1, 0, ench)
    else: a.give(36, -1)
    a.hold(0); b.give(36, 276); b.hold(0)
    a.tp(8.5, FLOOR + 1, 8.5, 0.1); b.tp(8.5, FLOOR + 1, 10.5, 0.1)
    b.cmd("/heal Bob"); a.cmd("/gamemode 0"); b.cmd("/gamemode 0", 0.3); time.sleep(0.5)
    if block: b.use(); time.sleep(0.25)
    h = b.health; n = len(b.healths)
    if crit:
        a.ground = False; x, y, z = a.pos
        for dy in (0.42, 0.75, 1.0, 1.17, 1.25, 1.2, 1.1): a.pos = (x, y + dy, z); time.sleep(0.05)
    a.attack(b.eid); b.wait_until(lambda c: c.health < h, 1.0); got = h - b.health
    if crit: a.pos = (x, y, z); a.ground = True
    if block: b.release()
    time.sleep(0.5); b.pos = (8.5, FLOOR + 1, 10.5)
    return got


@proof("Dégâts selon l'arme, critiques, blocage à l'épée (1.8)")
def weapon_damage():
    with Arena(difficulty=2, pvp="true") as w:
        w.b = w.player("Bob"); out = {}
        for name, item, want in (("hand", None, 1), ("wood sword", 268, 5), ("diamond sword", 276, 8), ("iron axe", 258, 6), ("stone pickaxe", 274, 4)):
            out[name] = punch_bob(w, item); near(out[name], want, 0.01, name)
        out["critical"] = punch_bob(w, 267, crit=True); near(out["critical"], 10.5, 0.01, "iron sword critical (7 x 1.5)")
        out["blocked"] = punch_bob(w, 276, block=True); near(out["blocked"], 4.5, 0.51, "diamond sword on a blocking player ((1 + 8) / 2)")
        out["sharpness 5"] = punch_bob(w, 267, [(16, 5)]); near(out["sharpness 5"], 13.25, 0.01, "Sharpness V (7 + 6.25)")
        return str(out)


@proof("Armures : réduction de dégâts, durabilité")
def armour():
    with Arena(difficulty=2, pvp="true") as w:
        w.b = w.player("Bob"); out = {}
        full = [(5, 310), (6, 311), (7, 312), (8, 313)]
        for name, armor, pts in (("diamond", full, 20), ("iron", [(5, 306), (6, 307), (7, 308), (8, 309)], 15), ("leather chest", [(6, 299)], 3)):
            got = punch_bob(w, 276, armor=armor); want = 8 * (1 - pts * 0.04)
            near(got, want, 0.02, f"{name} ({pts} points)"); out[name] = round(got, 2)
        wear = w.b.inv[6][2]; check(wear >= 1, f"chestplate did not wear: {w.b.inv[6]}")
        return f"8 damage becomes {out}, chestplate wear {wear}"


LEATHER = (298, 299, 300, 301)


def dress(a, enchants=(), pieces=LEATHER):
    """Put four pieces on (slots 5 to 8), then go back to survival."""
    a.cmd("/gamemode 1")
    for i, item in enumerate(pieces):
        a.give(5 + i, item, 1, 0, list(enchants))
    a.survive()


def hurt_by(a, action, wait=0.7):
    """Full health, do something, return what was lost."""
    a.cmd("/heal Anna", 0.4); time.sleep(0.6); h = a.health
    action(); time.sleep(wait)
    return h - a.health


@proof("Enchantements armure (Protection et variantes, Épines, Chute amortie, Respiration, Affinité aquatique, Semelles givrées)")
def armour_enchants():
    with Arena(difficulty=2, pvp="true", size=14) as w:
        a = w.a; b = w.b = w.player("Bob"); got = []
        def both(name, enchant, action, at_least, wait=0.7):
            lost = []
            for ench in ((), ((enchant, 4),)):
                dress(a, ench)
                lost.append(sum(hurt_by(a, action, wait) for _ in range(3)))
            check(lost[0] > 0, f"{name}: no damage at all {lost}")
            cut = 1 - lost[1] / lost[0]
            check(cut >= at_least, f"{name}: cuts {cut:.0%} ({lost[0]:.1f} -> {lost[1]:.1f})")
            got.append(f"{name} -{cut:.0%}")

        # Protection: a sword hit from Bob.
        b.cmd("/gamemode 1"); b.tp(10.5, Y, 8.5); b.give(36, 267); b.hold(0); a.tp(8.5, Y, 8.5)
        both("Protection IV", 0, lambda: b.attack(a.eid), 0.3)
        # Projectile protection: a fully drawn bow.
        b.give(36, 261); b.hold(0)
        def arrow():
            b.look_at(8.5, Y + 1.0, 8.5); b.use(item=(261, 1, 0, b"")); time.sleep(1.15); b.release()
        both("Projectile Protection IV", 4, arrow, 0.35)
        # Fire protection: one second standing in fire.
        def fire():
            a.cmd("/setblock 8 101 8 51", 0.05); time.sleep(0.6); a.cmd("/setblock 8 101 8 0", 0.05)
            a.cmd("/setblock 8 101 8 9", 0.3); a.cmd("/setblock 8 101 8 0", 0.05)
        both("Fire Protection IV", 1, fire, 0.35, 0.3)
        # Blast protection: TNT three blocks away.
        def blast():
            a.cmd("/setblock 8 101 12 46", 0.1); a.cmd("/setblock 7 101 12 152", 0.1)
            time.sleep(4.3); a.cmd("/fill 4 101 9 12 104 15 0", 0.2); a.cmd("/fill 4 100 9 12 100 15 1", 0.2)
        both("Blast Protection IV", 3, blast, 0.35, 0.4)

        # Thorns: what hits the wearer gets hurt back.
        dress(a, ((7, 3),)); b.cmd("/gamemode 1"); b.tp(10.5, Y, 8.5); b.give(36, 267); b.hold(0)
        a.tp(8.5, Y, 8.5); b.survive(); b.cmd("/heal Bob", 0.4); time.sleep(0.5); h = b.health
        for _ in range(4):
            a.cmd("/heal Anna", 0.1); b.attack(a.eid); time.sleep(0.7)
        check(b.health < h, f"Thorns III x4: attacker still at {b.health} of {h}")
        got.append(f"Thorns returned {h - b.health:.0f}")

        # Respiration: two players under water, one with the helmet.
        for x in (3, 13):
            a.cmd(f"/fill {x - 1} 101 2 {x + 1} 103 4 20", 0.3); a.cmd(f"/fill {x} 101 3 {x} 102 3 9", 0.3)
        a.cmd("/gamemode 1"); a.give(5, 298, 1, 0, [(5, 3)]); b.cmd("/gamemode 1")
        for i in (5,): b.give(i, 298)
        a.tp(3.5, Y, 3.5); b.tp(13.5, Y, 3.5); a.survive(); b.survive()
        a.cmd("/heal Anna", 0.1); a.cmd("/heal Bob", 0.1); time.sleep(20)
        check(b.health < 20, f"no drowning after 20 s without enchant: {b.health}")
        check(a.health == 20, f"Respiration III wearer drowns: {a.health}")
        got.append(f"Respiration III dry after 20 s (other at {b.health:.0f})")

        # Aqua affinity: a diamond pickaxe underwater.
        times = []
        for ench in ((), ((6, 1),)):
            a.cmd("/gamemode 1"); a.give(5, 298, 1, 0, list(ench)); a.give(36, 278); a.hold(0)
            a.tp(3.5, Y, 3.5); a.cmd("/setblock 3 101 4 1", 0.2); a.survive(); a.cmd("/heal Anna", 0.1)
            a.mine((3, 101, 4), 0.6); times.append(a.block(3, 101, 4)[0] == 0)
        check(times == [False, True], f"broken after 0.6 s underwater, without then with: {times}")
        got.append("Aqua Affinity mines at dry speed")

        # Feather Falling.
        a.cmd("/gamemode 1"); a.give(5, -1); a.give(6, -1); a.give(7, -1); a.give(8, 301, 1, 0, [(2, 4)]); a.survive()
        falls = []
        for boots in (True, False):
            if not boots: a.cmd("/gamemode 1"); a.give(8, 301); a.survive()
            a.cmd("/heal Anna"); a.tp(8.5, Y + 20, 8.5, 0.2); a.cmd("/heal Anna", 0.3); h = a.health; a.fall(16)
            time.sleep(0.2); falls.append(h - a.health); a.pos = (8.5, Y, 8.5); time.sleep(0.6)
        cut = 1 - falls[0] / max(falls[1], 1)
        check(falls[1] >= 10 and 0.3 <= cut <= 0.75, f"Feather Falling IV cuts {cut:.0%} ({falls})")
        got.append(f"Feather Falling -{cut:.0%}")
        return ", ".join(got) + " (Frost Walker is 1.9, not in 1.8.9)"


@proof("Enchantements arc (Puissance, Frappe, Flamme, Infinité)")
def bow_enchants():
    with Arena(difficulty=2, pvp="true", size=14) as w:
        a = w.a; b = w.player("Bob")
        pushes = []
        def seen(pid, body, now, orig=b._more):
            if pid == 0x12 and dec_varint(body, 0)[0] == b.eid: pushes.append((now, body))
            orig(pid, body, now)
        b._more = seen
        a.tp(8.5, Y, 4.5); b.tp(8.5, Y, 10.5); b.survive()
        def shot(ench):
            a.cmd("/gamemode 1"); a.give(36, 261, 1, 0, ench); a.give(9, 262, 8); a.hold(0); a.survive()
            a.look_at(8.5, Y + 1.2, 10.5); b.cmd("/heal Bob", 0.4); time.sleep(0.6)
            h = b.health; n = len(pushes); a.use(item=(261, 1, 0, b"")); time.sleep(1.15); a.release(); time.sleep(0.6)
            vel = [struct.unpack(">hhh", body[-6:]) for _, body in pushes[n:]]
            push = max((math.hypot(v[0], v[2]) / 8000 for v in vel), default=0)
            return h - b.health, push, a.inv[9][1] if a.inv[9][0] == 262 else 0
        plain = shot([]); power = shot([(48, 5)]); punch = shot([(49, 2)]); infinity = shot([(51, 1)])
        flame = shot([(50, 1)]); after = b.health; time.sleep(3.5)
        check(plain[0] > 0 and plain[2] == 7, f"plain arrow: damage, push, arrows left {plain}")
        check(power[0] >= plain[0] * 1.6, f"Power V {power[0]} against {plain[0]}")
        check(punch[1] > plain[1] * 2, f"Punch II pushes {punch[1]:.2f} against {plain[1]:.2f}")
        check(infinity[2] == 8, f"Infinity used an arrow: {infinity[2]} left")
        check(b.health < after, f"Flame does not keep burning: {after} -> {b.health}")
        return (f"damage {plain[0]:.0f} -> {power[0]:.0f} with Power V, push {plain[1]:.1f} -> {punch[1]:.1f} with Punch II, "
                f"Infinity keeps 8 arrows, Flame burns {after - b.health:.0f} more")


@proof("Enchantements canne à pêche (Chance de la mer, Appât)")
def rod_enchants():
    with Arena(size=8) as w:
        a = w.a
        splashes = lambda since: [s for s in a.sound_log if s[0] >= since and s[1] == "random.splash"]
        # A stone bed under the pond, or the water pours down onto the flowers below.
        a.cmd("/fill 5 99 9 11 99 15 1", 0.4); a.cmd("/fill 6 100 10 10 100 14 9", 0.4); a.tp(8.5, Y, 8.5); a.look(0, 35)
        treasures = {261, 403, 346, 421, 329, 111}
        def fish(ench, casts, patience):
            a.cmd("/gamemode 1"); a.give(36, 346, 1, 0, ench); a.hold(0); waits = []; caught = []
            for _ in range(casts):
                a.cmd("/kill @e[type=Item]", 0.2); t = time.monotonic(); a.use(item=(346, 1, 0, b""))
                a.wait_until(lambda c: splashes(t), patience)
                waits.append(splashes(t)[0][0] - t if splashes(t) else patience)
                before = {e["eid"] for e in a.items()}; a.use(item=(346, 1, 0, b"")); time.sleep(1.5)
                caught += [e["meta"].get(10, EMPTY)[0] for e in a.items() if e["eid"] not in before]
                caught += [s[0] for k, s in enumerate(a.inv[:45]) if k != 36 and s[0] in treasures | {349}]
            return waits, caught
        # Lure 8 takes 800 ticks off the 100-900 wait; Luck 120 makes every catch a treasure.
        fast, loot = fish([(62, 8), (61, 120)], 4, 12)
        check(all(t < 7.5 for t in fast), f"Lure VIII waits {[round(t, 1) for t in fast]}")
        check(loot and all(i in treasures for i in loot), f"Luck of the Sea 100 catches {loot}")
        slow, _ = fish([], 3, 47)
        check(all(t >= 5.0 for t in slow) and sum(slow) / 3 > sum(fast) / 4 + 3, f"plain rod waits {[round(t, 1) for t in slow]}")
        return (f"bites after {sum(fast) / 4:.1f}s with Lure, {sum(slow) / 3:.1f}s without; "
                f"Luck of the Sea gives only treasure {sorted(set(loot))}")


@proof("Durabilité des items et casse")
def durability():
    with Arena() as w:
        a = w.a; x = 10
        for i in range(3): a.setblock(x + i, FLOOR + 1, 8, 3)
        a.give(36, 270, 1, 57); a.hold(0); a.survive(); wear = []
        for i in range(3):
            a.tp(x + i - 1.5, FLOOR + 1, 8.5, 0.15); a.mine((x + i, FLOOR + 1, 8), 1.0); time.sleep(0.2); wear.append(a.inv[36][:3])
        check(wear[0][2] == 58 and wear[1][2] == 59, f"wear after each block {wear}")
        check(wear[2][0] == -1, f"the pickaxe did not break at 60 uses: {wear}")
        z = a.summon("Pig", 90); a.cmd("/gamemode 1"); a.give(36, 268); a.survive(); a.look_at(z["x"], z["y"], z["z"])
        a.attack(z["eid"]); time.sleep(0.4)
        check(a.inv[36][2] == 1, f"sword wear after one hit {a.inv[36][:3]}")
        return f"pickaxe {wear}, sword wear 1 after a hit"


# ---------------------------------------------------------------- saves
@proof("Arrêt propre avec sauvegarde finale garantie")
def save_on_stop():
    with Arena() as w:
        w.a.setblock(9, FLOOR + 3, 9, 57); time.sleep(0.4); w.restart()
        a = w.player("Anna"); a.tp(8.5, FLOOR + 1, 8.5)
        check(a.block(9, FLOOR + 3, 9)[0] == 57, f"block after SIGTERM and restart: {a.block(9, FLOOR + 3, 9)}")
        return "block placed 0.4 s before SIGTERM is back, without /save-all"


@proof("Autosave périodique si modifications")
def autosave():
    with Arena() as w:
        w.a.setblock(9, FLOOR + 3, 9, 57)
        want = f"9 {FLOOR + 3} 9 {57 << 4}"; t = time.monotonic(); text = ""
        while time.monotonic() - t < 75 and want not in text:
            time.sleep(1); text = read_save(w.srv.tmpdir)
        check(want in text, "block not in the save file after 75 s")
        dt = time.monotonic() - t; w.srv.proc.kill(); w.srv.proc.wait(); w.srv.log_f.close()
        for p in w.players: p.close()
        w.srv.start(); a = w.player("Anna"); a.tp(8.5, FLOOR + 1, 8.5)
        check(a.block(9, FLOOR + 3, 9)[0] == 57, "block lost after a kill -9")
        return f"saved by itself after {dt:.0f} s and still there after kill -9"


@proof("Sauvegarde de l'heure du monde, météo, gamerules")
def save_world():
    with Arena() as w:
        a = w.a; a.cmd("/gamerule keepInventory true"); a.cmd("/gamerule doDaylightCycle false"); a.cmd("/time set 15000"); a.cmd("/weather rain", 0.4)
        w.restart(); a = w.player("Anna"); time.sleep(1.2)
        t = [struct.unpack(">qq", b[:16])[1] for pid, b in a.events if pid == 3][-1]
        near(abs(t) % 24000, 15000, 40, "time of day after restart")
        check(any(r == 2 or (r == 7 and v > 0) for r, v in a.game_states), f"no rain after restart: {a.game_states}")
        rule = " ".join(a.cmd("/gamerule keepInventory", 0.4)); check("true" in rule, f"gamerule after restart: {rule}")
        return f"time {abs(t)}, rain and keepInventory=true are back"


@proof("Sauvegarde des coffres/conteneurs, panneaux, tile entities")
def save_tiles():
    with Arena() as w:
        a = w.a; c = (9, FLOOR + 1, 9); s = (7, FLOOR + 1, 10); f = (10, FLOOR + 1, 7)
        a.setblock(*c, 54, 2); a.setblock(*s, 63, 0); a.setblock(*f, 61, 2); time.sleep(0.3)
        a.give(36, 264, 7); a.give(37, 276, 1, 5, [(16, 3)]); a.give(38, 265, 9)
        a.open(c, "chest"); a.click(54); a.click(3); a.click(55); a.click(4); a.close_window()
        a.open(f, "furnace"); a.click(32); a.click(2); a.close_window()
        a.update_sign(*s, [json.dumps({"text": t}) for t in ("un", "deux \"x\"", "trois", "quatre")]); time.sleep(0.3)
        w.restart(); a = w.player("Anna"); a.tp(8.5, FLOOR + 1, 8.5)
        v = a.open(c, "chest")[2]; got = [x[:3] for x in v[:27] if x[0] > 0]
        check((264, 7, 0) in got and (276, 1, 5) in got, f"chest after restart {got}")
        sword = [x for x in v if x[0] == 276][0]; check(b"ench" in sword[3], "the sword lost its enchantment"); a.close_window()
        text = " ".join(a.signs.get(s, [])); check("deux" in text and "quatre" in text, f"sign after restart: {a.signs.get(s)}")
        return f"chest {got} with enchantment, sign {text!r}"


@proof("Sauvegarde des mobs/entités")
def save_mobs():
    with Arena() as w:
        a = w.a; a.summon("Cow", 92); a.summon("Zombie", 54); a.tp(4.5, FLOOR + 1, 4.5); a.summon("Villager", 120); time.sleep(0.4)
        a.give(36, 264, 5); a.hold(0); a.survive(); a.dig(3, 0, 0, 0, 0); time.sleep(0.7)
        w.restart(); a = w.player("Anna"); a.tp(8.5, FLOOR + 1, 8.5); time.sleep(0.8)
        kinds = sorted(e["kind"] for e in a.mobs()); check({92, 120} <= set(kinds) and 54 in kinds, f"mobs after restart {kinds}")
        return f"mob kinds after restart {kinds}"


if __name__ == "__main__":
    main()
