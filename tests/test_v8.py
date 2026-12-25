#!/usr/bin/env python3
"""
Faux client Minecraft 1.8.9 (protocole 47) - tests du serveur AURA-Rattle v8.

Usage : python3 test_v8.py [port]        (defaut : 25566)

Reutilise les helpers de test_v4.py (Client, PacketConn, parseurs, step,
RESULTS ; le port en argument est lu par test_v4 a l'import). Deux clients :
A = acteur, B = observateur (preuve du selecteur @a).

Couverture v8, chaque test independant (PASS/FAIL, exception = FAIL de ce
test seulement, timeouts courts de 2 a 4 s) :
  - statut (protocole 47) + ping/pong
  - login A (+ chunks) et plugin bienvenue (hook join, plugins/bienvenue.txt)
  - login B (observateur)
  - /scoreboard objectives add      -> paquet 0x3B (nom, mode 0)
    /scoreboard objectives setdisplay sidebar -> paquet 0x3D (slot 1)
    /scoreboard players set <A> <obj> 42      -> paquet 0x3C (entree, valeur)
  - /team add <equipe>              -> paquet 0x3E (mode 0)
    /team join <equipe> <A>         -> paquet 0x3E (mode 3, membre A ;
                                       mode 0 avec membre accepte, ancien format)
  - selecteur prudent : /tp @a vers la position actuelle de A (personne ne
    bouge vraiment), preuve = B recoit aussi un Position And Look 0x08
  - /summon Wither -> Spawn Mob 0x0F type 64, puis Entity Metadata 0x1C
    du meme eid (sante index 6 float = barre de boss 1.8)
  - /summon Horse -> Spawn Mob 0x0F type 100 (repli EnderDragon type 63)
  - pose d'un rail (item 66) sur un support en pierre -> Block Change 0x23
    id 66, puis pose d'un wagonnet (item 328) sur le rail -> Spawn Object
    0x0E type 10 (repli /vehicle cart si la pose ne donne rien)
  - craft planches de bouleau : buche 17 meta 2 en grille 2x2 -> resultat
    (5, x4, meta 2) via Set Slot 0x2F / Window Items 0x30
  - loot zombie : /summon Zombie (type 54) puis mise a mort prudente
    (/kill @e[type=Zombie] si le selecteur @a a repondu, sinon attaques
    Use Entity a l'epee diamant) -> Destroy Entities 0x13 + drop Spawn
    Object 0x0E type 2 + metadata 0x1C slot chair putrefiee 367.
    Le loot v8 etant aleatoire (0..2 chairs), jusqu'a 3 zombies essayes.

Noms d'objectif/equipe suffixes par l'heure pour etre rejouable sur un
serveur persistant (pas de "existe deja"). Code de sortie non nul si un
test echoue. Aucun blocage infini : borne globale heritee de test_v4.
"""

import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t

SUFFIX = os.environ.get("RATTLECRAFT_TEST_SUFFIX") or str(int(time.time()) % 10000)
NAME_A = "AliceV8" + SUFFIX[-2:]
NAME_B = "BobV8" + SUFFIX[-2:]
OBJECTIVE = "v8obj" + SUFFIX          # <= 16 caracteres
TEAM = "v8team" + SUFFIX

# Etat partage entre tests (rempli au fil de l'eau, jamais bloquant).
S = {"a": None, "b": None, "selector_ok": False, "rail_pos": None}


def run(name, fn):
    """Un test independant : fn() -> (ok, detail) ; exception = FAIL local."""
    try:
        ok, detail = fn()
    except Exception as exc:
        ok, detail = False, repr(exc)
    return t.step(name, ok, detail)


def need_a():
    a = S["a"]
    if a is None or not a.alive:
        raise RuntimeError("client A absent ou deconnecte (login en echec ?)")
    return a


def chats_since(client, mark):
    out = []
    for pid, payload in client.events_since(mark):
        if pid == 0x02:
            try:
                raw, _ = t.parse_string(payload, 0)
                out.append(t.chat_text(raw))
            except Exception:
                pass
    return out


def wait_match(client, mark, matcher, timeout=3.0):
    """Attend un paquet depuis mark ; matcher(pid, payload) -> description
    ou None. Retourne la description ou None apres timeout."""
    found = []

    def pred(c):
        for pid, payload in c.events_since(mark):
            try:
                desc = matcher(pid, payload)
            except Exception:
                desc = None
            if desc:
                found.append(desc)
                return True
        return False

    return found[0] if client.wait_until(pred, timeout) and found else None


