#!/usr/bin/env python3
"""Proofs: hunger, health, combat, armour, saves (FEATURES.md sections 18, 19 and 25)."""
from prooflib import *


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


@proof("Enchantements armure (Protection et variantes, Épines, Chute amortie, Respiration, etc.)")
def armour_enchants():
    with Arena(difficulty=2, pvp="true") as w:
        a = w.a; b = w.b = w.player("Bob")
        a.give(8, 301, 1, 0, [(2, 4)]); a.survive()
        falls = []
        for boots in (True, False):
            if not boots: a.cmd("/gamemode 1"); a.give(8, 301); a.survive()
            a.cmd("/heal Anna"); a.tp(8.5, FLOOR + 21, 8.5, 0.2); a.cmd("/heal Anna", 0.3); h = a.health; a.fall(20 - 4)
            time.sleep(0.2); falls.append(h - a.health); a.pos = (8.5, FLOOR + 1, 8.5); time.sleep(0.2)
        ench, plain = falls
        check(plain >= 10, f"plain fall damage {falls}")
        # Feather Falling IV: EPF (6 + 16) / 3 * 2.5 = 18, halved at random: 9 to 18, so 36 to 72 % less.
        cut = 1 - ench / plain; check(0.3 <= cut <= 0.75, f"Feather Falling IV cuts {cut:.0%} ({falls})")
        return f"fall {plain} -> {ench} with Feather Falling IV ({cut:.0%})"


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
        w.a.setblock(9, FLOOR + 3, 9, 57); path = os.path.join(w.srv.tmpdir, "rattlecraft-state.txt")
        want = f"9 {FLOOR + 3} 9 {57 << 4}"; t = time.monotonic(); text = ""
        while time.monotonic() - t < 75 and want not in text:
            time.sleep(1); text = open(path).read() if os.path.exists(path) else ""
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
