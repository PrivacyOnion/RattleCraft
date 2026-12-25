#!/usr/bin/env python3
"""RC-30 (issue #33) verification: closed-by-default operator access.

Checks both static invariants in src/main.rt and live protocol 47 behavior:
  a) Fresh server without --op nor ops.txt: Stranger is denied op commands.
  b) Server with --op Admin (and --op=Helper:2): Admin/Helper have expected
     levels, /op Bob promotes Bob, Stranger stays denied.
  c) Server with ops.txt: FileOp / LowOp get configured levels; comments ignored.
  d) Server with preexisting aura-rattle-state.txt (AO PersistedOp 4):
     existing operator is preserved and merged with ops.txt without override.
  e) Server stdin console: `op ConsoleOp` grants op live (0x1A = 28),
     `deop ConsoleOp` revokes it live (0x1A = 24), `stop` exits cleanly.

Usage:
    RATTLECRAFT_BIN=$PWD/target/release/aura_rattle python3 tests/test_rc30_ops_closed.py
"""
import json
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_RT = os.path.join(REPO_ROOT, "src", "main.rt")
BIN_PATH = os.environ.get(
    "RATTLECRAFT_BIN",
    os.path.join(REPO_ROOT, "target", "release", "aura_rattle"),
)

RESULTS = []


def check(name, ok, detail=""):
    ok = bool(ok)
    RESULTS.append((name, ok, detail))
    suffix = f" -- {detail}" if detail else ""
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{suffix}", flush=True)
    return ok


def free_port():
    while True:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        if port != 25566:
            return port


def encode_varint(value):
    value &= 0xFFFFFFFF
    out = bytearray()
    while True:
        if value < 128:
            out.append(value)
            return bytes(out)
        out.append((value & 0x7F) | 0x80)
        value >>= 7


