#!/usr/bin/env python3
"""A small web panel for one Rattlestone server. Python 3.8+, standard library only.

    panel.py --dir ~/rattlestone --set-password      choose the login
    panel.py --dir ~/rattlestone [--port 8080]       serve the panel

Layout of --dir: server/ (binary, server.properties, ops.txt, world),
backups/, source/ (the git clone, used by "update"), panel.json (the login).
"""

from __future__ import annotations

import argparse
import collections
import getpass
import hashlib
import hmac
import http.server
import json
import os
import pathlib
import re
import secrets
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import zipfile

PAGE = (pathlib.Path(__file__).with_name("page.html")).read_bytes()
WORLD = "save"                          # the world folder
SINGLE_FILE = "rattlestone-state.txt"   # the world of an earlier version
EDITABLE = ("server.properties", "whitelist.txt", "ops.txt")
SESSION_SECONDS = 7 * 24 * 3600
PROGRAM = ("rattlestone", "rattlestone.exe", "rattlestone.new", ".version")   # never written from the file page
MAX_EDIT = 1_000_000
MAX_UPLOAD = 200_000_000
MAX_ZIP = 2_000_000_000


class Files:
    """The server folder, and nothing outside it."""

    def __init__(self, root: pathlib.Path):
        self.root = root

    def inside(self, relative: str):
        """The real path of `relative`, links followed; None if it leaves the folder."""
        if "\0" in relative or (os.name == "nt" and ("\\" in relative or ":" in relative)):
            return None
        root = self.root.resolve()
        path = (root / relative.lstrip("/")).resolve()
        return path if path == root or root in path.parents else None

    def entry(self, relative: str):
        """Like inside, but a link at the end stays a link (to rename or delete it)."""
        folder, _, name = relative.strip("/").rpartition("/")
        parent = self.inside(folder)
        if parent is None or name in ("", ".", "..") or "\0" in name:
            return None
        if os.name == "nt" and ("\\" in name or ":" in name or name.endswith((" ", ".")) or pathlib.Path(name).is_reserved()):
            return None
        return parent / name

    def protected(self, path: pathlib.Path) -> bool:
        return os.path.normcase(path.name) in PROGRAM and path.parent == self.root.resolve()

    def listing(self, relative: str):
        folder = self.inside(relative)
        if folder is None or not folder.is_dir():
            return None
        entries = []
        for child in folder.iterdir():
            try:
                info = child.stat()
            except OSError:
                continue
            entries.append({"name": child.name, "dir": child.is_dir(), "size": info.st_size,
                            "time": int(info.st_mtime), "locked": self.protected(child)})
        entries.sort(key=lambda e: (not e["dir"], e["name"].lower()))
        return {"path": relative.strip("/"), "entries": entries}

    def read(self, relative: str) -> dict:
        path = self.inside(relative)
        if path is None or not path.is_file():
            return {"error": "File not found"}
        if path.stat().st_size > MAX_EDIT:
            return {"error": "File too large for the editor. Download it instead."}
        data = path.read_bytes()
        try:
            if b"\0" in data:
                raise ValueError
            return {"text": data.decode("utf-8")}
        except ValueError:
            return {"error": "Binary file. Download it to view its contents."}

    def zipped(self, relative: str, out) -> bool:
        """The folder as a zip written to `out`; links are left out."""
        folder = self.inside(relative)
        if folder is None or not folder.is_dir():
            return False
        total = 0
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
            for here, _, names in os.walk(folder):
                for name in sorted(names):
                    path = pathlib.Path(here) / name
                    if path.is_symlink() or not path.is_file():
                        continue
                    total += path.stat().st_size
                    if total > MAX_ZIP:
                        return False
                    archive.write(path, path.relative_to(folder).as_posix())
        return True

    def change(self, action: str, body: dict) -> str:
        """write, mkdir, rename or delete; raises ValueError with the reason."""
        relative = str(body.get("path", ""))
        path = self.entry(relative)
        if path is None:
            raise ValueError("Invalid name")
        if self.protected(path):
            raise ValueError("The server binary cannot be edited here")
        if action == "write":
            target = self.inside(relative)
            if target is None or target.is_dir() or self.protected(target):
                raise ValueError("Invalid name")
            part = target.with_name(target.name + ".part")
            part.write_bytes(str(body.get("text", "")).replace("\r\n", "\n").encode())
            os.replace(part, target)
            return "Saved"
        if action == "mkdir":
            path.mkdir()
            return "Folder created"
        if not (path.exists() or path.is_symlink()):
            raise ValueError("Not found")
        if action == "rename":
            other = self.entry(str(body.get("to", "")))
            if other is None or self.protected(other):
                raise ValueError("Invalid name")
            if other.exists() or other.is_symlink():
                raise ValueError("This name is already in use")
            path.rename(other)
            return "Renamed"
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
        return "Deleted"