def cmd_and_wait(client, command, matcher, timeout=3.0):
    mark = client.snapshot()
    client.send_chat(command)
    desc = wait_match(client, mark, matcher, timeout)
    if desc:
        return desc, mark
    chats = chats_since(client, mark)
    return None, mark if not chats else chats[-1][:90]


# ---------------------------------------------------------------------------
# Parseurs tolerants des paquets-preuves v8 (None si illisible / autre paquet)
# ---------------------------------------------------------------------------

def parse_objective(pid, payload):
    if pid != 0x3B:
        return None
    name, pos = t.parse_string(payload, 0)
    mode = payload[pos]
    title = criteria = ""
    if mode in (0, 2):
        title, pos = t.parse_string(payload, pos + 1)
        criteria, pos = t.parse_string(payload, pos)
    return {"name": name, "mode": mode, "title": title, "criteria": criteria}


def parse_display(pid, payload):
    if pid != 0x3D:
        return None
    name, _ = t.parse_string(payload, 1)
    return {"slot": payload[0], "objective": name}


def parse_score(pid, payload):
    if pid != 0x3C:
        return None
    entry, pos = t.parse_string(payload, 0)
    action = payload[pos]
    objective, value = "", None
    if action != 1:
        objective, pos = t.parse_string(payload, pos + 1)
        raw, _ = t.decode_varint(payload, pos)
        value = t.to_signed32(raw)
    return {"entry": entry, "action": action, "objective": objective,
            "value": value}


def parse_team(pid, payload):
    if pid != 0x3E:
        return None
    name, pos = t.parse_string(payload, 0)
    mode = payload[pos]
    pos += 1
    members = []
    if mode in (0, 2):
        # Format 1.8.9 : display, prefix, suffix, friendly u8,
        # nametagVisibility string, color u8. Ancien format serveur :
        # un string "always" en trop avant la couleur -> on essaie les deux.
        for extra in (False, True):
            try:
                p = pos
                for _ in range(3):
                    _, p = t.parse_string(payload, p)
                p += 1                                # friendly fire
                _, p = t.parse_string(payload, p)     # nametagVisibility
                if extra:
                    _, p = t.parse_string(payload, p)
                p += 1                                # color
                count, p = t.decode_varint(payload, p)
                if count > 64:
                    continue
                got = []
                for _ in range(count):
                    member, p = t.parse_string(payload, p)
                    got.append(member)
                members = got
                break
            except Exception:
                continue
    elif mode in (3, 4):
        try:
            count, p = t.decode_varint(payload, pos)
            for _ in range(min(count, 64)):
                member, p = t.parse_string(payload, p)
                members.append(member)
        except Exception:
            pass
    if not members and NAME_A.encode() in payload:
        members = [NAME_A]      # repli tolerant : membre visible dans le brut
    return {"name": name, "mode": mode, "members": members}


def parse_spawn_mob(pid, payload, kind_want):
    if pid != 0x0F:
        return None
    eid, pos = t.decode_varint(payload, 0)
    kind = payload[pos]
    if kind != kind_want:
        return None
    x, y, z = struct.unpack(">iii", payload[pos + 1:pos + 13])
    return {"eid": t.to_signed32(eid), "kind": kind,
            "pos": (x / 32.0, y / 32.0, z / 32.0)}


def parse_metadata(pid, payload):
    """Entity Metadata 0x1C : eid varint, entrees (type<<5|index, valeur),
    termine par 127. Retourne {eid, entries: {index: valeur}}."""
    if pid != 0x1C:
        return None
    eid, pos = t.decode_varint(payload, 0)
    entries = {}
    while pos < len(payload):
        header = payload[pos]
        pos += 1
        if header == 127:
            break
        mtype, index = header >> 5, header & 31
        if mtype == 0:                                # byte
            entries[index] = struct.unpack(">b", payload[pos:pos + 1])[0]
            pos += 1
        elif mtype == 1:                              # short
            entries[index] = struct.unpack(">h", payload[pos:pos + 2])[0]
            pos += 2
        elif mtype == 2:                              # int
            entries[index] = struct.unpack(">i", payload[pos:pos + 4])[0]
            pos += 4
        elif mtype == 3:                              # float
            entries[index] = struct.unpack(">f", payload[pos:pos + 4])[0]
            pos += 4
        elif mtype == 4:                              # string
            entries[index], pos = t.parse_string(payload, pos)
        elif mtype == 5:                              # slot
            slot, pos = t.parse_slot(payload, pos)
            entries[index] = slot
        elif mtype == 6:                              # position 3x int
            entries[index] = struct.unpack(">iii", payload[pos:pos + 12])
            pos += 12
        elif mtype == 7:                              # rotation 3x float
            entries[index] = struct.unpack(">fff", payload[pos:pos + 12])
            pos += 12
        else:
            return None
    return {"eid": t.to_signed32(eid), "entries": entries}


