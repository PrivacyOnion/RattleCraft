#!/usr/bin/env python3
"""Tests Rattlestone v9: recettes 366 w13, plugins home/economie/cooldown, pvar fix."""
import os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t

SUFFIX = os.environ.get("RATTLESTONE_TEST_SUFFIX") or str(int(time.time()) % 100000)
NAME = "V9" + SUFFIX
RESULTS = []
def run(name, fn):
    try:
        ok, detail = fn()
    except Exception as e:
        ok, detail = False, repr(e)
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name} — {detail}")

A = None
def chats(mark):
    out = []
    for pid, pl in A.events_since(mark):
        if pid == 0x02:
            try:
                txt, _ = t.parse_string(pl)
                out.append(t.chat_text(txt))
            except Exception:
                pass
    return out

def wait_chat(mark, needle, timeout=3.0):
    return A.wait_until(lambda c: any(needle in x for x in chats(mark)), timeout)

def slot_results(pid, payload):
    out = []
    try:
        if pid == 0x30:
            out = t.slot_items(payload)
        elif pid == 0x2F and len(payload) > 3:
            item, _ = t.parse_slot(payload, 3)
            out = [item]
    except Exception:
        pass
    return [s for s in out if s and s[0] > 0]

def craft2(items, want):
    # items: list of (slot,item,count,meta); want (id,count,meta)
    for s in range(5):
        t.creative_set(A, s, -1)
    time.sleep(0.15)
    for slot, item, count, meta in items:
        t.creative_set(A, slot, item, count, damage=meta)
    time.sleep(0.15)
    mark = A.snapshot()
    t.click(A, 0, 0)
    seen = []
    def pred(c):
        for pid, pl in c.events_since(mark):
            for s in slot_results(pid, pl):
                seen.append(s)
                if s[0] == want[0] and s[1] == want[1] and s[2] == want[2]:
                    return True
        return False
    ok = A.wait_until(pred, 3.0)
    return ok, f"want={want} seen={seen[:6]}"

def main():
    global A
    def login():
        global A
        A = t.Client(NAME).login(timeout=8)
        ok = A.wait_until(lambda c: c.eid is not None and len(c.chunks) > 0, 5)
        return ok, f"eid={A.eid} chunks={len(A.chunks)} pos={A.position_look}"
    run("login+chunks", login)
    if A is None:
        print("0/1"); return 1
    # gamemode creative pour creative_set (si op bootstrap, sinon deja creatif?)
    A.send_chat("/gamemode 1")
    time.sleep(0.4)
    run("craft melange colorant rouge+jaune=orange x2 (w13 shapeless)",
        lambda: craft2([(1,351,1,1),(2,351,1,11)], (351,2,14)))
    run("craft tapis laine rouge x2 -> 171 meta14 x3 (w13 couleur)",
        lambda: craft2([(1,35,1,14),(2,35,1,14)], (171,3,14)))
    run("craft livre et plume shapeless -> 386 (w13)",
        lambda: craft2([(1,340,1,0),(2,351,1,0),(3,288,1,0)], (386,1,0)))
    def balance0():
        mark=A.snapshot(); A.send_chat("/balance")
        ok=wait_chat(mark,"Coin balance:")
        return ok, str(chats(mark)[-3:])
    run("plugin /balance (pvar)", balance0)
    def pay_insufficient():
        mark=A.snapshot(); A.send_chat("/pay Quelquun")
        ok=wait_chat(mark,"Insufficient")
        return ok, str(chats(mark)[-3:])
    run("plugin /pay solde insuffisant sans duplication", pay_insufficient)
    def sethome():
        mark=A.snapshot(); A.send_chat("/sethome")
        ok=wait_chat(mark,"Home set")
        return ok, str(chats(mark)[-3:])
    run("plugin /sethome", sethome)
    def home_tp():
        A.send_position(20.5, 90.0, 20.5); time.sleep(0.3)
        mark=A.snapshot(); A.send_chat("/home")
        ok=A.wait_until(lambda c: any(pid==0x08 for pid,pl in c.events_since(mark)),3)
        return ok, f"pos={A.position_look} chats={chats(mark)[-2:]}"
    run("plugin /home teleport", home_tp)
    def home_cooldown():
        mark=A.snapshot(); A.send_chat("/home")
        ok=wait_chat(mark,"Cooldown")
        return ok, str(chats(mark)[-3:])
    run("plugin cooldown applique", home_cooldown)
    def kit_cooldown():
        mark=A.snapshot(); A.send_chat("/kit"); time.sleep(0.5)
        mark2=A.snapshot(); A.send_chat("/kit")
        ok=wait_chat(mark2,"Cooldown")
        return ok, str(chats(mark2)[-3:])
    run("plugin /kit cooldown 72000", kit_cooldown)
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} PASS")
    return 0 if all(RESULTS) else 1

if __name__ == "__main__":
    sys.exit(main())
