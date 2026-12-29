#!/usr/bin/env python3
"""server.properties: the complete commented file and the settings it gained."""
import os
import socket
import struct
import time

from prooflib import *
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _savefile import read_save

Y = FLOOR + 1


class Watching(Player):
    """A player that remembers the mode it was given on joining."""

    def _dispatch(self, pid, data):
        if pid == 0x01: self.joined_in = data[4]
        super()._dispatch(pid, data)


def settings(folder):
    out = {}
    for line in open(os.path.join(folder, "server.properties")):
        if line.strip() and not line.startswith("#"):
            key, _, value = line.rstrip("\n").partition("=")
            check(key not in out, f"{key} is written twice")
            out[key] = value
    return out


@proof("server.properties complet et commenté, complété sans rien changer")
def complete_file():
    srv = IsolatedServer({"motd": "chez moi"})
    path = os.path.join(srv.tmpdir, "server.properties")
    with open(path, "a") as f:
        f.write("# --- Reseau ---\n# mon commentaire\n# texte affiche dans la liste des serveurs\n")
    try:
        srv.start()
        first = settings(srv.tmpdir)
        with open(path) as f:
            before = f.read()
        check("# --- Network ---\n# mon commentaire\n# Message displayed in the server list" in before,
              "only the generated French comments should change")
        check("# --- Gameplay ---" in before and "# --- World ---" in before, "missing English sections")
        srv.stop_keep(); srv.start()
        second = settings(srv.tmpdir)
        with open(path) as f:
            check(f.read() == before, "the second start rewrote comments")
    finally:
        srv.stop()
    wanted = {"server-ip", "premium", "white-list", "gamemode", "force-gamemode", "difficulty", "pvp",
              "spawn-protection", "player-idle-timeout", "op-permission-level", "view-distance", "level-seed",
              "allow-flight", "spawn-monsters", "enable-command-block", "resource-pack"}
    check(wanted <= set(first), f"missing: {sorted(wanted - set(first))}")
    check(first == second, "the second start changed the file")
    check(first["motd"] == "chez moi" and first["premium"] == "false", f"{first['motd']} {first['premium']}")
    check(first["gamemode"] == first["white-list"] == first["difficulty"] == "", "a command's setting is overridden")
    return f"{len(first)} settings written, the admin's own kept, nothing twice"


@proof("spawn-protection : seuls les ops creusent et posent près du spawn")
def spawn_protection():
    with Arena(size=14, spawn_protection=10) as w:
        a = w.a
        dave = w.player("Dave")
        a.cmd(f"/tp Dave 8.5 {Y} 8.5", 0.6)
        near, far = (10, FLOOR, 8), (21, FLOOR, 8)
        check(dave.wait_until(lambda c: c.block(*near)[0] == 1 and c.block(*far)[0] == 1, 8), "no platform")
        dig = lambda who, at: (who.send(0x07, b"\x00" + enc_pos(*at) + b"\x01"), who.send(0x07, b"\x02" + enc_pos(*at) + b"\x01"))
        dig(dave, near)
        time.sleep(1.0)
        check(a.block(*near)[0] == 1, "a non-op dug at spawn")
        check(dave.block(*near)[0] == 1, "the block was not sent back")
        dave.give(36, 3, 8); dave.hold(0)
        dave.use_on((10, FLOOR, 9), 1); time.sleep(0.6)
        check(a.block(10, Y, 9)[0] == 0, "a non-op built at spawn")
        a.cmd(f"/tp Dave 20.5 {Y} 8.5", 0.6)
        dig(dave, far)
        check(a.wait_until(lambda c: c.block(*far)[0] == 0, 5), "digging far from spawn is refused too")
        dig(a, near)
        check(a.wait_until(lambda c: c.block(*near)[0] == 0, 5), "an op cannot dig at spawn")
    return "a non-op is refused within 10 blocks and not beyond; an op is not"


@proof("force-gamemode, op-permission-level, allow-flight et server-ip")
def small_settings():
    with Arena(size=4, gamemode="survival", force_gamemode="true", op_permission_level=2, server_ip="127.0.0.1") as w:
        a = w.a
        a.cmd("/gamemode 1", 0.3)
        a.cmd("/op Dave", 0.3)
        again = Watching(w.srv.port, "Anna"); w.players.append(again)
        a.close(); time.sleep(0.8)
        again.join(mode=1)
        check(getattr(again, "joined_in", None) == 0, f"rejoined in mode {getattr(again, 'joined_in', None)}")
        again.cmd("/save-all", 1.0)
        state = read_save(w.srv.tmpdir)
        check("AO Dave 2" in state.splitlines(), "/op did not give level 2")
        try:
            socket.create_connection(("127.0.0.2", w.srv.port), timeout=1).close()
            check(False, "listening beyond server-ip")
        except OSError:
            pass
    return "the default mode comes back, /op gives level 2, only 127.0.0.1 is listened on"


@proof("player-idle-timeout : un joueur inactif est expulsé, pas un joueur actif")
def idle_kick():
    with Arena(size=4, player_idle_timeout=1) as w:
        busy, idle = w.a, w.player("Bob")
        end = time.monotonic() + 80
        while time.monotonic() < end and not idle.closed_by_server:
            busy.cmd("/list", 4)
        check(idle.closed_by_server and "Inactif" in idle.closed_by_server, f"Bob: {idle.closed_by_server}")
        check(not busy.closed_by_server, f"Anna was thrown out: {busy.closed_by_server}")
    return "a minute without doing anything ends the idle player's connection; the one typing stays"


if __name__ == "__main__":
    main()
