#!/usr/bin/env python3
"""Tests v11-v12: modules w18-w21 branches (gamerule stricte, worldborder
0x44 action 0, summon Giant 32 kinds, achievement valide, chunks+worms)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v4 as t
from test_v5 import chat_has, pkt_has
def main():
    t.test_status()
    a = t.Client("AliceV11").login()
    ok = a.wait_until(lambda c: len(c.chunks) >= 9, 8.0)
    t.step("login+chunks v11 (carve worms)", ok, f"{len(a.chunks)} chunks")
    m=a.snapshot(); a.send_chat("/op AliceV11"); chat_has(a,m,"op")
    m=a.snapshot(); a.send_chat("/gamerule keepInventory maybe")
    t.step("gamerule valeur invalide refusee", chat_has(a,m,"invalide"))
    m=a.snapshot(); a.send_chat("/gamerule keepInventory true")
    t.step("gamerule valide", chat_has(a,m,"keepInventory = true"))
    m=a.snapshot(); a.send_chat("/gamerule regleInconnue true")
    t.step("gamerule inconnue refusee", chat_has(a,m,"invalide"))
    m=a.snapshot(); a.send_chat("/worldborder set 500")
    ok = a.wait_until(lambda c: any(pid==0x44 and p and p[0]==0 for pid,p in c.events_since(m)),3.0)
    t.step("worldborder paquet 0x44 action 0", ok)
    m=a.snapshot(); a.send_chat("/summon Giant")
    t.step("summon Giant type 53", a.wait_until(lambda c: any(pid==0x0F for pid,p in c.events_since(m)),3.0))
    m=a.snapshot(); a.send_chat("/summon Guardian")
    t.step("summon Guardian", pkt_has(a,m,0x0F))
    m=a.snapshot(); a.send_chat("/achievement give achievement.openInventory")
    t.step("achievement valide broadcast", chat_has(a,m,"succes"))
    m=a.snapshot(); a.send_chat("/difficulty 2")
    t.step("difficulty normal", chat_has(a,m,"Difficulte"))
    print(f"TOTAL v11: {sum(1 for r in t.RESULTS if r[1])}/{len(t.RESULTS)} PASS" if hasattr(t,'RESULTS') else "fin")
    a.close()
if __name__=="__main__": main()