def parse_spawn_object(pid, payload, kind_want):
    if pid != 0x0E:
        return None
    eid, pos = t.decode_varint(payload, 0)
    if payload[pos] != kind_want:
        return None
    x, y, z = struct.unpack(">iii", payload[pos + 1:pos + 13])
    return {"eid": t.to_signed32(eid), "kind": kind_want,
            "pos": (x / 32.0, y / 32.0, z / 32.0)}


def parse_destroy(pid, payload):
    if pid != 0x13:
        return None
    count, pos = t.decode_varint(payload, 0)
    eids = []
    for _ in range(min(count, 256)):
        eid, pos = t.decode_varint(payload, pos)
        eids.append(t.to_signed32(eid))
    return eids


def slot_results(pid, payload):
    """Slots (id, count, damage) vus dans Set Slot 0x2F / Window Items 0x30,
    NBT absent uniquement (parse_slot de test_v4)."""
    out = []
    try:
        if pid == 0x2F:
            slot, _ = t.parse_slot(payload, 3)
            if slot and slot[0] > 0:
                out.append(slot)
        elif pid == 0x30:
            out.extend(s for s in t.slot_items(payload) if s and s[0] > 0)
    except Exception:
        pass
    return out


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_status():
    conn = t.connect(timeout=4)
    try:
        conn.handshake(1)
        conn.send_packet(0x00)
        pid, payload = conn.read_packet()
        text, _ = t.parse_string(payload, 0)
        status = json.loads(text)
        protocol = status.get("version", {}).get("protocol")
        return pid == 0 and protocol == 47, \
            f"protocole={protocol} joueurs={status.get('players', {})}"
    finally:
        conn.close()


def test_ping():
    conn = t.connect(timeout=4)
    try:
        conn.handshake(1)
        conn.send_packet(0x00)
        conn.read_packet()                            # reponse statut d'abord
        conn.send_packet(0x01, struct.pack(">q", 424242))
        pid, payload = conn.read_packet()
        pong = struct.unpack(">q", payload[:8])[0] if len(payload) >= 8 else None
        return pid == 1 and pong == 424242, f"pong id=0x{pid:02X} valeur={pong}"
    finally:
        conn.close()


def test_login_a():
    a = t.Client(NAME_A).login(timeout=8)
    S["a"] = a
    ok = a.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look, 6.0)
    a.send_chat("/gamemode 1")        # creatif : boss/zombie sans danger
    time.sleep(0.3)
    return ok, f"eid={a.eid} chunks={len(a.chunks)} pos={a.position_look}"


def test_plugin_bienvenue():
    a = need_a()
    # Le hook join part avant les chunks : il est deja dans le journal.
    def matcher(pid, payload):
        if pid != 0x02:
            return None
        raw, _ = t.parse_string(payload, 0)
        text = t.chat_text(raw)
        if "bienvenue" in text.lower() and NAME_A in text:
            return text
        return None
    desc = wait_match(a, 0, matcher, timeout=2.0)
    if desc:
        return True, f"chat join : {desc!r}"
    seen = [c for c in chats_since(a, 0) if "rejoint" not in c][:3]
    return False, f"pas de 'Bienvenue {NAME_A}' (plugin charge ? cwd serveur) chats={seen}"


def test_login_b():
    b = t.Client(NAME_B).login(timeout=8)
    S["b"] = b
    ok = b.wait_until(lambda c: len(c.chunks) >= 9 and c.position_look, 6.0)
    return ok, f"eid={b.eid} chunks={len(b.chunks)}"


def test_scoreboard_add():
    a = need_a()
    desc, info = cmd_and_wait(
        a, f"/scoreboard objectives add {OBJECTIVE} dummy V8Test",
        lambda pid, pl: (lambda o: f"0x3B {o}" if o and o["name"] == OBJECTIVE
                         and o["mode"] == 0 else None)(parse_objective(pid, pl)))
    return desc is not None, desc or f"aucun 0x3B pour {OBJECTIVE} ; dernier chat={info!r}"


