#!/usr/bin/env python3
"""Start a freshly built server, then join it as a 1.8.9 player would.

    python3 tools/smoke.py target/release/rattlestone

It proves the binary runs on this system: it answers the server list, lets a
player log in and sends the terrain. Works on Linux and Windows.
"""
import json
import socket
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path


def varint(value):
    out = bytearray()
    while True:
        byte, value = value & 0x7F, value >> 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def read_varint(data, at=0):
    value = shift = 0
    while True:
        byte = data[at]
        value |= (byte & 0x7F) << shift
        at += 1
        shift += 7
        if not byte & 0x80:
            return value, at


class Connection:
    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=15)
        self.stream = self.sock.makefile("rb")
        self.compressed = False

    def send(self, packet, payload=b""):
        body = varint(packet) + payload
        if self.compressed:
            body = varint(0) + body
        self.sock.sendall(varint(len(body)) + body)

    def receive(self):
        length = shift = 0
        while True:
            byte = self.stream.read(1)
            if not byte:
                raise EOFError("the server closed the connection")
            length |= (byte[0] & 0x7F) << shift
            shift += 7
            if not byte[0] & 0x80:
                break
        data = self.stream.read(length)
        if self.compressed:
            size, at = read_varint(data)
            data = zlib.decompress(data[at:]) if size else data[at:]
        packet, at = read_varint(data)
        return packet, data[at:]

    def handshake(self, port, state):
        host = b"127.0.0.1"
        self.send(0, varint(47) + varint(len(host)) + host + struct.pack(">H", port) + varint(state))


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def check(port):
    ping = Connection(port)
    ping.handshake(port, 1)
    ping.send(0)
    _, data = ping.receive()
    length, at = read_varint(data)
    status = json.loads(data[at:at + length])
    print("server list:", status["version"]["name"], status["players"])

    player = Connection(port)
    player.handshake(port, 2)
    player.send(0, varint(5) + b"Smoke")
    logged_in = False
    deadline = time.time() + 60
    while time.time() < deadline:
        packet, data = player.receive()
        if not logged_in:
            if packet == 3:
                player.compressed = read_varint(data)[0] >= 0
            elif packet == 2:
                logged_in = True
                print("login: accepted")
        elif packet in (0x21, 0x26):
            print("terrain: received")
            return
    raise TimeoutError("no terrain after 60 s")


def main():
    binary = Path(sys.argv[1]).resolve()
    port = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        server = subprocess.Popen([str(binary), str(port)], cwd=home, stdin=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError(f"the server stopped with code {server.returncode}")
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.2)
            check(port)
        finally:
            server.kill()
            server.wait()
    print("smoke test passed")


if __name__ == "__main__":
    main()
