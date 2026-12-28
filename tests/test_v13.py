#!/usr/bin/env python3
"""Tests v13 MechSim (w20 branche): levier-fil-lampe + extinction 4t,
repeteur delai 8t, piston 12 quasi-connectivite + bloque a 13,
eau slope-seeking (trou a l'est, pas d'ecoulement ouest), torche
inverseur, comparateur, note block, TNT inerte a la pose puis
amorcee redstone, explosion rayons (obsidienne survit, pierre cassee).
Usage: python3 test_v13.py [port]"""
import os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t

X, Y = 300, 100
state = {}
seen = [0]

def refresh(c):
    ev = c.events_since(seen[0])
    seen[0] += len(ev)
    for pid, pl in ev:
        if pid == 0x23 and len(pl) >= 9:
            pos = t.decode_position(struct.unpack(">q", pl[:8])[0])
            st, _ = t.decode_varint(pl, 8)
            state[pos] = st
        elif pid == 0x22 and len(pl) >= 9:      # several blocks of one chunk at once
            cx, cz = struct.unpack(">ii", pl[:8])
            count, at = t.decode_varint(pl, 8)
            for _ in range(count):
                xz, y = pl[at], pl[at + 1]
                st, at = t.decode_varint(pl, at + 2)
                state[(cx * 16 + (xz >> 4), y, cz * 16 + (xz & 15))] = st
    return state

def wait_state(c, pos, want_id=None, want_state=None, timeout=3.0):
    def pred(cl):
        refresh(cl)
        st = state.get(pos)
        if st is None:
            return False
        if want_state is not None:
            return st == want_state
        return (st >> 4) == want_id
    return c.wait_until(pred, timeout)

def sb(c, x, y, z, bid, meta=0, wait=True):
    c.send_chat(f"/setblock {x} {y} {z} {bid} {meta}")
    if wait:
        wait_state(c, (x, y, z), want_state=(bid << 4) | meta, timeout=3.0)
    refresh(c)

def floor(c, z, x0=X - 2, x1=X + 14):
    for x in range(x0, x1 + 1):
        sb(c, x, Y - 1, z, 1, wait=False)
    time.sleep(0.2); refresh(c)

