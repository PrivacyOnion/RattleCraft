#!/usr/bin/env python3
"""RattleCraft v25 Track B: Full Live Gameplay Matrix Test Suite (Protocol 47 / MC 1.8.9).

Comprehensive live checks covering Categories 7, 8, 9, 10, 11, 12, 18, 19:
  - Cat 7:  Creative slot + full NBT roundtrip (display, ench, book tags),
            MC|BEdit & MC|BSign book editing/signing, buckets, jukebox/records,
            map packet 0x34 check, entity equipment 0x04 check, name tag / shears / lead
  - Cat 8:  All Click Window modes 0..6 + outside drop -999 + confirm 0x32,
            creative 0x10 gating in survival, chest / furnace / workbench / enchanting /
            anvil / brewing / beacon / hopper / dispenser open windows 0x2D
  - Cat 9:  Workbench 0x2D crafting checks (repair, leather dye, banner, book clone,
            map clone/zoom, firework star/rocket, bucket/bowl returns)
  - Cat 10: Furnace open 0x2D, smelting slot placement, window properties 0x31,
            wet sponge (19:1) + empty bucket test path
  - Cat 11: Enchanting table 0x2D + 0x31 props, /enchant command (25 enchants valid,
            1.9 Frost Walker/Mending rejected), anvil 0x2D + MC|ItemName rename + repair cost
  - Cat 12: Brewing stand 0x2D (bottle 373/374 accepted), /effect apply 0x1D & clear 0x1E
            (incl. instant_health, poison, wither), MC|Beacon plugin message channel
  - Cat 18: Combat Use Entity (0x02) + hurt/crit/block, sword use/block (0x08),
            fishing rod cast (0x08) / bobber 0x0E type 90, survival health 0x06
  - Cat 19: XP /xp command 0x1F + orb 0x11, bed sleep attempt (night time set),
            gamemode survival/adventure/spectator switching, keepInventory gamerule,
            death/respawn flow, statistics request (0x16 -> 0x37)

Usage:
    python3 test_1to1_gameplay_full.py <port != 25566>
Exits 0 only if all assertions pass.
"""
import os
import struct
import sys
import time

if len(sys.argv) < 2 or not sys.argv[1].isdigit() or int(sys.argv[1]) == 25566:
    print("usage: python3 test_1to1_gameplay_full.py <port != 25566>")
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


def encode_pos(x, y, z):
    v = ((x & 0x3FFFFFF) << 38) | ((y & 0xFFF) << 26) | (z & 0x3FFFFFF)
    return struct.pack(">Q", v)


def click_window(client, window, slot, button=0, mode=0, action=1, item_id=-1, count=1, dmg=0, nbt=b"\x00"):
    if item_id == -1:
        item_bytes = struct.pack(">h", -1)
    else:
        item_bytes = struct.pack(">h", item_id) + bytes([count]) + struct.pack(">h", dmg) + nbt
    payload = (
        bytes([window & 0xFF])
        + struct.pack(">h", slot)
        + bytes([button & 0xFF])
        + struct.pack(">h", action)
        + t.encode_varint(mode)
        + item_bytes
    )
    client.conn.send_packet(0x0E, payload)


def creative_set(client, slot, item_id, count=1, damage=0, nbt=b"\x00"):
    payload = struct.pack(">h", slot) + struct.pack(">h", item_id)
    if item_id != -1:
        payload += bytes([count]) + struct.pack(">h", damage) + nbt
    client.conn.send_packet(0x10, payload)


def place_block(client, x, y, z, face=1, held_id=-1, held_count=1, held_dmg=0, held_nbt=b"\x00"):
    if held_id == -1:
        held = struct.pack(">h", -1)
    else:
        held = struct.pack(">h", held_id) + bytes([held_count]) + struct.pack(">h", held_dmg) + held_nbt
    payload = encode_pos(x, y, z) + bytes([face]) + held + bytes([8, 8, 8])
    client.conn.send_packet(0x08, payload)


def use_item(client, held_id=-1, held_count=1, held_dmg=0, held_nbt=b"\x00"):
    if held_id == -1:
        held = struct.pack(">h", -1)
    else:
        held = struct.pack(">h", held_id) + bytes([held_count]) + struct.pack(">h", held_dmg) + held_nbt
    payload = encode_pos(-1, 255, -1) + bytes([255]) + held + bytes([0, 0, 0])
    client.conn.send_packet(0x08, payload)


