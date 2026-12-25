#!/usr/bin/env python3
"""
RC-32 (#35) — Atomic saves, integrity checksum, backup rotation, fallback & clean /stop.

Static + live Protocol 47 test suite (stdlib only).
Spawns isolated servers on ephemeral ports (!= 25566) inside fresh tempdirs,
stops strictly by PID (never pkill).

Usage:
    RATTLECRAFT_BIN=$PWD/target/release/aura_rattle python3 tests/test_rc32_atomic_save.py
"""

import json
import os
import re
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zlib
import struct

HOST = "127.0.0.1"
TIMEOUT = 6.0
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN_PATH = os.environ.get("RATTLECRAFT_BIN") or os.path.join(
    REPO_DIR, "target", "release", "aura_rattle"
)
MAIN_RT = os.path.join(REPO_DIR, "src", "main.rt")
STATE_NAME = "aura-rattle-state.txt"
TMP_NAME = "aura-rattle-state.txt.tmp"
BAK_NAME = "aura-rattle-state.txt.bak"

results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, ok, detail))
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name}" + (f" -- {detail}" if detail else ""))


# ---------------------------------------------------------------------------
# FNV-1a 64-bit checksum verifier (matches save_checksum in src/main.rt)
# ---------------------------------------------------------------------------
def fnv1a_64(data: bytes) -> int:
    h = 0xCBF29CE484222325
    for b in data:
        h ^= b
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def verify_v4_save(text: str):
    """Returns (ok, reason)."""
    lines = text.splitlines()
    if "SAVEFORMAT 4" not in lines:
        return False, "missing SAVEFORMAT 4"
    trimmed = text.rstrip()
    idx = trimmed.rfind("\n")
    if idx < 0:
        return False, "single line file"
    prefix = trimmed[: idx + 1]
    last_line = trimmed[idx + 1 :]
    if not last_line.startswith("END_STATE "):
        return False, f"last line is not END_STATE: {last_line!r}"
    hex_part = last_line[len("END_STATE ") :].strip()
    try:
        expected = int(hex_part, 16)
    except ValueError:
        return False, f"invalid hex checksum: {hex_part!r}"
    actual = fnv1a_64(prefix.encode("utf-8"))
    if actual != expected:
        return False, f"checksum mismatch expected={expected:016x} actual={actual:016x}"
    return True, f"ok ({actual:016x})"


# ---------------------------------------------------------------------------
# Protocol 47 wire helpers
# ---------------------------------------------------------------------------
def write_varint(val: int) -> bytes:
    val &= 0xFFFFFFFF
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if val:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def read_varint_sock(sock: socket.socket) -> int:
    num = 0
    for i in range(5):
        raw = sock.recv(1)
        if not raw:
            raise ConnectionError("EOF reading varint")
        b = raw[0]
        num |= (b & 0x7F) << (7 * i)
        if not (b & 0x80):
            return num
    raise ValueError("VarInt too big")


def read_varint_buf(buf: bytes, pos: int):
    num = 0
    for i in range(5):
        if pos >= len(buf):
            raise ValueError("Truncated varint")
        b = buf[pos]
        pos += 1
        num |= (b & 0x7F) << (7 * i)
        if not (b & 0x80):
            return num, pos
    raise ValueError("VarInt too big")


def write_string(s: str) -> bytes:
    b = s.encode("utf-8")
    return write_varint(len(b)) + b


def read_string_buf(buf: bytes, pos: int):
    ln, pos = read_varint_buf(buf, pos)
    end = pos + ln
    if end > len(buf):
        raise ValueError("Truncated string")
    return buf[pos:end].decode("utf-8", errors="replace"), end


def recv_exact(sock: socket.socket, n: int) -> bytes:
    out = bytearray()
    while len(out) < n:
        chunk = sock.recv(n - len(out))
        if not chunk:
            raise ConnectionError("EOF reading exact")
        out.extend(chunk)
    return bytes(out)