def decode_varint(data, pos=0):
    result = 0
    shift = 0
    while True:
        if pos >= len(data):
            raise ValueError("truncated varint")
        b = data[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result & 0xFFFFFFFF, pos
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")


def recv_varint(sock):
    result = 0
    shift = 0
    while True:
        b = sock.recv(1)
        if not b:
            raise EOFError("socket closed")
        val = b[0]
        result |= (val & 0x7F) << shift
        if not (val & 0x80):
            return result & 0xFFFFFFFF
        shift += 7
        if shift > 35:
            raise ValueError("varint too long")


def recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("socket closed")
        buf.extend(chunk)
    return bytes(buf)


def mc_string(text):
    raw = text.encode("utf-8")
    return encode_varint(len(raw)) + raw


def parse_string(data, pos=0):
    length, pos = decode_varint(data, pos)
    end = pos + length
    if end > len(data):
        raise ValueError("truncated string")
    return data[pos:end].decode("utf-8", errors="replace"), end


def chat_text(raw):
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return str(obj.get("text", raw))
        return str(obj)
    except Exception:
        return raw


class MiniClient:
    def __init__(self, port, name):
        self.port = port
        self.name = name
        self.sock = None
        self.threshold = -1
        self.eid = None
        self.lock = threading.Lock()
        self.send_lock = threading.Lock()
        self.events = []
        self.stop_ev = threading.Event()
        self.reader = None

    def _send_raw(self, pid, payload):
        body = encode_varint(pid) + payload
        if self.threshold >= 0:
            if len(body) >= self.threshold:
                comp = zlib.compress(body)
                inner = encode_varint(len(body)) + comp
            else:
                inner = encode_varint(0) + body
        else:
            inner = body
        frame = encode_varint(len(inner)) + inner
        with self.send_lock:
            self.sock.sendall(frame)

    def _recv_packet(self):
        length = recv_varint(self.sock)
        frame = recv_exact(self.sock, length)
        if self.threshold >= 0:
            dlen, pos = decode_varint(frame, 0)
            rest = frame[pos:]
            if dlen > 0:
                body = zlib.decompress(rest)
            else:
                body = rest
        else:
            body = frame
        pid, pos = decode_varint(body, 0)
        return pid, body[pos:]

    def connect(self, timeout=8.0):
        self.sock = socket.create_connection(("127.0.0.1", self.port), timeout=5.0)
        self.sock.settimeout(5.0)
        # Handshake -> login (next state = 2)
        hs = encode_varint(47) + mc_string("127.0.0.1") + struct.pack(">H", self.port) + encode_varint(2)
        self._send_raw(0x00, hs)
        # Login Start
        self._send_raw(0x00, mc_string(self.name))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            pid, payload = self._recv_packet()
            if pid == 0x03:
                self.threshold, _ = decode_varint(payload, 0)
            elif pid == 0x02:
                break
            elif pid == 0x00:
                msg, _ = parse_string(payload, 0)
                raise RuntimeError(f"login rejected: {chat_text(msg)}")
        else:
            raise TimeoutError("login timed out")
        # Now play state
        self.sock.settimeout(0.5)
        self.reader = threading.Thread(target=self._loop, daemon=True)
        self.reader.start()
        if not self.wait_until(lambda: self.eid is not None, timeout=6.0):
            raise TimeoutError("Join Game (0x01) not received")
        # Wait until initial spawn position (0x08) and op status (0x1A) arrive
        # so cold chunk streaming does not delay the first command past timeout.
        self.wait_until(
            lambda: any(p == 0x08 for p, _ in self.events)
            and any(p == 0x1A for p, _ in self.events),
            timeout=5.0,
        )

    def _loop(self):
        while not self.stop_ev.is_set():
            try:
                pid, payload = self._recv_packet()
            except socket.timeout:
                continue
            except Exception:
                break
            if pid == 0x00:
                try:
                    self._send_raw(0x00, payload)
                except Exception:
                    break
                continue
            if pid == 0x01 and self.eid is None and len(payload) >= 4:
                self.eid = struct.unpack(">i", payload[:4])[0]
            with self.lock:
                self.events.append((pid, payload))

    def snapshot(self):
        with self.lock:
            return len(self.events)

    def events_since(self, mark):
        with self.lock:
            return list(self.events[mark:])

    def chats_since(self, mark):
        out = []
        for pid, payload in self.events_since(mark):
            if pid == 0x02:
                try:
                    raw, _ = parse_string(payload, 0)
                    out.append(chat_text(raw))
                except Exception:
                    pass
        return out

    def op_statuses_since(self, mark):
        out = []
        for pid, payload in self.events_since(mark):
            if pid == 0x1A and len(payload) >= 2:
                # Matches server's admin_op_status_payload (varint eid + u8 status)
                try:
                    eid, pos = decode_varint(payload, 0)
                    if pos < len(payload) and eid == self.eid:
                        out.append(payload[pos])
                except Exception:
                    pass
        return out

    def send_chat(self, text):
        self._send_raw(0x01, mc_string(text))

    def wait_until(self, pred, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if pred():
                return True
            time.sleep(0.03)
        return False

    def close(self):
        self.stop_ev.set()
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass


def wait_port(port, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except Exception:
            time.sleep(0.1)
    return False


class TempServer:
    def __init__(self, extra_args=None, files=None, use_stdin=False):
        self.tmpdir = tempfile.TemporaryDirectory(prefix="rc30_test_")
        self.port = free_port()
        self.extra_args = list(extra_args or [])
        self.files = dict(files or {})
        self.use_stdin = use_stdin
        self.proc = None

    def __enter__(self):
        for rel, content in self.files.items():
            path = os.path.join(self.tmpdir.name, rel)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
        cmd = [BIN_PATH, str(self.port)] + self.extra_args
        self.proc = subprocess.Popen(
            cmd,
            cwd=self.tmpdir.name,
            stdin=subprocess.PIPE if self.use_stdin else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        if not wait_port(self.port, timeout=10.0):
            self.__exit__(None, None, None)
            raise RuntimeError(f"server failed to bind port {self.port}")
        return self

    def send_console(self, line):
        assert self.proc and self.proc.stdin
        self.proc.stdin.write(line.rstrip("\n") + "\n")
        self.proc.stdin.flush()

    def __exit__(self, exc_type, exc, tb):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=3.0)
        self.tmpdir.cleanup()


def is_refused(client, cmd, timeout=4.0):
    mark = client.snapshot()
    client.send_chat(cmd)
    ok = client.wait_until(
        lambda: any("Permission refusee" in m for m in client.chats_since(mark)),
        timeout=timeout,
    )
    return ok, client.chats_since(mark)


def is_allowed(client, cmd, needle, timeout=6.0):
    mark = client.snapshot()
    client.send_chat(cmd)
    ok = client.wait_until(
        lambda: any(
            needle in m and "Permission refusee" not in m
            for m in client.chats_since(mark)
        ),
        timeout=timeout,
    )
    return ok, client.chats_since(mark)


def run_static_checks():
    with open(MAIN_RT, "r", encoding="utf-8") as f:
        src = f.read()

    check(
        "static: no `if g.ops.is_empty() { return 4; }`",
        re.search(r"if\s+g\.ops\.is_empty\(\)\s*\{\s*return\s+4;\s*\}", src) is None,
    )
    check(
        "static: no `let bootstrap = g.ops.is_empty();`",
        "let bootstrap = g.ops.is_empty();" not in src,
    )
    check(
        "static: no `g.ops.is_empty() ||` anywhere",
        "g.ops.is_empty() ||" not in src,
    )
    check(
        "static: ops.txt loader present",
        "fn load_ops_file(" in src and "load_ops_file(&world);" in src,
    )
    check(
        "static: --op CLI parser present",
        '"--op"' in src and '"--op="' in src,
    )
    check(
        "static: stdin console loop present",
        "fn console_loop(" in src and "std::io::stdin()" in src,
    )
    for cmd in ('"/save-all"', '"/save-off"', '"/save-on"', '"/stop"',
                '"/export-anvil"', '"/import-anvil"', '"/give"', '"/donner"',
                '"/clear"', '"/xp"', '"/enchant"', '"/gamerule"',
                '"/worldborder"', '"/setworldspawn"', '"/spawnpoint"',
                '"/commandblock"', '"/nether"', '"/overworld"', '"/end"',
                '"/vehicle"', '"/difficulty"', '"/defaultgamemode"',
                '"/replaceitem"', '"/perm"'):
        check(f"static: guard references {cmd}", cmd in src)


def run_live_tests():
    if not os.path.isfile(BIN_PATH) or not os.access(BIN_PATH, os.X_OK):
        check("live: binary executable", False, f"not found: {BIN_PATH}")
        return

    # (a) Fresh server without --op nor ops.txt
    with TempServer() as srv:
        c = MiniClient(srv.port, "Stranger")
        c.connect()
        try:
            op_st = c.op_statuses_since(0)
            check("a: fresh Stranger receives op status 24 (level 0)",
                  24 in op_st, f"statuses={op_st}")
            denied_cmds = [
                "/op Stranger",
                "/OP Stranger",
                "/tp 10 80 10",
                "/setblock 10 80 10 1",
                "/gamemode 1",
                "/save-all",
                "/stop",
                "/give 1 64",
                "/give Stranger diamond 1",
                "/donner 1 1",
                "/difficulty 0",
                "/gamerule doDaylightCycle false",
                "/worldborder set 500",
                "/commandblock say hi",
                "/clear",
                "/xp 10",
                "/enchant 0 1",
                "/setworldspawn 0 70 0",
                "/spawnpoint 0 70 0",
                "/nether",
                "/overworld",
                "/end",
                "/vehicle boat",
                "/defaultgamemode 0",
                "/replaceitem entity Stranger slot.hotbar.0 stone 1",
                "/kill",
                "/ban-ip 1.2.3.4",
                "/plugins reload",
                "/perm add Stranger foo",
            ]
            for cmd in denied_cmds:
                ok, msgs = is_refused(c, cmd)
                check(f"a: fresh Stranger refused `{cmd}`", ok, str(msgs[-2:]))
            check("a: server still alive after refused /stop", srv.proc.poll() is None)
        finally:
            c.close()

    # (b) Server with --op Admin and --op=Helper:2
    with TempServer(extra_args=["--op", "Admin", "--op=Helper:2"]) as srv:
        admin = MiniClient(srv.port, "Admin")
        helper = MiniClient(srv.port, "Helper")
        stranger = MiniClient(srv.port, "Stranger")
        bob = MiniClient(srv.port, "Bob")
        admin.connect()
        helper.connect()
        stranger.connect()
        bob.connect()
        try:
            check("b: Admin op status 28 (level 4)",
                  28 in admin.op_statuses_since(0), str(admin.op_statuses_since(0)))
            check("b: Helper op status 26 (level 2)",
                  26 in helper.op_statuses_since(0), str(helper.op_statuses_since(0)))
            check("b: Stranger op status 24 (level 0)",
                  24 in stranger.op_statuses_since(0), str(stranger.op_statuses_since(0)))

            ok, msgs = is_allowed(admin, "/tp 20 80 20", "Teleporte")
            check("b: Admin can /tp", ok, str(msgs[-2:]))
            ok, msgs = is_allowed(admin, "/gamemode 1", "Gamemode 1")
            check("b: Admin can /gamemode 1", ok, str(msgs[-2:]))
            ok, msgs = is_allowed(admin, "/save-all", "Monde sauvegarde")
            check("b: Admin can /save-all", ok, str(msgs[-2:]))

            ok, msgs = is_allowed(helper, "/gamemode 1", "Gamemode 1")
            check("b: Helper (lvl 2) can /gamemode 1", ok, str(msgs[-2:]))
            ok, msgs = is_refused(helper, "/op Helper")
            check("b: Helper (lvl 2) refused /op", ok, str(msgs[-2:]))
            ok, msgs = is_refused(helper, "/save-all")
            check("b: Helper (lvl 2) refused /save-all", ok, str(msgs[-2:]))

            bob_mark = bob.snapshot()
            ok, msgs = is_allowed(admin, "/op Bob", "Bob est op")
            check("b: Admin can /op Bob", ok, str(msgs[-2:]))
            bob_promoted = bob.wait_until(lambda: 28 in bob.op_statuses_since(bob_mark), timeout=2.0)
            check("b: Bob receives 0x1A=28 live", bob_promoted, str(bob.op_statuses_since(bob_mark)))
            ok, msgs = is_allowed(bob, "/gamemode 0", "Gamemode 0")
            check("b: promoted Bob can /gamemode 0", ok, str(msgs[-2:]))

            ok, msgs = is_refused(stranger, "/op Stranger")
            check("b: Stranger stays refused /op", ok, str(msgs[-2:]))
            ok, msgs = is_refused(stranger, "/tp 0 70 0")
            check("b: Stranger stays refused /tp", ok, str(msgs[-2:]))
        finally:
            for cl in (admin, helper, stranger, bob):
                cl.close()

    # (c) Server with ops.txt
    ops_txt = "# operators file\n\nFileOp\nLowOp:2\nfileop:1\n"
    with TempServer(files={"ops.txt": ops_txt}) as srv:
        fop = MiniClient(srv.port, "FileOp")
        lop = MiniClient(srv.port, "LowOp")
        stranger = MiniClient(srv.port, "Stranger")
        fop.connect()
        lop.connect()
        stranger.connect()
        try:
            check("c: FileOp op status 28 (level 4, duplicate ignored)",
                  28 in fop.op_statuses_since(0), str(fop.op_statuses_since(0)))
            check("c: LowOp op status 26 (level 2)",
                  26 in lop.op_statuses_since(0), str(lop.op_statuses_since(0)))
            ok, msgs = is_allowed(fop, "/save-all", "Monde sauvegarde")
            check("c: FileOp can /save-all", ok, str(msgs[-2:]))
            ok, msgs = is_allowed(lop, "/tp 12 80 12", "Teleporte")
            check("c: LowOp can /tp", ok, str(msgs[-2:]))
            ok, msgs = is_refused(lop, "/save-all")
            check("c: LowOp refused /save-all", ok, str(msgs[-2:]))
            ok, msgs = is_refused(stranger, "/op Stranger")
            check("c: Stranger refused /op with ops.txt", ok, str(msgs[-2:]))
        finally:
            for cl in (fop, lop, stranger):
                cl.close()

    # (d) Preexisting aura-rattle-state.txt preserves existing ops over ops.txt
    state_txt = "AO PersistedOp 4\n"
    ops_txt = "PersistedOp:2\nMergedOp:4\n"
    with TempServer(files={"aura-rattle-state.txt": state_txt, "ops.txt": ops_txt}) as srv:
        pop = MiniClient(srv.port, "PersistedOp")
        mop = MiniClient(srv.port, "MergedOp")
        stranger = MiniClient(srv.port, "Stranger")
        pop.connect()
        mop.connect()
        stranger.connect()
        try:
            check("d: PersistedOp keeps level 4 (0x1A=28)",
                  28 in pop.op_statuses_since(0), str(pop.op_statuses_since(0)))
            ok, msgs = is_allowed(pop, "/save-all", "Monde sauvegarde")
            check("d: PersistedOp can /save-all", ok, str(msgs[-2:]))
            check("d: MergedOp from ops.txt has level 4 (0x1A=28)",
                  28 in mop.op_statuses_since(0), str(mop.op_statuses_since(0)))
            ok, msgs = is_refused(stranger, "/save-all")
            check("d: Stranger still refused", ok, str(msgs[-2:]))
        finally:
            for cl in (pop, mop, stranger):
                cl.close()

    # (e) Console stdin: op, deop, stop
    with TempServer(use_stdin=True) as srv:
        cop = MiniClient(srv.port, "ConsoleOp")
        cop.connect()
        try:
            ok, msgs = is_refused(cop, "/save-all")
            check("e: ConsoleOp initially refused /save-all", ok, str(msgs[-2:]))
            mark = cop.snapshot()
            srv.send_console("op ConsoleOp")
            got_op = cop.wait_until(lambda: 28 in cop.op_statuses_since(mark), timeout=3.0)
            check("e: stdin `op ConsoleOp` grants 0x1A=28 live",
                  got_op, str(cop.op_statuses_since(mark)))
            ok, msgs = is_allowed(cop, "/save-all", "Monde sauvegarde")
            check("e: ConsoleOp can /save-all after console op", ok, str(msgs[-2:]))

            mark2 = cop.snapshot()
            srv.send_console("deop ConsoleOp")
            got_deop = cop.wait_until(lambda: 24 in cop.op_statuses_since(mark2), timeout=3.0)
            check("e: stdin `deop ConsoleOp` sends 0x1A=24 live",
                  got_deop, str(cop.op_statuses_since(mark2)))
            ok, msgs = is_refused(cop, "/save-all")
            check("e: ConsoleOp refused /save-all after console deop", ok, str(msgs[-2:]))
        finally:
            cop.close()
        srv.send_console("stop")
        rc = srv.proc.wait(timeout=5.0)
        check("e: stdin `stop` exits cleanly with code 0", rc == 0, f"rc={rc}")


def main():
    run_static_checks()
    run_live_tests()
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"\nRC-30 summary: {passed}/{total} checks passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
