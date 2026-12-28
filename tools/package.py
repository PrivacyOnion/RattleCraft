#!/usr/bin/env python3
"""Put a built server in the archive people download.

    python3 tools/package.py linux-x86_64 v0.1.0

Writes dist/rattlestone-<version>-<platform>.zip (Windows) or .tar.gz (Linux)
and its SHA-256 beside it.
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

NOTES = """Rattlestone {version}

1. Start the server: {start}
2. In Minecraft, open Multiplayer, Direct Connection, and enter: localhost
3. To become operator, type in the server window: op YourName

The first start writes server.properties, the settings file, next to the server.
The world is saved in rattlestone-state.txt: copy that file to back it up.
To stop, type stop in the server window.

Needs a 64-bit Intel or AMD processor with AVX2.
The plugins in plugins-examples are off. Copy one into a folder named plugins to use it.

Help and bug reports: https://github.com/PrivacyOnion/RattleCraft/issues
Not affiliated with Mojang or Microsoft.
"""


def main():
    platform, version = sys.argv[1], sys.argv[2]
    windows = platform.startswith("windows")
    name = f"rattlestone-{version}-{platform}"
    dist = ROOT / "dist"
    folder = dist / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)

    program = "rattlestone.exe" if windows else "rattlestone"
    shutil.copy2(ROOT / "target" / "release" / program, folder / program)
    (folder / program).chmod(0o755)
    shutil.copytree(ROOT / "plugins", folder / "plugins-examples")
    shutil.copy2(ROOT / "LICENSE", folder / "LICENSE")

    if windows:
        start, newline = "start.bat", "\r\n"
        script = '@echo off\ncd /d "%~dp0"\nrattlestone.exe\npause\n'
    else:
        start, newline = "./start.sh", "\n"
        script = '#!/bin/sh\ncd "$(dirname "$0")" && exec ./rattlestone\n'
    path = folder / start.removeprefix("./")
    path.write_text(script, newline=newline)
    path.chmod(0o755)
    (folder / "READ-ME.txt").write_text(NOTES.format(version=version, start=start), newline=newline)

    archive = Path(shutil.make_archive(str(folder), "zip" if windows else "gztar", dist, name))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    Path(f"{archive}.sha256").write_text(f"{digest}  {archive.name}\n", newline="\n")
    shutil.rmtree(folder)
    print(archive.name, digest)


if __name__ == "__main__":
    main()