def extract_chat_text(raw: str) -> str:
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            parts = [str(obj.get("text", ""))]
            for ex in obj.get("extra", []):
                if isinstance(ex, dict):
                    parts.append(str(ex.get("text", "")))
                else:
                    parts.append(str(ex))
            return "".join(parts)
    except Exception:
        pass
    return raw


def free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind((HOST, 0))
    port = s.getsockname()[1]
    s.close()
    assert port != 25566
    return port


class IsolatedServer:
    def __init__(self, tmpdir: str, port: int):
        self.tmpdir = tmpdir
        self.port = port
        self.proc = None
        self.log_path = os.path.join(tmpdir, "server-test.log")
        self._log_file = None

    def start(self):
        props = (
            f"server-port={self.port}\n"
            f"motd=RC-32 Atomic Save Test\n"
            f"max-players=5\n"
            f"level-seed=424242\n"
        )
        with open(os.path.join(self.tmpdir, "server.properties"), "w", encoding="utf-8") as f:
            f.write(props)
        os.makedirs(os.path.join(self.tmpdir, "plugins"), exist_ok=True)
        self._log_file = open(self.log_path, "ab+")
        self.proc = subprocess.Popen(
            [BIN_PATH],
            cwd=self.tmpdir,
            stdout=self._log_file,
            stderr=subprocess.STDOUT,
        )
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            try:
                s = socket.create_connection((HOST, self.port), timeout=0.4)
                s.close()
                time.sleep(0.2)
                return
            except OSError:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"Server exited prematurely (rc={self.proc.returncode}): {self.read_log()}")
                time.sleep(0.1)
        raise RuntimeError(f"Server did not bind port {self.port} in time")

    def read_log(self) -> str:
        if self._log_file is not None:
            self._log_file.flush()
        if os.path.exists(self.log_path):
            with open(self.log_path, "r", encoding="utf-8", errors="replace") as f:
                return f.read()
        return ""

    def wait_exit(self, timeout: float = 5.0):
        if self.proc is None:
            return None
        try:
            rc = self.proc.wait(timeout=timeout)
            return rc
        except subprocess.TimeoutExpired:
            return None

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=4.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=2.0)
        self.proc = None
        if self._log_file is not None:
            self._log_file.close()
            self._log_file = None