def test_scoreboard_setdisplay():
    a = need_a()
    desc, info = cmd_and_wait(
        a, f"/scoreboard objectives setdisplay sidebar {OBJECTIVE}",
        lambda pid, pl: (lambda o: f"0x3D {o}" if o and o["slot"] == 1
                         and o["objective"] == OBJECTIVE else None)(parse_display(pid, pl)))
    return desc is not None, desc or f"aucun 0x3D sidebar/{OBJECTIVE} ; dernier chat={info!r}"


def test_scoreboard_players_set():
    a = need_a()
    desc, info = cmd_and_wait(
        a, f"/scoreboard players set {NAME_A} {OBJECTIVE} 42",
        lambda pid, pl: (lambda o: f"0x3C {o}" if o and o["entry"] == NAME_A
                         and o["objective"] == OBJECTIVE and o["value"] == 42
                         else None)(parse_score(pid, pl)))
    return desc is not None, desc or f"aucun 0x3C {NAME_A}/{OBJECTIVE}=42 ; dernier chat={info!r}"


def test_team_add():
    a = need_a()
    desc, info = cmd_and_wait(
        a, f"/team add {TEAM}",
        lambda pid, pl: (lambda o: f"0x3E {o}" if o and o["name"] == TEAM
                         and o["mode"] == 0 else None)(parse_team(pid, pl)))
    return desc is not None, desc or f"aucun 0x3E mode 0 pour {TEAM} ; dernier chat={info!r}"


def test_team_join():
    a = need_a()
    desc, info = cmd_and_wait(
        a, f"/team join {TEAM} {NAME_A}",
        lambda pid, pl: (lambda o: f"0x3E {o}" if o and o["name"] == TEAM
                         and NAME_A in o["members"] else None)(parse_team(pid, pl)))
    return desc is not None, desc or f"aucun 0x3E {TEAM} avec {NAME_A} ; dernier chat={info!r}"


def test_selector_tp():
    a, b = need_a(), S["b"]
    if b is None or not b.alive:
        return False, "observateur B absent"
    px, py, pz = a.position_look or (8.5, 80.0, 8.5)
    tx, ty, tz = int(px) + 0.5, float(int(py)), int(pz) + 0.5
    mark_b = b.snapshot()
    a.send_chat(f"/tp @a {tx} {ty} {tz}")

    def matcher(pid, payload):
        if pid != 0x08 or len(payload) < 24:
            return None
        x, y, z = struct.unpack(">ddd", payload[:24])
        if abs(x - tx) < 1.5 and abs(y - ty) < 2.5 and abs(z - tz) < 1.5:
            return f"B teleporte en ({x:.1f},{y:.1f},{z:.1f}) via @a"
        return None

    desc = wait_match(b, mark_b, matcher, timeout=3.0)
    S["selector_ok"] = desc is not None
    return S["selector_ok"], desc or "B n'a pas recu de 0x08 (selecteur @a ignore ?)"


def summon_and_metadata(command, kind, label):
    """Spawn Mob 0x0F du type voulu + metadata 0x1C du meme eid (optionnelle
    selon le mob : retourne (spawn, metadata ou None))."""
    a = need_a()
    mark = a.snapshot()
    a.send_chat(command)
    spawn = []

    def matcher(pid, payload):
        got = parse_spawn_mob(pid, payload, kind)
        if got:
            spawn.append(got)
            return f"spawn {label} eid={got['eid']} pos={got['pos']}"
        return None

    desc = wait_match(a, mark, matcher, timeout=3.0)
    if not desc:
        return None, None, f"aucun Spawn Mob 0x0F type {kind} apres {command}"
    eid = spawn[0]["eid"]
    meta = []

    def meta_matcher(pid, payload):
        got = parse_metadata(pid, payload)
        if got and got["eid"] == eid:
            meta.append(got)
            return f"metadata eid={eid} index={sorted(got['entries'])}"
        return None

    # La metadata peut preceder notre attente : chercher depuis le summon.
    wait_match(a, mark, meta_matcher, timeout=2.0)
    return spawn[0], (meta[0] if meta else None), desc


def cleanup_mob(kind_name):
    """Nettoyage prudent : uniquement si les selecteurs repondent, sinon
    /kill @e[...] risquerait de viser le joueur sur un ancien serveur."""
    if not S["selector_ok"]:
        return
    try:
        S["a"].send_chat(f"/kill @e[type={kind_name}]")
        time.sleep(0.4)
    except Exception:
        pass


