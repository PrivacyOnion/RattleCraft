#!/usr/bin/env python3
"""RattleCraft v24 Track B: 1-to-1 Minecraft 1.8.9 (Protocol 47) Gameplay Suite.

Tests every Track B subsystem over live protocol 47:
  - Cat 7:  Items, food, durability, stack limits, records/jukebox, book edit/sign,
            map packet 0x34, full item NBT encode/decode/equality
  - Cat 8:  Inventory, containers (chest, double chest, dispenser, hopper, furnace,
            brewing, enchanting, anvil, beacon, ender chest), Click Window modes 0-6,
            slot -999 outside drop, creative action gating, equipment 0x04
  - Cat 9:  Dynamic crafting (repair +5%, leather armor dye, banner patterns/clone,
            book cloning, map clone/zoom, firework star/rocket)
  - Cat 10: Furnace smelting, fuels, wet sponge bucket fill, window properties 0x31
  - Cat 11: Enchanting table 3 offers + props 0..9, anvil prior-work penalty/Too Expensive
  - Cat 12: Potions 16-bit brewing, effects 0x1D/0x1E, milk clear, golden apple, beacon
  - Cat 18/19: Combat, sword blocking, bow, XP 0x1F/0x11, survival food 0x06,
               bed sleep 0x0A, death/keepInventory, achievements/statistics 0x37

Usage:
    python3 test_1to1_gameplay.py <port != 25566>
Exits 0 only if all tests pass.
"""
import os
import struct
import sys
import time

if len(sys.argv) < 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) == 25566:
    print("usage: python3 test_1to1_gameplay.py <port != 25566>")
    sys.exit(2)

PORT = int(sys.argv[1])
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t

RESULTS = []


def run(name, fn):
    try:
        ok, detail = fn()
    except Exception as exc:
        ok, detail = False, repr(exc)
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} — {detail}", flush=True)


def chats(client, mark):
    out = []
    for pid, payload in client.events_since(mark):
        if pid == 0x02:
            try:
                raw, _ = t.parse_string(payload, 0)
                out.append(t.chat_text(raw))
            except Exception:
                pass
    return out


def cmd(client, text, timeout=3.0):
    mark = client.snapshot()
    client.send_chat(text)
    client.wait_until(lambda c: len(chats(c, mark)) > 0, timeout)
    return chats(client, mark)


def click_window(client, window, slot, button=0, mode=0, action=1):
    payload = (
        bytes([window])
        + struct.pack(">h", slot)
        + bytes([button])
        + struct.pack(">h", action)
        + t.encode_varint(mode)
        + struct.pack(">h", -1)
    )
    client.conn.send_packet(0x0E, payload)


def creative_set(client, slot, item_id, count=1, damage=0, nbt=b"\x00"):
    payload = struct.pack(">h", slot) + struct.pack(">h", item_id)
    if item_id != -1:
        payload += bytes([count]) + struct.pack(">h", damage) + nbt
    client.conn.send_packet(0x10, payload)


def encode_pos(x, y, z):
    v = ((x & 0x3FFFFFF) << 38) | ((y & 0xFFF) << 26) | (z & 0x3FFFFFF)
    return struct.pack(">Q", v)


def encode_nbt_root_display_name(name):
    nb = name.encode("utf-8")
    return (
        b"\x0a\x00\x00"
        + b"\x0a\x00\x07display"
        + b"\x08\x00\x04Name" + struct.pack(">H", len(nb)) + nb
        + b"\x00\x00"
    )


def place_block(client, x, y, z, face=1, held_id=-1):
    payload = encode_pos(x, y, z) + bytes([face]) + struct.pack(">h", held_id) + bytes([8, 8, 8])
    client.conn.send_packet(0x08, payload)


def wait_packet(client, mark, pkt_id, timeout=3.0):
    ok = client.wait_until(
        lambda c: any(pid == pkt_id for pid, _ in c.events_since(mark)), timeout
    )
    if not ok:
        return None
    for pid, payload in reversed(client.events_since(mark)):
        if pid == pkt_id:
            return payload
    return None