class Proto47Client:
    def __init__(self, port: int, name: str):
        self.port = port
        self.name = name
        self.sock = socket.create_connection((HOST, port), timeout=TIMEOUT)
        self.sock.settimeout(TIMEOUT)
        self.comp_threshold = -1
        self.chats = []
        self.got_pos = False

    def send_pkt(self, pkt_id: int, payload: bytes = b""):
        inner = write_varint(pkt_id) + payload
        if self.comp_threshold >= 0:
            if len(inner) >= self.comp_threshold:
                body = write_varint(len(inner)) + zlib.compress(inner)
            else:
                body = write_varint(0) + inner
        else:
            body = inner
        self.sock.sendall(write_varint(len(body)) + body)

    def recv_pkt(self):
        length = read_varint_sock(self.sock)
        raw = recv_exact(self.sock, length)
        if self.comp_threshold >= 0:
            data_len, pos = read_varint_buf(raw, 0)
            inner = raw[pos:] if data_len == 0 else zlib.decompress(raw[pos:])
        else:
            inner = raw
        pkt_id, pos = read_varint_buf(inner, 0)
        return pkt_id, inner[pos:]

    def login(self):
        pl = (
            write_varint(47)
            + write_string(HOST)
            + struct.pack(">H", self.port)
            + write_varint(2)
        )
        self.send_pkt(0x00, pl)
        self.send_pkt(0x00, write_string(self.name))
        while True:
            pid, body = self.recv_pkt()
            if pid == 0x03:
                self.comp_threshold, _ = read_varint_buf(body, 0)
            elif pid == 0x02:
                return self
            elif pid == 0x00:
                reason, _ = read_string_buf(body, 0)
                raise RuntimeError(f"Login rejected: {reason}")

    def drain(self, seconds: float = 0.4):
        end = time.monotonic() + seconds
        self.sock.settimeout(TIMEOUT)
        while time.monotonic() < end:
            rem = end - time.monotonic()
            if rem <= 0:
                break
            r, _, _ = select.select([self.sock], [], [], min(0.2, rem))
            if not r:
                continue
            try:
                pid, body = self.recv_pkt()
                if pid == 0x02:
                    raw, _ = read_string_buf(body, 0)
                    self.chats.append(extract_chat_text(raw))
                elif pid == 0x00:
                    self.send_pkt(0x00, body)
                elif pid == 0x08:
                    self.got_pos = True
            except (ConnectionError, OSError, ValueError):
                break

    def wait_for_spawn(self, timeout: float = 8.0):
        end = time.monotonic() + timeout
        self.sock.settimeout(TIMEOUT)
        while time.monotonic() < end and not getattr(self, "got_pos", False):
            rem = end - time.monotonic()
            r, _, _ = select.select([self.sock], [], [], min(0.25, rem))
            if not r:
                continue
            try:
                pid, body = self.recv_pkt()
                if pid == 0x02:
                    raw, _ = read_string_buf(body, 0)
                    self.chats.append(extract_chat_text(raw))
                elif pid == 0x00:
                    self.send_pkt(0x00, body)
                elif pid == 0x08:
                    self.got_pos = True
            except (ConnectionError, OSError, ValueError):
                break
        self.drain(0.3)

    def chat(self, msg: str, wait: float = 0.55):
        before = len(self.chats)
        self.send_pkt(0x01, write_string(msg))
        self.drain(wait)
        return self.chats[before:]

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Static checks
# ---------------------------------------------------------------------------
def run_static_checks():
    with open(MAIN_RT, "r", encoding="utf-8") as f:
        src = f.read()

    check(
        "static: save_state returns bool",
        "fn save_state(world: &World) -> bool" in src,
    )

    m = re.search(r"fn save_state\(world: &World\) -> bool \{(.*?)\n\}", src, re.DOTALL)
    check("static: located save_state body", m is not None)
    if m:
        body = m.group(1)
        idx_dirty_false = body.find("g.dirty = false")
        idx_rename_main = body.find("std::fs::rename(tmp_path, main_path)")
        check(
            "static: dirty = false only AFTER rename",
            idx_dirty_false >= 0 and idx_rename_main >= 0 and idx_dirty_false > idx_rename_main,
            f"dirty_false={idx_dirty_false} rename={idx_rename_main}",
        )
        check(
            "static: END_STATE checksum written",
            "SAVEFORMAT 4" in body and "END_STATE" in body and "save_checksum(" in body,
        )
        check(
            "static: sync_all used in atomic write",
            "sync_all()" in src and "write_file_synced(" in body,
        )
        check(
            "static: backup rotation in save_state",
            "bak_path" in body and "bak_tmp_path" in body and "save_is_valid(&existing)" in body,
        )
        check(
            "static: save_lock serializes saves",
            "save_lock" in body,
        )

    m_load = re.search(r"fn load_state\(world: &World\) \{(.*?)\n\}", src, re.DOTALL)
    check(
        "static: load_state falls back to .bak and .tmp",
        m_load is not None
        and "aura-rattle-state.txt.bak" in m_load.group(1)
        and "aura-rattle-state.txt.tmp" in m_load.group(1)
        and "save_is_valid(" in m_load.group(1),
    )

    check(
        "static: world_tick respects autosave_on",
        "counter % 200 == 0 && dirty && autosave_on" in src,
    )