def test_wither():
    spawn, meta, desc = summon_and_metadata("/summon Wither", 64, "Wither")
    if spawn is None:
        return False, desc
    health = meta["entries"].get(6) if meta else None
    cleanup_mob("Wither")
    if meta is None:
        return False, desc + " ; mais aucune metadata 0x1C (barre de boss 1.8 absente)"
    return True, desc + f" ; metadata 0x1C sante index6={health}"


def test_horse_or_dragon():
    spawn, meta, desc = summon_and_metadata("/summon Horse", 100, "Horse")
    if spawn is not None:
        detail = desc + (f" ; metadata 0x1C index={sorted(meta['entries'])}"
                         if meta else " ; pas de metadata cheval (tolere)")
        cleanup_mob("Horse")
        return True, detail
    spawn, meta, desc2 = summon_and_metadata("/summon EnderDragon", 63,
                                             "EnderDragon")
    if spawn is None:
        return False, desc + " ; repli dragon : " + desc2
    cleanup_mob("EnderDragon")
    return True, "cheval absent, repli : " + desc2


def test_rail():
    a = need_a()
    px, py, pz = a.position_look or (8.5, 80.0, 8.5)
    bx, by, bz = int(px) + 6, int(py), int(pz) + 6
    S["rail_pos"] = (bx, by, bz)
    a.send_position(bx + 0.5, by + 1.0, bz - 2.5)  # portee vanilla
    time.sleep(0.3)
    a.send_chat(f"/setblock {bx} {by - 1} {bz} 1")     # support pierre
    a.send_chat(f"/setblock {bx} {by} {bz} 0")         # air au-dessus
    time.sleep(0.3)
    t.creative_set(a, 36, 66, 64)                      # rail en hotbar 0
    a.conn.send_packet(0x09, struct.pack(">h", 0))     # held = slot 0
    time.sleep(0.2)
    mark = a.snapshot()
    a.place_block((bx, by - 1, bz), 1, 66)

    def matcher(pid, payload):
        if pid != 0x23:
            return None
        pos = t.decode_position(struct.unpack(">q", payload[:8])[0])
        state, _ = t.decode_varint(payload, 8)
        if pos == (bx, by, bz) and state >> 4 == 66:
            return f"Block Change rail en {pos} etat={state} (meta {state & 15})"
        return None

    desc = wait_match(a, mark, matcher, timeout=3.0)
    return desc is not None, desc or f"aucun Block Change id 66 en {(bx, by, bz)}"


def test_minecart():
    a = need_a()
    rail = S["rail_pos"]
    if rail is None:
        return False, "position du rail inconnue (test rail en echec)"
    t.creative_set(a, 36, 328, 1)                      # wagonnet en hotbar 0
    a.conn.send_packet(0x09, struct.pack(">h", 0))
    time.sleep(0.2)
    mark = a.snapshot()
    a.place_block(rail, 1, 328)
    desc = wait_match(
        a, mark,
        lambda pid, pl: (lambda o: f"Spawn Object wagonnet eid={o['eid']} pos={o['pos']}"
                         if o else None)(parse_spawn_object(pid, pl, 10)),
        timeout=3.0)
    if desc:
        return True, desc + " (pose item 328 sur le rail)"
    # Repli documente : commande vehicule du serveur.
    mark = a.snapshot()
    a.send_chat("/vehicle cart")
    desc = wait_match(
        a, mark,
        lambda pid, pl: (lambda o: f"Spawn Object wagonnet eid={o['eid']}"
                         if o else None)(parse_spawn_object(pid, pl, 10)),
        timeout=3.0)
    return desc is not None, (desc + " (repli /vehicle cart)") if desc else \
        "aucun Spawn Object 0x0E type 10 (pose 328 ni /vehicle cart)"


def test_craft_birch_planks():
    a = need_a()
    a.close_window(0)
    time.sleep(0.2)
    # Grille 2x2 de l'inventaire : slot 1 = buche de bouleau (17 meta 2),
    # puis clic sur le resultat (slot 0, fenetre 0).
    t.creative_set(a, 1, 17, 1, damage=2)
    time.sleep(0.2)
    mark = a.snapshot()
    t.click(a, 0, 0)
    seen = []

    def matcher(pid, payload):
        for slot in slot_results(pid, payload):
            if slot[0] == 5:
                seen.append(slot)
                if slot[2] == 2:
                    return f"planches bouleau (id 5, x{slot[1]}, meta 2)"
        return None

    desc = wait_match(a, mark, matcher, timeout=3.0)
    if desc:
        return True, desc
    if seen:
        return False, f"planches craftes mais meta perdue : {seen} (attendu meta 2)"
    return False, "aucun resultat id 5 apres clic grille 2x2 (buche 17 meta 2)"


