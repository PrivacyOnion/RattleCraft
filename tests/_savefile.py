"""Read the world folder a server writes (see src/savedir.rt)."""
import os


def checksum(data):
    """FNV-1a, 64 bits."""
    value = 0xCBF29CE484222325
    for byte in data:
        value = ((value ^ byte) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return value


def read_save(server_dir, name="save"):
    """Every file the manifest lists, checked and joined; "" if the save is not complete and intact."""
    folder = os.path.join(server_dir, name)
    try:
        with open(os.path.join(folder, "manifest.txt"), "rb") as f:
            lines = f.read().decode().splitlines()
        text = []
        for line in lines:
            first, second = line.split()
            if first == "END":
                return "".join(text) if int(second) == len(text) else ""
            with open(os.path.join(folder, second), "rb") as f:
                body = f.read()
            if checksum(body) != int(first, 16):
                return ""
            text.append(body.decode())
    except (OSError, ValueError):
        return ""
    return ""


def snapshot(server_dir, name="save"):
    """The bytes of every file of a save folder."""
    folder = os.path.join(server_dir, name)
    out = {}
    for root, _, files in os.walk(folder):
        for file in files:
            path = os.path.join(root, file)
            with open(path, "rb") as f:
                out[os.path.relpath(path, folder)] = f.read()
    return out