# ---------------------------------------------------------------------------
# Live tests
# ---------------------------------------------------------------------------
def run_live_tests():
    if not os.path.isfile(BIN_PATH):
        check("live: binary exists", False, BIN_PATH)
        return

    # Test (a), (b), (c), (d) in isolated tempdir
    tmpdir = tempfile.mkdtemp(prefix="rc32_save_")
    port = free_port()
    srv = IsolatedServer(tmpdir, port)
    state_path = os.path.join(tmpdir, STATE_NAME)
    tmp_path = os.path.join(tmpdir, TMP_NAME)
    bak_path = os.path.join(tmpdir, BAK_NAME)

    try:
        # ---- (a) Save normale + rotation backup ----
        srv.start()
        alice = Proto47Client(port, "AliceRC32").login()
        alice.wait_for_spawn()

        alice.chat("/setblock 10 70 10 41", 0.35)  # gold block (state 656)
        r1 = alice.chat("/save-all", 0.5)
        check(
            "live(a): first /save-all succeeded",
            any("Monde sauvegarde" in c for c in r1) and os.path.isfile(state_path),
            str(r1),
        )
        s1_text = open(state_path, "r", encoding="utf-8").read()
        ok1, why1 = verify_v4_save(s1_text)
        check("live(a): save 1 valid SAVEFORMAT 4 + END_STATE", ok1, why1)
        check("live(a): save 1 contains block 1", "E 0 10 70 10 656" in s1_text)

        alice.chat("/setblock 11 70 11 42", 0.35)  # iron block (state 672)
        r2 = alice.chat("/save-all", 0.5)
        check(
            "live(a): second /save-all succeeded",
            any("Monde sauvegarde" in c for c in r2) and os.path.isfile(bak_path),
            str(r2),
        )
        s2_text = open(state_path, "r", encoding="utf-8").read()
        bak_text = open(bak_path, "r", encoding="utf-8").read()
        ok2, why2 = verify_v4_save(s2_text)
        ok_bak, why_bak = verify_v4_save(bak_text)
        check("live(a): save 2 valid SAVEFORMAT 4 + END_STATE", ok2, why2)
        check("live(a): backup valid SAVEFORMAT 4 + END_STATE", ok_bak, why_bak)
        check(
            "live(a): backup matches previous state (has block 1, not block 2)",
            "E 0 10 70 10 656" in bak_text and "E 0 11 70 11 672" not in bak_text,
        )
        check(
            "live(a): save 2 contains block 1 and block 2",
            "E 0 10 70 10 656" in s2_text and "E 0 11 70 11 672" in s2_text,
        )

        # ---- (b) Echec d'ecriture sans ecraser la bonne save + retry autosave ----
        good_bytes_before = open(state_path, "rb").read()
        os.mkdir(tmp_path)  # Forces File::create(tmp_path) to fail even as root
        alice.chat("/setblock 12 70 12 57", 0.35)  # diamond block (state 912)
        r_fail = alice.chat("/save-all", 0.5)
        check(
            "live(b): /save-all reports error when .tmp cannot be written",
            any("Erreur" in c or "echec" in c.lower() for c in r_fail)
            and not any("Monde sauvegarde" in c for c in r_fail),
            str(r_fail),
        )
        good_bytes_after = open(state_path, "rb").read()
        check(
            "live(b): existing good save untouched byte-for-byte on write failure",
            good_bytes_after == good_bytes_before,
            f"before={len(good_bytes_before)} after={len(good_bytes_after)}",
        )
        ok_after, why_after = verify_v4_save(good_bytes_after.decode("utf-8"))
        check("live(b): untouched save still valid", ok_after, why_after)

        # Remove blocker dir and let autosave retry automatically (no /save-all!)
        os.rmdir(tmp_path)
        deadline = time.monotonic() + 14.0
        autosave_ok = False
        s3_text = ""
        while time.monotonic() < deadline:
            alice.drain(0.5)
            try:
                cur = open(state_path, "r", encoding="utf-8").read()
                if "E 0 12 70 12 912" in cur:
                    ok3, _ = verify_v4_save(cur)
                    if ok3:
                        autosave_ok = True
                        s3_text = cur
                        break
            except OSError:
                pass
        check(
            "live(b): dirty preserved and autosave retried to persist block 3",
            autosave_ok,
            f"log_tail={srv.read_log()[-200:]!r}",
        )

        # Also verify block 2 is in .bak (rotated during autosave)
        bak_before_c = open(bak_path, "r", encoding="utf-8").read()
        ok_bak_c, _ = verify_v4_save(bak_before_c)
        check(
            "live(b): .bak updated cleanly on autosave with block 2",
            ok_bak_c and "E 0 11 70 11 672" in bak_before_c,
        )

        # ---- (d) Arret propre via /stop ----
        alice.chat("/setblock 14 70 14 45", 0.35)  # brick block (state 720)
        stop_msgs = alice.chat("/stop", 0.5)
        rc = srv.wait_exit(timeout=5.0)
        alice.close()
        srv.stop()
        check(
            "live(d): /stop exits cleanly with code 0",
            rc == 0,
            f"rc={rc} msgs={stop_msgs}",
        )
        s4_text = open(state_path, "r", encoding="utf-8").read()
        ok4, why4 = verify_v4_save(s4_text)
        check("live(d): final save valid after /stop", ok4, why4)
        check("live(d): final save contains block 4", "E 0 14 70 14 720" in s4_text)

        # ---- (c) Save principale corrompue -> fallback .bak ----
        # Make sure .bak has block 2 (known good previous save) and truncate main
        bak_known = open(bak_path, "r", encoding="utf-8").read()
        assert "E 0 11 70 11 672" in bak_known
        with open(state_path, "w", encoding="utf-8") as f:
            f.write(s4_text[: max(1, len(s4_text) // 2)])  # truncated, missing END_STATE

        srv2 = IsolatedServer(tmpdir, free_port())
        try:
            srv2.start()
            bob = Proto47Client(srv2.port, "BobRC32").login()
            bob.wait_for_spawn()
            log2 = srv2.read_log()
            check(
                "live(c): log warns about corrupted main save",
                "endommage/invalide" in log2,
                log2[-300:],
            )
            check(
                "live(c): log reports fallback to .bak",
                "restaure depuis aura-rattle-state.txt.bak" in log2,
                log2[-300:],
            )
            tf = bob.chat("/testforblock 11 70 11 42", 0.6)
            check(
                "live(c): block 2 restored in-game from .bak",
                any("reussi" in c and "bloc 42" in c for c in tf),
                str(tf),
            )
            bob.close()
        finally:
            srv2.stop()
    finally:
        srv.stop()
        shutil.rmtree(tmpdir, ignore_errors=True)

    # ---- (e) Retrocompatibilite legacy (v26 without SAVEFORMAT 4 / END_STATE) ----
    legacy_dir = tempfile.mkdtemp(prefix="rc32_legacy_")
    legacy_port = free_port()
    srv3 = IsolatedServer(legacy_dir, legacy_port)
    try:
        legacy_state = os.path.join(legacy_dir, STATE_NAME)
        with open(legacy_state, "w", encoding="utf-8") as f:
            f.write(
                "WORLDGEN 3\n"
                "MOBSAVED 1\n"
                "T 6000 0\n"
                "E 0 15 70 15 896\n"  # diamond ore (56 << 4 = 896)
            )
        srv3.start()
        carol = Proto47Client(legacy_port, "CarolRC32").login()
        carol.wait_for_spawn()
        log3 = srv3.read_log()
        check(
            "live(e): legacy save loads without corruption warning",
            "endommage/invalide" not in log3 and "ERREUR" not in log3,
            log3[-200:],
        )
        tf3 = carol.chat("/testforblock 15 70 15 56", 0.6)
        check(
            "live(e): legacy edit restored in-game",
            any("reussi" in c and "bloc 56" in c for c in tf3),
            str(tf3),
        )
        carol.close()
    finally:
        srv3.stop()
        shutil.rmtree(legacy_dir, ignore_errors=True)


def main():
    print(f"=== RC-32 Atomic Save Test Suite (bin={BIN_PATH}) ===")
    run_static_checks()
    run_live_tests()
    passed = sum(1 for _, ok, _ in results if ok)
    failed = len(results) - passed
    print(f"=== Summary: {passed}/{len(results)} passed, {failed} failed ===")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