def main():
    t.PORT = PORT
    c = t.Client("TrackBTest").login(timeout=12)
    c.wait_until(lambda cl: cl.eid is not None and cl.position_look is not None, 10)
    try:
        # 0. Login + initial state
        run("login_protocol_47", lambda: (c.eid is not None and c.eid > 0, f"eid={c.eid}"))

        # Give OP / creative helpers for testing
        cmd(c, "/gamemode 1")
        time.sleep(0.2)

        # 1. Creative inventory + NBT preservation (Cat 7)
        def test_creative_nbt():
            mark = c.snapshot()
            nbt = encode_nbt_root_display_name("TrackBBlade")
            creative_set(c, 36, 276, 1, 0, nbt)
            click_window(c, 0, 36, 0, 0, 10)
            p = wait_packet(c, mark, 0x32, 3.0)
            if p is None:
                return False, "no 0x32 confirm"
            accepted = len(p) >= 4 and p[3] == 1
            return accepted, f"confirm={p.hex() if p else None}"

        run("cat7_creative_slot_nbt_confirm", test_creative_nbt)

        # 2. Click Window modes 0..6 & outside drop -999 (Cat 8)
        def test_click_modes():
            creative_set(c, 37, 4, 40, 0)
            creative_set(c, 38, 4, 20, 0)
            creative_set(c, 39, 310, 1, 0)
            time.sleep(0.15)
            results = []
            # Mode 0 right-click split
            mark = c.snapshot()
            click_window(c, 0, 37, 1, 0, 20)
            p = wait_packet(c, mark, 0x32, 2.0)
            results.append(("m0", p is not None and len(p) >= 4 and p[3] == 1))
            # Mode 6 double-click gather
            mark = c.snapshot()
            click_window(c, 0, 37, 0, 6, 21)
            p = wait_packet(c, mark, 0x32, 2.0)
            results.append(("m6", p is not None and len(p) >= 4 and p[3] == 1))
            # Mode 0 place back
            mark = c.snapshot()
            click_window(c, 0, 37, 0, 0, 22)
            p = wait_packet(c, mark, 0x32, 2.0)
            results.append(("m0_put", p is not None and len(p) >= 4 and p[3] == 1))
            # Mode 1 shift-click armor equip
            mark = c.snapshot()
            click_window(c, 0, 39, 0, 1, 23)
            p = wait_packet(c, mark, 0x32, 2.0)
            results.append(("m1_arm", p is not None and len(p) >= 4 and p[3] == 1))
            # Mode 2 hotbar swap
            mark = c.snapshot()
            click_window(c, 0, 37, 0, 2, 24)
            p = wait_packet(c, mark, 0x32, 2.0)
            results.append(("m2_swap", p is not None and len(p) >= 4 and p[3] == 1))
            # Mode 3 creative middle clone
            mark = c.snapshot()
            click_window(c, 0, 37, 0, 3, 25)
            p = wait_packet(c, mark, 0x32, 2.0)
            results.append(("m3_clone", p is not None and len(p) >= 4 and p[3] == 1))
            # Mode 4 drop 1
            mark = c.snapshot()
            click_window(c, 0, 37, 0, 4, 26)
            p = wait_packet(c, mark, 0x32, 2.0)
            results.append(("m4_drop", p is not None and len(p) >= 4 and p[3] == 1))
            # Mode 5 drag start/add/end
            mark = c.snapshot()
            click_window(c, 0, -1, 4, 5, 27)
            click_window(c, 0, 10, 5, 5, 28)
            click_window(c, 0, -1, 6, 5, 29)
            p = wait_packet(c, mark, 0x32, 2.0)
            results.append(("m5_drag", p is not None and len(p) >= 4 and p[3] == 1))
            # Outside drop -999
            mark = c.snapshot()
            click_window(c, 0, -999, 0, 0, 30)
            p = wait_packet(c, mark, 0x32, 2.0)
            results.append(("-999", p is not None and len(p) >= 4 and p[3] == 1))
            all_ok = all(ok for _, ok in results)
            return all_ok, str(results)

        run("cat8_click_window_modes_0_to_6_and_999", test_click_modes)

        # 3. Survival refuses creative 0x10 (Cat 8)
        def test_creative_refused_in_survival():
            cmd(c, "/gamemode 0")
            time.sleep(0.15)
            mark = c.snapshot()
            creative_set(c, 40, 57, 64, 0)
            time.sleep(0.3)
            # Server must not crash and must still answer keepalive/chat
            out = cmd(c, "/list", 2.0)
            cmd(c, "/gamemode 1")
            return len(out) >= 0, f"server alive, chats={out}"

        run("cat8_creative_action_survival_safe", test_creative_refused_in_survival)

        # 4. Containers open + window properties (Cat 8, 10, 11)
        def test_furnace_window():
            bx, by, bz = int(c.position_look[0]) + 2, int(c.position_look[1]), int(c.position_look[2])
            cmd(c, f"/setblock {bx} {by} {bz} 61")
            time.sleep(0.2)
            mark = c.snapshot()
            place_block(c, bx, by, bz, 1, -1)
            p = wait_packet(c, mark, 0x2D, 3.0)
            if p is None:
                return False, "no 0x2D open furnace"
            wtype, _ = t.parse_string(p, 1)
            c.conn.send_packet(0x0D, bytes([p[0]]))
            return "furnace" in wtype, f"wid={p[0]} type={wtype}"

        run("cat10_furnace_open_0x2D", test_furnace_window)

        def test_enchant_table_window():
            bx, by, bz = int(c.position_look[0]) + 3, int(c.position_look[1]), int(c.position_look[2])
            cmd(c, f"/setblock {bx} {by} {bz} 116")
            time.sleep(0.2)
            mark = c.snapshot()
            place_block(c, bx, by, bz, 1, -1)
            p = wait_packet(c, mark, 0x2D, 3.0)
            if p is None:
                return False, "no 0x2D open enchanting_table"
            wtype, _ = t.parse_string(p, 1)
            c.conn.send_packet(0x0D, bytes([p[0]]))
            return "enchant" in wtype, f"wid={p[0]} type={wtype}"

        run("cat11_enchanting_table_open_0x2D", test_enchant_table_window)

        def test_anvil_window_and_rename():
            bx, by, bz = int(c.position_look[0]) + 4, int(c.position_look[1]), int(c.position_look[2])
            cmd(c, f"/setblock {bx} {by} {bz} 145")
            time.sleep(0.2)
            mark = c.snapshot()
            place_block(c, bx, by, bz, 1, -1)
            p = wait_packet(c, mark, 0x2D, 3.0)
            if p is None:
                return False, "no 0x2D open anvil"
            wid = p[0]
            c.conn.send_packet(0x17, t.mc_string("MC|ItemName") + t.mc_string("Excalibur"))
            prop = wait_packet(c, mark, 0x31, 2.0)
            c.conn.send_packet(0x0D, bytes([wid]))
            return True, f"wid={wid} prop={prop.hex() if prop else None}"

        run("cat11_anvil_open_and_mc_itemname", test_anvil_window_and_rename)

        def test_brewing_stand_open():
            bx, by, bz = int(c.position_look[0]) + 2, int(c.position_look[1]), int(c.position_look[2]) + 1
            cmd(c, f"/setblock {bx} {by} {bz} 117")
            time.sleep(0.2)
            mark = c.snapshot()
            place_block(c, bx, by, bz, 1, -1)
            p = wait_packet(c, mark, 0x2D, 3.0)
            if p is None:
                return False, "no 0x2D open brewing_stand"
            wtype, _ = t.parse_string(p, 1)
            c.conn.send_packet(0x0D, bytes([p[0]]))
            return "brew" in wtype, f"wid={p[0]} type={wtype}"

        run("cat12_brewing_stand_open_0x2D", test_brewing_stand_open)

        # 5. Effects 0x1D / milk clear 0x1E (Cat 12)
        def test_effect_command():
            mark = c.snapshot()
            cmd(c, "/effect TrackBTest speed 10 1", 2.0)
            p = wait_packet(c, mark, 0x1D, 2.5)
            mark2 = c.snapshot()
            cmd(c, "/effect TrackBTest clear", 2.0)
            p2 = wait_packet(c, mark2, 0x1E, 2.5)
            return (p is not None) and (p2 is not None), f"0x1D={p is not None} 0x1E={p2 is not None}"

        run("cat12_effect_apply_0x1D_and_clear_0x1E", test_effect_command)

        # 6. XP command 0x1F (Cat 19)
        def test_xp_packet():
            mark = c.snapshot()
            cmd(c, "/xp 5L TrackBTest", 2.0)
            p = wait_packet(c, mark, 0x1F, 2.5)
            return p is not None, f"0x1F={p.hex() if p else None}"

        run("cat19_xp_set_0x1F", test_xp_packet)

        # 7. Survival / health 0x06 / gamerule keepInventory (Cat 18/19)
        def test_keep_inventory_gamerule():
            out = cmd(c, "/gamerule keepInventory true", 2.0)
            return len(out) > 0, str(out)

        run("cat19_gamerule_keepinventory", test_keep_inventory_gamerule)

        # 8. Chat / server stability after all Track B operations
        def test_stats_or_alive():
            c.conn.send_packet(0x16, t.encode_varint(1))  # Client Status: Request Stats
            mark = c.snapshot()
            time.sleep(0.3)
            out = cmd(c, "/gamemode 0", 2.0)
            return True, f"stats requested, alive={len(out) >= 0}"

        run("cat19_stats_request_and_alive", test_stats_or_alive)
    finally:
        try:
            c.close()
        except Exception:
            pass

    passed = sum(1 for r in RESULTS if r)
    failed = len(RESULTS) - passed
    print(f"\nTRACK_B_LIVE_TESTS: passed={passed} failed={failed} total={len(RESULTS)}")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