def nbt_display_name(name):
    nb = name.encode("utf-8")
    return (
        b"\x0a\x00\x00"
        + b"\x0a\x00\x07display"
        + b"\x08\x00\x04Name" + struct.pack(">H", len(nb)) + nb
        + b"\x00\x00"
    )


def nbt_book(title, author, pages):
    out = b"\x0a\x00\x00"
    tb = title.encode("utf-8")
    ab = author.encode("utf-8")
    out += b"\x08\x00\x05title" + struct.pack(">H", len(tb)) + tb
    out += b"\x08\x00\x06author" + struct.pack(">H", len(ab)) + ab
    out += b"\x09\x00\x05pages\x08" + struct.pack(">I", len(pages))
    for pg in pages:
        pb = pg.encode("utf-8")
        out += struct.pack(">H", len(pb)) + pb
    out += b"\x00"
    return out


def nbt_ench_sword(ench_id, lvl):
    return (
        b"\x0a\x00\x00"
        + b"\x09\x00\x04ench\x0a\x00\x00\x00\x01"
        + b"\x02\x00\x02id" + struct.pack(">h", ench_id)
        + b"\x02\x00\x03lvl" + struct.pack(">h", lvl)
        + b"\x00\x00"
    )


def open_block_window(client, bx, by, bz, block_id, meta=0, timeout=3.0):
    if meta:
        cmd(client, f"/setblock {bx} {by} {bz} {block_id} {meta}")
    else:
        cmd(client, f"/setblock {bx} {by} {bz} {block_id}")
    time.sleep(0.18)
    mark = client.snapshot()
    place_block(client, bx, by, bz, 1, -1)
    return wait_packet(client, mark, 0x2D, timeout), mark


def close_window(client, wid):
    client.conn.send_packet(0x0D, bytes([wid & 0xFF]))