def hash_password(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000).hex()


def windows_usage(pid: int) -> tuple:
    """Process CPU seconds and working set in bytes on Windows."""
    import ctypes as ct
    from ctypes import wintypes as wt

    class Counters(ct.Structure):
        _fields_ = [("size", wt.DWORD), ("faults", wt.DWORD),
                    ("peak", ct.c_size_t), ("working_set", ct.c_size_t),
                    ("pool_and_pagefile", ct.c_size_t * 6)]

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wt.HANDLE
    handle = wt.HANDLE(kernel.OpenProcess(0x0400 | 0x0010, False, pid))
    if not handle:
        raise ct.WinError(ct.get_last_error())
    try:
        times = [ct.c_uint64() for _ in range(4)]
        if not kernel.GetProcessTimes(handle, *(ct.byref(t) for t in times)):
            raise ct.WinError(ct.get_last_error())
        memory = Counters()
        memory.size = ct.sizeof(Counters)
        if not kernel.K32GetProcessMemoryInfo(handle, ct.byref(memory), memory.size):
            raise ct.WinError(ct.get_last_error())
        return (times[2].value + times[3].value) / 1e7, memory.working_set
    finally:
        kernel.CloseHandle(handle)


class Server:
    """The one game server: a child process, its console, and what we know of it."""

    def __init__(self, home: pathlib.Path):
        self.home = home
        self.dir = home / "server"
        self.binary = self.dir / ("rattlestone.exe" if os.name == "nt" else "rattlestone")
        self.lock = threading.RLock()
        self.proc: subprocess.Popen | None = None
        self.started = 0.0
        self.wanted = False          # restart it if it dies while wanted
        self.crashes: list = []
        self.lines: collections.deque = collections.deque(maxlen=2000)
        self.roster: list = []
        self.roster_request = 0.0
        self.roster_pending = False
        self.count = 0               # lines ever logged, so a browser asks only for news
        self.cpu_mark = (0.0, 0.0)
        self.updating = False
        self.files = Files(self.dir)
        self.own_code = self._code()

    def _code(self) -> bytes:
        folder = pathlib.Path(__file__).parent
        return b"".join(hashlib.sha256((folder / n).read_bytes()).digest() for n in ("panel.py", "page.html"))

    def log(self, text: str) -> None:
        with self.lock:
            self.lines.append((int(time.time()), text))
            self.count += 1

    def since(self, seen: int) -> tuple:
        with self.lock:
            if seen > self.count:
                seen = 0
            new = min(max(self.count - seen, 0), len(self.lines))
            records = list(self.lines)[len(self.lines) - new:]
            return [r[1] for r in records], self.count, [r[0] for r in records]

    def player_names(self, count: int) -> list:
        """The public status ping omits names. Ask the local console asynchronously."""
        with self.lock:
            if not count or not self.running():
                self.roster = []
                return []
            now = time.monotonic()
            if now - self.roster_request >= 5:
                self.roster_request = now
                try:
                    self.proc.stdin.write(b"list\n")
                    self.proc.stdin.flush()
                    self.roster_pending = True
                except (OSError, ValueError):
                    self.roster = []
            return self.roster if len(self.roster) == count else []

    def roster_reply(self, proc, line: str) -> bool:
        with self.lock:
            if proc is not self.proc or not self.roster_pending:
                return False
            match = re.fullmatch(r"\[console\] (?:Players|Joueurs) \(([0-9]{1,6})\): (.*)", line)
            if not match:
                return False
            names = match[2].split(", ") if match[2] else []
            self.roster_pending = False
            self.roster = names if len(names) == int(match[1]) else []
            return True

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self) -> str:
        with self.lock:
            if self.running():
                return "The server is already running"
            if not self.binary.is_file():
                return f"Server binary not found at {self.binary}"
            self.wanted = True
            self.proc = subprocess.Popen(
                [str(self.binary)], cwd=self.dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, start_new_session=True)
            self.roster = []
            self.roster_pending = False
            self.cpu_mark = (0.0, 0.0)
            self.roster_request = -5.0
            self.started = time.time()
            self.log("[panel] Server started")
            threading.Thread(target=self._follow, args=(self.proc,), daemon=True).start()
            return "Starting"

    def _follow(self, proc) -> None:
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line.startswith("[console] ") and self.roster_reply(proc, line):
                continue
            # not the panel's own player count, asked every second or two
            if not (line.startswith("[127.0.0.1:") and line.endswith("next_state=1")):
                self.log(line)
        code = proc.wait()
        self.log(f"[panel] Server stopped (exit code {code})")
        with self.lock:
            if proc is not self.proc:
                return
            if code == 0:            # "stop", from the console or an operator
                self.wanted = False
            if not self.wanted:
                return
            now = time.time()
            self.crashes = [t for t in self.crashes if now - t < 600] + [now]
            if len(self.crashes) > 3:
                self.wanted = False
                self.log("[panel] Four crashes in 10 minutes. Automatic restarts disabled.")
                return
        self.log("[panel] Restarting in 5 seconds")
        time.sleep(5)
        if self.wanted:
            self.start()

    def command(self, text: str) -> str:
        text = text.strip().replace("\r", " ").replace("\n", " ")
        with self.lock:
            if not text or not self.running():
                return "The server is offline"
            self.log("> " + text)
            try:
                self.proc.stdin.write((text + "\n").encode())
                self.proc.stdin.flush()
            except (OSError, ValueError):
                return "Server console unavailable"
        return "Sent"

    def stop(self) -> str:
        """Ask it to save and quit; insist only if it does not."""
        with self.lock:
            self.wanted = False
            proc = self.proc
        if proc is None or proc.poll() is not None:
            return "The server is already offline"
        try:
            proc.stdin.write(b"stop\n")
            proc.stdin.flush()
        except OSError:
            pass
        for end in (None, proc.terminate, proc.kill):
            if end is not None:
                end()
            try:
                proc.wait(20)
                return "Stopped"
            except subprocess.TimeoutExpired:
                continue
        return "Server failed to stop"

    def restart(self) -> str:
        self.stop()
        return self.start()

    def kill(self) -> str:
        with self.lock:
            self.wanted = False
            if not self.running():
                return "The server is already offline"
            self.proc.kill()
        return "Forced shutdown without saving"

    def setting(self, name: str) -> str:
        try:
            for line in (self.dir / "server.properties").read_text(errors="replace").splitlines():
                key, _, value = line.partition("=")
                if key.strip() == name:
                    return value.strip()
        except OSError:
            pass
        return ""

    def port(self) -> int:
        try:
            return int(self.setting("server-port"))
        except ValueError:
            return 25565              # the server's own default

    def usage(self) -> tuple:
        """(percent of one core, resident MB) of the server."""
        if not self.running():
            return 0.0, 0.0
        try:
            pid = self.proc.pid
            if os.name == "nt":
                cpu, resident = windows_usage(pid)
            else:
                fields = pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
                cpu = (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
                pages = int(pathlib.Path(f"/proc/{pid}/statm").read_text().split()[1])
                resident = pages * os.sysconf("SC_PAGE_SIZE")
        except (OSError, IndexError, ValueError):
            return 0.0, 0.0
        now = time.time()
        then, before = self.cpu_mark
        self.cpu_mark = (now, cpu)
        percent = 100 * (cpu - before) / (now - then) if then and now > then and cpu >= before else 0.0
        return round(percent, 1), round(resident / 1e6, 1)

    def archive_world(self, prefix: str) -> str | None:
        """Copy the world into backups/; its name, or None when there is none."""
        folder = self.home / "backups"
        folder.mkdir(exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        world, single = self.dir / WORLD, self.dir / SINGLE_FILE
        if world.is_dir():
            target = folder / f"{prefix}-{stamp}.zip"
            partial = folder / f"{prefix}-{stamp}.part"
            # The server swaps the folder when it saves: start over if that happened meanwhile.
            for _ in range(5):
                try:
                    before = (world / "manifest.txt").stat().st_mtime_ns
                    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
                        for file in sorted(world.rglob("*")):
                            if file.is_file():
                                archive.write(file, file.relative_to(self.dir))
                    if (world / "manifest.txt").stat().st_mtime_ns == before:
                        os.replace(partial, target)
                        return target.name
                except FileNotFoundError:
                    pass
                time.sleep(1)
            partial.unlink(missing_ok=True)
            return None
        if single.is_file():
            target = folder / f"{prefix}-{stamp}.txt"
            shutil.copy2(single, target)
            return target.name
        return None

    def backup(self) -> str:
        if self.running():
            self.command("save-all")
            time.sleep(2)
        name = self.archive_world("world")
        return "Backup " + name if name else "There is no world to back up yet"

    def backups(self) -> list:
        folder = self.home / "backups"
        if not folder.is_dir():
            return []
        found = [p for p in folder.iterdir() if p.suffix in (".zip", ".txt")]
        return [{"name": p.name, "size": p.stat().st_size} for p in sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)]

    def backup_path(self, name: str):
        # only a name that is in the list: nothing to escape the folder with
        return self.home / "backups" / name if any(b["name"] == name for b in self.backups()) else None

    def restore(self, name: str) -> str:
        source = self.backup_path(name)
        if source is None:
            return "Backup not found"
        if self.running():
            return "Stop the server before restoring"
        if source.suffix == ".zip":
            with zipfile.ZipFile(source) as archive:
                names = archive.namelist()
                if f"{WORLD}/level.txt" not in names or any(
                        not n.startswith(WORLD + "/") or ".." in n.split("/") for n in names):
                    return "This archive is not a world backup"
        self.archive_world("before-restore")
        for folder in (WORLD, WORLD + ".tmp", WORLD + ".bak"):
            shutil.rmtree(self.dir / folder, ignore_errors=True)
        for extra in ("", ".bak", ".tmp"):
            (self.dir / (SINGLE_FILE + extra)).unlink(missing_ok=True)
        if source.suffix == ".zip":
            with zipfile.ZipFile(source) as archive:
                archive.extractall(self.dir)
        else:
            shutil.copy2(source, self.dir / SINGLE_FILE)   # the server turns it into a folder
        return "World restored from " + name

    def update(self) -> str:
        if os.name == "nt":
            return "Install the next Windows archive manually."
        with self.lock:
            if self.updating:
                return "Update already in progress"
            if not (self.home / "source" / ".git").is_dir():
                return "Source repository missing. Run install.sh again."
            self.updating = True
        threading.Thread(target=self._update, daemon=True).start()
        return "Update started. Follow progress in the console."

    def _update(self) -> None:
        source = self.home / "source"
        env = dict(os.environ)
        env["PATH"] = os.path.expanduser("~/.rattle/current") + os.pathsep + env.get("PATH", "")
        try:
            for step in (["git", "pull", "--ff-only"], ["cargo-rattle", "build", "--release"]):
                self.log("[update] " + " ".join(step))
                proc = subprocess.Popen(step, cwd=source, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                for raw in proc.stdout:
                    self.log("[update] " + raw.decode("utf-8", "replace").rstrip("\r\n"))
                if proc.wait():
                    self.log("[update] Build failed. The previous version is still installed.")
                    return
            fresh = self.dir / "rattlestone.new"
            shutil.copy2(source / "target" / "release" / "rattlestone", fresh)
            was = self.running()
            if was:
                self.backup()
                self.stop()
            os.replace(fresh, self.binary)
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=source, stdout=subprocess.PIPE, check=False)
            (self.dir / ".version").write_bytes(head.stdout)      # read by update.sh
            self.log("[update] New version installed")
            if self._code() != self.own_code:
                # the panel changed too: start again from the new files
                self.log("[update] The panel has changed. Sign in again after it restarts.")
                time.sleep(2)
                self.stop()
                os.environ["RATTLESTONE_KEEP_STOPPED"] = "" if was else "1"
                os.execv(sys.executable, [sys.executable] + sys.argv)
            if was:
                self.start()
        except OSError as err:
            self.log(f"[update] Error: {err}")
        finally:
            self.updating = False


def ping(port: int) -> dict | None:
    """The 1.8 server list ping: who is online."""
    def varint(n):
        out = b""
        while True:
            byte, n = n & 0x7F, n >> 7
            out += bytes([byte | (0x80 if n else 0)])
            if not n:
                return out

    def packet(body):
        return varint(len(body)) + body

    def read(sock):
        value = shift = 0
        while True:
            byte = sock.recv(1)
            if not byte:
                raise OSError("closed")
            value |= (byte[0] & 0x7F) << shift
            if not byte[0] & 0x80:
                return value
            shift += 7
            if shift > 28:
                raise OSError("bad length")

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1) as sock:
            host = b"127.0.0.1"
            sock.sendall(packet(b"\x00" + varint(47) + varint(len(host)) + host + struct.pack(">H", port) + b"\x01"))
            sock.sendall(packet(b"\x00"))
            read(sock)
            read(sock)
            size = read(sock)
            if size > 1_000_000:
                return None
            data = b""
            while len(data) < size:
                chunk = sock.recv(size - len(data))
                if not chunk:
                    return None
                data += chunk
            return json.loads(data)
    except (OSError, ValueError):
        return None