def main():
    t.test_status()
    a = t.Client("AliceV13").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9, 8.0)
    t.step("login+chunks v13", ok, f"{len(a.chunks)} chunks")
    a.send_chat("/op AliceV13"); time.sleep(0.3)
    a.send_chat("/gamemode 1"); time.sleep(0.3)
    # Les montages sont loin du spawn : un changement de bloc n'est envoye qu'a
    # un joueur qui a le chunk.
    a.send_chat(f"/tp AliceV13 {X + 6} {Y + 3} 310"); time.sleep(1.0)

    # 1. levier -> fil -> lampe, extinction differee
    z = 300; floor(a, z)
    sb(a, X + 3, Y, z, 123); sb(a, X + 2, Y, z, 55); sb(a, X + 1, Y, z, 69, 13)
    ok = wait_state(a, (X + 3, Y, z), want_id=124, timeout=2.0)
    t.step("levier-fil-lampe allumee", ok and (state.get((X + 2, Y, z), 0) & 15) == 15,
           f"lampe={state.get((X+3,Y,z))} fil={state.get((X+2,Y,z))}")
    sb(a, X + 1, Y, z, 69, 5)
    ok = wait_state(a, (X + 3, Y, z), want_id=123, timeout=2.0)
    t.step("levier off -> lampe eteinte (delai 4t) fil 0",
           ok and (state.get((X + 2, Y, z), 0) & 15) == 0,
           f"lampe={state.get((X+3,Y,z))} fil={state.get((X+2,Y,z))}")

    # 2. repeteur delai setting 3 = 8 ticks (+1 tick de detection)
    z = 302; floor(a, z)
    sb(a, X + 3, Y, z, 123); sb(a, X + 2, Y, z, 55)
    sb(a, X + 1, Y, z, 93, 13)          # entree a l'ouest (meta vanilla 1), delai 3
    sb(a, X, Y, z, 69, 5)               # levier off
    time.sleep(0.4); refresh(a)
    t0 = time.monotonic()
    sb(a, X, Y, z, 69, 13, wait=False)
    time.sleep(0.15); refresh(a)
    early = state.get((X + 3, Y, z), 0) >> 4
    ok = wait_state(a, (X + 3, Y, z), want_id=124, timeout=2.0)
    dt = time.monotonic() - t0
    t.step("repeteur delai 8t: lampe pas immediate puis allumee",
           early == 123 and ok and (state.get((X + 1, Y, z), 0) >> 4) == 94,
           f"a 150ms lampe id={early}, allumee apres {dt:.2f}s")

    # 3. piston 12 quasi-connectivite, puis bloque a 13
    z = 304; floor(a, z)
    for i in range(1, 13):
        sb(a, X + i, Y, z, 1, wait=False)
    sb(a, X + 13, Y, z, 0, wait=False); time.sleep(0.2)
    sb(a, X, Y, z, 33, 5)               # piston facing +x
    sb(a, X, Y + 2, z, 152)             # quasi: alimente le bloc au-dessus
    ok = wait_state(a, (X + 1, Y, z), want_id=34, timeout=2.0)
    ok2 = wait_state(a, (X + 13, Y, z), want_id=1, timeout=2.0)
    t.step("piston quasi-connectivite pousse 12", ok and ok2,
           f"tete={state.get((X+1,Y,z))} bout={state.get((X+13,Y,z))}")
    sb(a, X, Y + 2, z, 0)
    ok = wait_state(a, (X + 1, Y, z), want_id=0, timeout=2.0)
    t.step("piston retracte sans source quasi", ok, f"tete={state.get((X+1,Y,z))}")
    z = 306; floor(a, z)
    for i in range(1, 14):
        sb(a, X + i, Y, z, 1, wait=False)
    time.sleep(0.2)
    sb(a, X, Y, z, 33, 5)
    sb(a, X, Y + 1, z, 152)
    time.sleep(0.8); refresh(a)
    t.step("piston bloque a 13 blocs",
           (state.get((X + 1, Y, z), 0) >> 4) == 1
           and (state.get((X, Y, z), 0) & 8) == 0,
           f"devant={state.get((X+1,Y,z))} piston={state.get((X,Y,z))}")
    sb(a, X, Y + 1, z, 0)

    # 4. eau slope-seeking: trou a l'est, pas d'ecoulement ouest plat
    z = 308
    for zz in (z - 1, z, z + 1):
        for x in range(X - 4, X + 12):
            if not (zz == z and x == X + 5):
                sb(a, x, Y - 1, zz, 1, wait=False)
    for zz in (z - 1, z + 1):
        for x in range(X - 4, X + 12):
            sb(a, x, Y, zz, 1, wait=False)
    sb(a, X + 5, Y - 1, z, 0, wait=False)
    sb(a, X + 1, Y, z, 0, wait=False)
    time.sleep(0.3)
    sb(a, X + 2, Y, z, 9)               # source
    time.sleep(2.0); refresh(a)
    east = (state.get((X + 3, Y, z), 0) >> 4) in (8, 9)
    west = (state.get((X + 1, Y, z), 0) >> 4) in (8, 9)
    fall = (state.get((X + 5, Y - 1, z), 0) >> 4) in (8, 9) or \
           (state.get((X + 5, Y - 2, z), 0) >> 4) in (8, 9)
    t.step("eau slope-seeking: coule est vers trou, pas ouest",
           east and not west, f"est={state.get((X+3,Y,z))} ouest={state.get((X+1,Y,z))} chute={fall}")

    # 5. torche inverseur
    z = 312; floor(a, z)
    sb(a, X + 2, Y, z, 55); sb(a, X + 1, Y, z, 76, 5)
    ok = wait_state(a, (X + 2, Y, z), want_state=(55 << 4) | 15, timeout=2.0)
    t.step("torche alimente fil 15", ok, f"fil={state.get((X+2,Y,z))}")
    sb(a, X + 1, Y - 2, z, 152)         # alimente le support (Y-1)
    ok = wait_state(a, (X + 1, Y, z), want_id=75, timeout=2.0)
    t.step("torche inverseur eteinte si support alimente", ok,
           f"torche={state.get((X+1,Y,z))} fil={state.get((X+2,Y,z))}")
    sb(a, X + 1, Y - 2, z, 0)
    ok = wait_state(a, (X + 1, Y, z), want_id=76, timeout=2.0)
    t.step("torche rallumee apres retrait source", ok, f"torche={state.get((X+1,Y,z))}")

    # 6. comparateur compare (bloc RS derriere -> sortie 15)
    z = 320; floor(a, z)
    sb(a, X + 3, Y, z, 123); sb(a, X + 2, Y, z, 55)
    sb(a, X + 1, Y, z, 149, 1)          # entree a l'ouest (meta vanilla 1), sortie +x
    sb(a, X, Y, z, 152)
    ok = wait_state(a, (X + 3, Y, z), want_id=124, timeout=2.0)
    t.step("comparateur sortie -> lampe", ok
           and (state.get((X + 1, Y, z), 0) >> 4) == 150,
           f"comp={state.get((X+1,Y,z))} lampe={state.get((X+3,Y,z))}")

    # 7. note block sur bois = basse, front montant redstone
    z = 318; floor(a, z)
    sb(a, X, Y - 1, z, 5)
    sb(a, X, Y, z, 25)
    m = a.snapshot()
    sb(a, X - 1, Y, z, 152)
    def note_sound(c):
        for pid, pl in c.events_since(m):
            if pid == 0x29:
                try:
                    name, _ = t.parse_string(pl, 0)
                except Exception:
                    continue
                if name.startswith("note."):
                    return True
        return False
    ok = a.wait_until(note_sound, 2.0)
    t.step("note block son note.* sur redstone", ok)

    # 8. TNT inerte a la pose, amorcee redstone, rayons: obsidienne survit
    z = 314; floor(a, z)
    sb(a, X + 3, Y, z, 1); sb(a, X + 2, Y, z, 49); sb(a, X + 1, Y, z, 1)
    sb(a, X, Y, z, 46)
    time.sleep(0.5); refresh(a)
    inert = (state.get((X, Y, z), 0) >> 4) == 46
    t.step("TNT inerte a la pose (vanilla)", inert, f"tnt={state.get((X,Y,z))}")
    sb(a, X - 1, Y, z, 152)
    ok = wait_state(a, (X, Y, z), want_id=0, timeout=2.0)
    t.step("TNT amorcee par redstone (bloc retire, meche 80)", ok)
    wait_state(a, (X + 1, Y, z), want_id=0, timeout=9.0); refresh(a)
    obs = (state.get((X + 2, Y, z), 0) >> 4) == 49
    stone_gone = (state.get((X + 1, Y, z), 0) >> 4) == 0
    shielded = (state.get((X + 3, Y, z), 0) >> 4) == 1
    t.step("explosion rayons: pierre cassee, obsidienne survit et protege derriere",
           obs and stone_gone and shielded,
           f"pierre={state.get((X+1,Y,z))} obs={state.get((X+2,Y,z))} derriere={state.get((X+3,Y,z))}")


    # 9. dispenser front montant: 1 fleche par impulsion, maintenu = 1
    z = 322; floor(a, z)
    a.send_position(X + 0.5, Y + 1.0, z - 2.5)  # portee vanilla v23
    time.sleep(0.3)
    sb(a, X, Y, z, 23, 5)
    t.creative_set(a, 36, 262, 64); time.sleep(0.3)
    t.click(a, 0, 36); time.sleep(0.3)
    m = a.snapshot()
    a.place_block((X, Y, z), 1, -1); time.sleep(0.5)
    # The server chooses the window id: read it from Open Window (0x2D).
    opened = [pl[0] for pid, pl in a.events_since(m) if pid == 0x2D]
    wid = opened[-1] if opened else 1
    t.click(a, wid, 0); time.sleep(0.5)
    a.close_window(wid); time.sleep(0.3)
    m = a.snapshot()
    sb(a, X - 1, Y, z, 152)
    time.sleep(2.0)
    shots = len([1 for pid, pl in a.events_since(m) if pid == 0x0E])
    t.step("dispenser front montant: 1 tir maintenu", shots == 1, f"tirs={shots}")
    sb(a, X - 1, Y, z, 0); time.sleep(0.5)
    m = a.snapshot()
    sb(a, X - 1, Y, z, 152); time.sleep(1.0)
    shots = len([1 for pid, pl in a.events_since(m) if pid == 0x0E])
    t.step("dispenser 2e impulsion: 2e tir", shots == 1, f"tirs={shots}")
    sb(a, X - 1, Y, z, 0)

    # 10. hopper coffre -> hopper -> coffre (cooldown 8t)
    z = 324; floor(a, z, X - 2, X + 4)
    a.send_position(X + 0.5, Y + 1.0, z - 2.5)
    time.sleep(0.3)
    sb(a, X, Y - 1, z, 54, wait=False)
    sb(a, X, Y, z, 154, 0)
    sb(a, X, Y + 1, z, 54)
    t.creative_set(a, 36, 262, 64); time.sleep(0.3)
    t.click(a, 0, 36); time.sleep(0.3)
    a.place_block((X, Y + 1, z), 1, -1); time.sleep(0.5)
    t.click(a, 1, 0); time.sleep(0.5)
    a.close_window(1)
    time.sleep(3.0)
    m = a.snapshot()
    a.place_block((X, Y - 1, z), 1, -1); time.sleep(0.8)
    moved = 0
    for pid, pl in a.events_since(m):
        if pid == 0x30:
            moved = sum(i[1] for i in t.slot_items(pl) if i[0] == 262)
    t.step("hopper transfert coffre->coffre", moved >= 5, f"fleches transferees={moved}")

    passed = sum(1 for _, okk, _ in t.RESULTS if okk)
    print(f"TOTAL v13: {passed}/{len(t.RESULTS)} PASS")
    a.close()
    return 0 if passed == len(t.RESULTS) else 1

if __name__ == "__main__":
    sys.exit(main())