def kill_zombie(a, eid):
    if S["selector_ok"]:
        a.send_chat("/kill @e[type=Zombie]")
    else:
        # Repli sans selecteur : attaques Use Entity a l'epee diamant.
        t.creative_set(a, 36, 276, 1)
        a.conn.send_packet(0x09, struct.pack(">h", 0))
        time.sleep(0.2)
        for _ in range(8):
            a.conn.send_packet(0x02, t.encode_varint(eid) + t.encode_varint(1))
            time.sleep(0.15)


def test_zombie_loot():
    a = need_a()
    method = "/kill @e[type=Zombie]" if S["selector_ok"] else "attaques epee"
    for attempt in range(1, 4):
        spawn, _meta, desc = summon_and_metadata("/summon Zombie", 54, "Zombie")
        if spawn is None:
            return False, desc
        eid = spawn["eid"]
        mark = a.snapshot()
        kill_zombie(a, eid)
        destroyed = wait_match(
            a, mark,
            lambda pid, pl: "destroy" if eid in (parse_destroy(pid, pl) or [])
            else None,
            timeout=3.0)
        if not destroyed:
            return False, f"zombie eid={eid} pas detruit (0x13 absent) via {method}"
        # Drop : metadata 0x1C avec slot 367 (chair putrefiee). Le Spawn
        # Object type 2 correspondant est cherche dans le meme journal.
        loot = []

        def loot_matcher(pid, payload):
            got = parse_metadata(pid, payload)
            if got:
                slot = got["entries"].get(10)
                if slot and slot[0] == 367:
                    loot.append(got["eid"])
                    return f"loot 367 metadata eid={got['eid']}"
            return None

        desc = wait_match(a, mark, loot_matcher, timeout=2.0)
        if desc:
            obj = wait_match(
                a, mark,
                lambda pid, pl: "objet" if parse_spawn_object(pid, pl, 2)
                and parse_spawn_object(pid, pl, 2)["eid"] == loot[0] else None,
                timeout=0.5)
            return True, (f"zombie tue via {method} (essai {attempt}) ; {desc}"
                          + (" + Spawn Object type 2" if obj else ""))
        # Loot aleatoire 0..2 : 0 chair est legitime, on reessaie.
    return False, f"3 zombies tues via {method}, aucun drop 367 (loot 0 a chaque fois ?)"


def main():
    print(f"Tests AURA-Rattle v8 sur {t.HOST}:{t.PORT} (protocole 47)")
    try:
        run("statut protocole 47", test_status)
        run("ping/pong", test_ping)
        run("login A + chunks", test_login_a)
        run("plugin bienvenue (hook join)", test_plugin_bienvenue)
        run("login B observateur + chunks", test_login_b)
        run("/scoreboard objectives add -> 0x3B", test_scoreboard_add)
        run("/scoreboard objectives setdisplay sidebar -> 0x3D",
            test_scoreboard_setdisplay)
        run("/scoreboard players set 42 -> 0x3C", test_scoreboard_players_set)
        run("/team add -> 0x3E mode 0", test_team_add)
        run("/team join -> 0x3E membre", test_team_join)
        run("selecteur /tp @a (B teleporte aussi)", test_selector_tp)
        run("/summon Wither type 64 + metadata 0x1C", test_wither)
        run("/summon Horse type 100 (ou EnderDragon 63)", test_horse_or_dragon)
        run("pose rail 66 -> Block Change 0x23", test_rail)
        run("pose wagonnet 328 -> Spawn Object type 10", test_minecart)
        run("craft planches bouleau meta 2", test_craft_birch_planks)
        run("loot zombie 367 (/summon + kill)", test_zombie_loot)
    finally:
        for client in (S["a"], S["b"]):
            if client is not None:
                client.close()
    passed = sum(1 for _n, ok, _d in t.RESULTS if ok)
    print(f"\n{passed}/{len(t.RESULTS)} PASS")
    if passed != len(t.RESULTS):
        print("ECHECS :", ", ".join(n for n, ok, _d in t.RESULTS if not ok))
    return 0 if passed == len(t.RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