class Panel(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, server: Server, login: dict):
        super().__init__(address, Handler)
        self.game = server
        self.login = login
        self.sessions: dict = {}
        self.failures: dict = {}

    def check(self, address: str, user: str, password: str) -> str | None:
        now = time.time()
        recent = [t for t in self.failures.get(address, []) if now - t < 60]
        if len(recent) >= 5:
            self.failures[address] = recent
            return None
        given = hash_password(password, bytes.fromhex(self.login["salt"]))
        good = hmac.compare_digest(given, self.login["hash"])
        if not (hmac.compare_digest(user.encode(), self.login["user"].encode()) and good):
            self.failures[address] = recent + [now]
            return None
        token = secrets.token_urlsafe(32)
        self.sessions = {t: end for t, end in self.sessions.items() if end > now}
        self.sessions[token] = now + SESSION_SECONDS
        return token


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "RattlestonePanel"
    timeout = 30

    def log_message(self, *args):
        pass

    def reply(self, code: int, body: bytes, kind: str = "application/json", headers=()):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def answer(self, data, code: int = 200, headers=()):
        self.reply(code, json.dumps(data).encode(), headers=headers)

    def token(self) -> str:
        for part in self.headers.get("Cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "session":
                return value
        return ""

    def logged_in(self) -> bool:
        return self.server.sessions.get(self.token(), 0) > time.time()

    def send_file(self, path):
        if path is None or not path.is_file():
            self.answer({"error": "Not found"}, 404)
            return
        with path.open("rb") as source:
            self.send_stream(source, path.name)

    def send_stream(self, source, name: str):
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(os.fstat(source.fileno()).st_size))
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(name))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        shutil.copyfileobj(source, self.wfile)

    def upload(self, query: dict) -> None:
        """The request body is the file, written beside its place, then renamed."""
        files = self.server.game.files
        name = query.get("name", "")
        target = files.entry((query.get("path", "") + "/" + name).strip("/")) if "/" not in name else None
        try:
            size = int(self.headers.get("Content-Length", -1))
        except ValueError:
            size = -1
        if target is None or files.protected(target) or target.is_dir() or not 0 <= size <= MAX_UPLOAD:
            self.close_connection = True
            self.answer({"error": "Upload rejected (200 MB limit)"}, 400)
            return
        part = target.with_name(target.name + ".part")
        try:
            with part.open("wb") as out:
                while size:
                    chunk = self.rfile.read(min(size, 65536))
                    if not chunk:
                        raise OSError("Upload interrupted")
                    out.write(chunk)
                    size -= len(chunk)
            os.replace(part, target)
        except OSError as err:
            part.unlink() if part.exists() else None
            self.close_connection = True
            self.answer({"error": f"Upload failed: {err}"}, 400)
            return
        self.server.game.log(f"[panel] File uploaded: {name}")
        self.answer({"message": "Uploaded " + name})

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        if url.path == "/":
            self.reply(200, PAGE, "text/html; charset=utf-8")
            return
        if not self.logged_in():
            self.answer({"error": "Sign in required"}, 401)
            return
        game = self.server.game
        if url.path == "/api/status":
            cpu, ram = game.usage()
            listed = ping(game.port()) if game.running() else None
            players = (listed or {}).get("players", {})
            self.answer({
                "running": game.running(), "online": listed is not None, "updating": game.updating,
                "uptime": int(time.time() - game.started) if game.running() else 0,
                "cpu": cpu, "ram": ram, "port": game.port(), "motd": game.setting("motd"),
                "players": players.get("online", 0), "max": players.get("max", 0),
                "user": self.server.login["user"],
                "canUpdate": os.name != "nt" and (game.home / "source" / ".git").is_dir(),
                "names": [p.get("name", "?") for p in players.get("sample", [])]
                         or game.player_names(players.get("online", 0)),
            })
        elif url.path == "/api/console":
            try:
                seen = int(query.get("since", 0))
            except ValueError:
                seen = 0
            lines, count, times = game.since(seen)
            self.answer({"lines": lines, "count": count, "times": times})
        elif url.path == "/api/file" and query.get("name") in EDITABLE:
            path = game.dir / query["name"]
            self.answer({"text": path.read_text(errors="replace") if path.is_file() else ""})
        elif url.path == "/api/files":
            listing = game.files.listing(query.get("path", ""))
            self.answer(listing if listing else {"error": "Not found"}, 200 if listing else 404)
        elif url.path == "/api/read":
            found = game.files.read(query.get("path", ""))
            self.answer(found, 400 if "error" in found else 200)
        elif url.path == "/api/fetch":
            self.send_file(game.files.inside(query.get("path", "")))
        elif url.path == "/api/zip":
            relative = query.get("path", "")
            # beside the server folder, not in it: an archive never holds itself
            with tempfile.TemporaryFile(dir=game.home) as out:
                if not game.files.zipped(relative, out):
                    self.answer({"error": "Folder missing or over the 2 GB limit"}, 400)
                    return
                out.seek(0)
                self.send_stream(out, (pathlib.Path(relative.strip("/")).name or "Server") + ".zip")
        elif url.path == "/api/backups":
            self.answer(game.backups())
        elif url.path == "/api/download" and game.backup_path(query.get("name", "")):
            path = game.backup_path(query["name"])
            self.reply(200, path.read_bytes(), "application/octet-stream",
                       [("Content-Disposition", f'attachment; filename="{path.name}"')])
        else:
            self.answer({"error": "Not found"}, 404)

    def do_POST(self):
        # a custom header a foreign page cannot send without permission
        if self.headers.get("X-Panel") != "1":
            self.answer({"error": "Access denied"}, 403)
            return
        url = urllib.parse.urlparse(self.path)
        if url.path == "/api/upload":
            if not self.logged_in():
                self.close_connection = True
                self.answer({"error": "Sign in required"}, 401)
                return
            self.upload(dict(urllib.parse.parse_qsl(url.query)))
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 <= size <= 2 * MAX_EDIT:
                raise ValueError
            body = json.loads(self.rfile.read(size) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            self.answer({"error": "Invalid request"}, 400)
            return
        if self.path == "/api/login":
            token = self.server.check(self.client_address[0], str(body.get("user", "")), str(body.get("password", "")))
            if token is None:
                self.answer({"error": "Sign-in failed. Limit of five attempts per minute."}, 401)
                return
            cookie = f"session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_SECONDS}"
            self.answer({"ok": True}, headers=[("Set-Cookie", cookie)])
            return
        if not self.logged_in():
            self.answer({"error": "Sign in required"}, 401)
            return
        game = self.server.game
        actions = {"/api/start": game.start, "/api/stop": game.stop, "/api/restart": game.restart,
                   "/api/kill": game.kill, "/api/backup": game.backup, "/api/update": game.update}
        if self.path == "/api/logout":
            self.server.sessions.pop(self.token(), None)
            self.answer({"ok": True})
        elif self.path in actions:
            self.answer({"message": actions[self.path]()})
        elif self.path == "/api/command":
            self.answer({"message": game.command(str(body.get("command", "")))})
        elif self.path == "/api/file" and body.get("name") in EDITABLE:
            path = game.dir / body["name"]
            fresh = path.with_name(path.name + ".new")
            fresh.write_text(str(body.get("text", "")).replace("\r\n", "\n"))
            os.replace(fresh, path)
            self.answer({"message": "Saved. Restart the server to apply changes."})
        elif self.path in ("/api/write", "/api/mkdir", "/api/rename", "/api/delete"):
            action = self.path.rsplit("/", 1)[1]
            try:
                message = game.files.change(action, body)
            except (ValueError, OSError) as err:
                reason = err.strerror if isinstance(err, OSError) else str(err)
                self.answer({"error": reason}, 400)
                return
            game.log(f"[panel] {message}: {body.get('path', '')}")
            self.answer({"message": message})
        elif self.path == "/api/restore":
            self.answer({"message": game.restore(str(body.get("name", "")))})
        else:
            self.answer({"error": "Not found"}, 404)


def main() -> int:
    parser = argparse.ArgumentParser(description="Web panel for one Rattlestone server")
    parser.add_argument("--dir", default="~/rattlestone")
    parser.add_argument("--host", default="127.0.0.1" if os.name == "nt" else "0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--set-password", action="store_true")
    args = parser.parse_args()
    home = pathlib.Path(args.dir).expanduser().resolve()
    (home / "server").mkdir(parents=True, exist_ok=True)
    config = home / "panel.json"

    if args.set_password:
        user = input("Panel username: ").strip()
        password = getpass.getpass("Panel password: ")
        if not user or not password:
            print("Username and password are required", file=sys.stderr)
            return 1
        salt = secrets.token_bytes(16)
        config.touch(mode=0o600, exist_ok=True)
        config.write_text(json.dumps({"user": user, "salt": salt.hex(), "hash": hash_password(password, salt)}))
        print("Credentials saved in", config)
        return 0

    if not config.is_file():
        print("No credentials found. Run with --set-password first.", file=sys.stderr)
        return 1
    game = Server(home)
    panel = Panel((args.host, args.port), game, json.loads(config.read_text()))

    def leave(*_):
        game.stop()                    # save the world before the machine goes down
        os._exit(0)

    signal.signal(signal.SIGTERM, leave)
    signal.signal(signal.SIGINT, leave)
    if not os.environ.pop("RATTLESTONE_KEEP_STOPPED", ""):
        game.start()
    print(f"Panel listening at http://{args.host}:{args.port}", flush=True)
    panel.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