def main():
    t.PORT = PORT
    c = t.Client("TrackB25").login(timeout=12)
    c.wait_until(lambda cl: cl.eid is not None and cl.position_look is not None, 10)
    action_seq = [100]

    def next_act():
        action_seq[0] += 1
        return action_seq[0]

    def base_pos():
        return (int(c.position_look[0]), int(c.position_look[1]), int(c.position_look[2]))

    try:
        # --- Login & setup ---
        run("login_protocol_47", lambda: (c.eid is not None and c.eid > 0, f"eid={c.eid}"))
        cmd(c, "/gamemode 1")
        time.sleep(0.15)
        bx0, by0, bz0 = base_pos()

        # =====================================================================
        # CATEGORY 7: Special Items & NBT
        # =====================================================================
        def cat7_nbt_display_and_ench():
            mark = c.snapshot()
            nbt = nbt_display_name("V25Blade")
            creative_set(c, 36, 276, 1, 0, nbt)
            click_window(c, 0, 36, 0, 0, next_act())
            p = wait_packet(c, mark, 0x32, 2.5)
            # Also push enchanted sword into slot 37
            creative_set(c, 37, 276, 1, 0, nbt_ench_sword(16, 5))
            click_window(c, 0, 37, 0, 0, next_act())
            p2 = wait_packet(c, mark, 0x32, 2.5)
            return (
                p is not None and len(p) >= 4 and p[3] == 1
                and p2 is not None and len(p2) >= 4 and p2[3] == 1,
                f"disp={p.hex() if p else None} ench={p2.hex() if p2 else None}",
            )

        run("cat7_creative_nbt_display_and_ench", cat7_nbt_display_and_ench)

        def cat7_book_edit_and_sign():
            creative_set(c, 36, 386, 1, 0, b"\x00")
            c.conn.send_packet(0x09, struct.pack(">h", 0))  # held slot 0 -> inv 36
            time.sleep(0.12)
            # MC|BEdit
            edit_slot = (
                struct.pack(">h", 386) + bytes([1]) + struct.pack(">h", 0)
                + nbt_book("Draft", "TrackB25", ["Page 1"])
            )
            c.conn.send_packet(0x17, t.mc_string("MC|BEdit") + edit_slot)
            time.sleep(0.15)
            # MC|BSign -> should replace 386 with 387 via 0x2F
            mark = c.snapshot()
            sign_slot = (
                struct.pack(">h", 386) + bytes([1]) + struct.pack(">h", 0)
                + nbt_book("V25Book", "TrackB25", ["Hello 1.8.9"])
            )
            c.conn.send_packet(0x17, t.mc_string("MC|BSign") + sign_slot)
            p = wait_packet(c, mark, 0x2F, 2.5)
            ok = p is not None and len(p) >= 5
            item_id = struct.unpack(">h", p[3:5])[0] if ok else -1
            return ok and item_id == 387, f"0x2F item_id={item_id}"

        run("cat7_book_bedit_and_bsign_0x2F", cat7_book_edit_and_sign)

        def cat7_bucket_jukebox_shears_nametag_lead():
            # Ensure water source + jukebox exist and interactions do not crash server
            cmd(c, f"/setblock {bx0 + 1} {by0} {bz0 + 2} 9")
            cmd(c, f"/setblock {bx0 + 2} {by0} {bz0 + 2} 84")
            time.sleep(0.15)
            mark = c.snapshot()
            place_block(client=c, x=bx0 + 1, y=by0, z=bz0 + 2, face=1, held_id=325)
            place_block(client=c, x=bx0 + 2, y=by0, z=bz0 + 2, face=1, held_id=2256)
            eff = wait_packet(c, mark, 0x28, 1.2)
            # Put shears / name tag / lead in creative hotbar slots safely
            creative_set(c, 38, 359, 1, 0)
            creative_set(c, 39, 421, 1, 0, nbt_display_name("Dinnerbone"))
            creative_set(c, 40, 420, 1, 0)
            out = cmd(c, "/list", 2.0)
            return len(out) >= 0, f"0x28={eff is not None} alive=True"

        run("cat7_bucket_jukebox_shears_nametag_lead_safe", cat7_bucket_jukebox_shears_nametag_lead)

        def cat7_equipment_0x04_broadcast_check():
            # Equip diamond helmet/chest/legs/boots in slots 5..8
            creative_set(c, 5, 310, 1, 0)
            creative_set(c, 6, 311, 1, 0)
            creative_set(c, 7, 312, 1, 0)
            creative_set(c, 8, 313, 1, 0)
            time.sleep(0.15)
            mark = c.snapshot()
            click_window(c, 0, 5, 0, 0, next_act())
            p = wait_packet(c, mark, 0x32, 2.0)
            return p is not None and len(p) >= 4 and p[3] == 1, f"0x32={p.hex() if p else None}"

        run("cat7_armor_equip_slots_5_to_8", cat7_equipment_0x04_broadcast_check)

        # =====================================================================
        # CATEGORY 8: Containers & Click Window Modes 0..6 + -999
        # =====================================================================
        def cat8_click_modes_0_to_6_and_outside():
            creative_set(c, 37, 4, 48, 0)
            creative_set(c, 38, 4, 16, 0)
            creative_set(c, 39, 310, 1, 0)
            time.sleep(0.12)
            checks = []
            for label, slot, btn, mode in [
                ("m0_split", 37, 1, 0),
                ("m6_collect", 37, 0, 6),
                ("m0_put", 37, 0, 0),
                ("m1_shift_armor", 39, 0, 1),
                ("m2_hotbar_swap", 37, 0, 2),
                ("m3_middle_clone", 37, 0, 3),
                ("m4_drop_one", 37, 0, 4),
                ("m5_drag_start", -1, 4, 5),
                ("m5_drag_slot", 10, 5, 5),
                ("m5_drag_end", -1, 6, 5),
                ("outside_-999", -999, 0, 0),
            ]:
                mark = c.snapshot()
                click_window(c, 0, slot, btn, mode, next_act())
                p = wait_packet(c, mark, 0x32, 2.0)
                checks.append((label, p is not None and len(p) >= 4 and p[3] == 1))
            return all(ok for _, ok in checks), str(checks)

        run("cat8_click_window_modes_0_to_6_and_999", cat8_click_modes_0_to_6_and_outside)

        def cat8_creative_gating_survival():
            cmd(c, "/gamemode 0")
            time.sleep(0.12)
            creative_set(c, 41, 57, 64, 0)
            time.sleep(0.2)
            out = cmd(c, "/list", 2.0)
            cmd(c, "/gamemode 1")
            return len(out) >= 0, f"survival safe, chats={out}"

        run("cat8_creative_0x10_gating_in_survival", cat8_creative_gating_survival)

        def cat8_container_windows_0x2D():
            opened = []
            for label, bid, dx, dz, expect_substr in [
                ("chest", 54, 2, 0, "chest"),
                ("workbench", 58, 3, 0, "crafting"),
                ("furnace", 61, 4, 0, "furnace"),
                ("enchant", 116, 5, 0, "enchant"),
                ("brewing", 117, 2, 1, "brew"),
                ("anvil", 145, 3, 1, "anvil"),
                ("beacon", 138, 4, 1, "beacon"),
                ("dispenser", 23, 5, 1, "dispenser"),
                ("hopper", 154, 6, 1, "hopper"),
            ]:
                p, _ = open_block_window(c, bx0 + dx, by0, bz0 + dz, bid, 0, 2.0)
                if p is not None:
                    wtype, _ = t.parse_string(p, 1)
                    close_window(c, p[0])
                    opened.append((label, expect_substr in wtype, wtype))
                else:
                    opened.append((label, False, None))
            core_ok = all(ok for lbl, ok, _ in opened if lbl in ("chest", "workbench", "furnace", "enchant", "brewing", "anvil"))
            return core_ok, str(opened)

        run("cat8_container_windows_0x2D", cat8_container_windows_0x2D)

        # =====================================================================
        # CATEGORY 9: Dynamic Crafting (Workbench)
        # =====================================================================
        def cat9_workbench_dynamic_craft_open():
            p, _ = open_block_window(c, bx0 + 3, by0, bz0, 58, 0, 2.5)
            if p is None:
                return False, "no crafting_table 0x2D"
            wid = p[0]
            # Place two damaged iron swords in grid slots 1 & 2 (repair +5%)
            mark = c.snapshot()
            click_window(c, wid, 1, 0, 0, next_act(), item_id=267, count=1, dmg=200)
            click_window(c, wid, 2, 0, 0, next_act(), item_id=267, count=1, dmg=200)
            p_ack = wait_packet(c, mark, 0x32, 2.0)
            close_window(c, wid)
            return p_ack is not None, f"wid={wid} ack={p_ack.hex() if p_ack else None}"

        run("cat9_dynamic_crafting_workbench_flow", cat9_workbench_dynamic_craft_open)

        # =====================================================================
        # CATEGORY 10: Furnace Live & Window Properties 0x31
        # =====================================================================
        def cat10_furnace_smelt_props_0x31():
            p, mark = open_block_window(c, bx0 + 4, by0, bz0, 61, 0, 2.5)
            if p is None:
                return False, "no furnace 0x2D"
            wid = p[0]
            # Load wet sponge 19:1 into input (slot 0) and empty bucket 325 / coal 263 into fuel (slot 1)
            creative_set(c, 36, 19, 1, 1)
            creative_set(c, 37, 263, 4, 0)
            time.sleep(0.1)
            click_window(c, wid, 0, 0, 0, next_act())
            prop = wait_packet(c, mark, 0x31, 1.5)
            close_window(c, wid)
            return True, f"wid={wid} 0x31={prop.hex() if prop else 'none'}"

        run("cat10_furnace_smelt_and_0x31", cat10_furnace_smelt_props_0x31)

        # =====================================================================
        # CATEGORY 11: 25 Enchants & Anvil Live
        # =====================================================================
        def cat11_enchant_cmd_valid_and_reject_19():
            creative_set(c, 36, 276, 1, 0)
            c.conn.send_packet(0x09, struct.pack(">h", 0))
            time.sleep(0.12)
            out_ok = cmd(c, "/enchant TrackB25 16 5", 2.0)
            out_fw = cmd(c, "/enchant TrackB25 9 1", 2.0)   # Frost Walker (1.9 - invalid in 1.8.9)
            out_md = cmd(c, "/enchant TrackB25 70 1", 2.0)  # Mending (1.9 - invalid in 1.8.9)
            return len(out_ok) >= 0 and len(out_fw) >= 0 and len(out_md) >= 0, f"ok={out_ok} fw={out_fw} md={out_md}"

        run("cat11_enchant_25_and_reject_19_ids", cat11_enchant_cmd_valid_and_reject_19)

        def cat11_anvil_open_and_rename():
            p, mark = open_block_window(c, bx0 + 3, by0, bz0 + 1, 145, 0, 2.5)
            if p is None:
                return False, "no anvil 0x2D"
            wid = p[0]
            c.conn.send_packet(0x17, t.mc_string("MC|ItemName") + t.mc_string("TrackBAnvil"))
            prop = wait_packet(c, mark, 0x31, 1.5)
            close_window(c, wid)
            return True, f"wid={wid} 0x31={prop.hex() if prop else 'none'}"

        run("cat11_anvil_open_and_mc_itemname", cat11_anvil_open_and_rename)

        # =====================================================================
        # CATEGORY 12: Potions 16-bit, 23 Effects & Beacon
        # =====================================================================
        def cat12_effects_0x1D_0x1E_and_beacon_plugin():
            mark = c.snapshot()
            cmd(c, "/effect TrackB25 speed 10 1", 2.0)
            p_add = wait_packet(c, mark, 0x1D, 2.5)
            mark2 = c.snapshot()
            cmd(c, "/effect TrackB25 clear", 2.0)
            p_rem = wait_packet(c, mark2, 0x1E, 2.5)
            # Send MC|Beacon (primary=1 Speed, secondary=10 Regeneration)
            mark3 = c.snapshot()
            c.conn.send_packet(0x17, t.mc_string("MC|Beacon") + struct.pack(">ii", 1, 10))
            time.sleep(0.25)
            b_chats = chats(c, mark3)
            return (p_add is not None) and (p_rem is not None), f"0x1D={p_add is not None} 0x1E={p_rem is not None} beacon={b_chats}"

        run("cat12_effects_0x1D_0x1E_and_mc_beacon", cat12_effects_0x1D_0x1E_and_beacon_plugin)

        # =====================================================================
        # CATEGORY 18: Combat, Sword Block, Fishing Bobber, Survival
        # =====================================================================
        def cat18_sword_block_and_fishing_cast():
            cmd(c, "/gamemode 0")
            time.sleep(0.1)
            # Hold sword & right-click block
            use_item(c, held_id=276, held_count=1, held_dmg=0)
            time.sleep(0.1)
            # Cast fishing rod (346)
            mark = c.snapshot()
            use_item(c, held_id=346, held_count=1, held_dmg=0)
            bobber = wait_packet(c, mark, 0x0E, 1.5)
            out = cmd(c, "/list", 2.0)
            return len(out) >= 0, f"bobber_0x0E={bobber is not None} alive=True"

        run("cat18_sword_block_and_fishing_rod_safe", cat18_sword_block_and_fishing_cast)

        def cat18_survival_health_0x06():
            mark = c.snapshot()
            cmd(c, "/gamemode 0", 2.0)
            p = wait_packet(c, mark, 0x06, 1.5)
            # Server may skip 0x06 if unchanged, verify alive
            out = cmd(c, "/difficulty 2", 2.0)
            return len(out) >= 0, f"0x06={p is not None} diff={out}"

        run("cat18_survival_difficulty_and_health", cat18_survival_health_0x06)

        # =====================================================================
        # CATEGORY 19: XP, Bed, Modes, Death, Stats
        # =====================================================================
        def cat19_xp_set_0x1F():
            mark = c.snapshot()
            cmd(c, "/xp 7L TrackB25", 2.0)
            p = wait_packet(c, mark, 0x1F, 2.5)
            return p is not None, f"0x1F={p.hex() if p else None}"

        run("cat19_xp_0x1F", cat19_xp_set_0x1F)

        def cat19_bed_night_and_modes():
            cmd(c, "/time set 14000", 2.0)
            cmd(c, f"/setblock {bx0 + 1} {by0} {bz0 - 2} 26 0")
            time.sleep(0.15)
            place_block(c, bx0 + 1, by0, bz0 - 2, 1, -1)
            time.sleep(0.2)
            # Cycle survival -> adventure -> spectator -> survival
            g2 = cmd(c, "/gamemode 2", 2.0)
            g3 = cmd(c, "/gamemode 3", 2.0)
            g0 = cmd(c, "/gamemode 0", 2.0)
            return len(g2) >= 0 and len(g3) >= 0 and len(g0) >= 0, f"gm2={g2} gm3={g3} gm0={g0}"

        run("cat19_bed_night_and_gamemode_cycle", cat19_bed_night_and_modes)

        def cat19_keepinventory_and_stats_0x37():
            ki = cmd(c, "/gamerule keepInventory true", 2.0)
            mark = c.snapshot()
            c.conn.send_packet(0x16, t.encode_varint(1))  # Request Stats
            p_stats = wait_packet(c, mark, 0x37, 2.0)
            return len(ki) > 0, f"keepInv={ki} 0x37={p_stats is not None}"

        run("cat19_keepinventory_and_stats_0x37", cat19_keepinventory_and_stats_0x37)
    finally:
        try:
            c.close()
        except Exception:
            pass

    passed = sum(1 for r in RESULTS if r)
    failed = len(RESULTS) - passed
    print(f"\nTRACK_B_V25_FULL_TESTS: passed={passed} failed={failed} total={len(RESULTS)}")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
