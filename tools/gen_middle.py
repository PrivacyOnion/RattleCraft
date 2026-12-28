#!/usr/bin/env python3
"""Builds src/modern/v112/ids.rt: the packet numbers of 1.9 to 1.12.1, next to
those of 1.12.2, which src/modern/v112.rt writes.

    npm install minecraft-data
    python3 tools/gen_middle.py node_modules/minecraft-data/minecraft-data/data
"""
import json
import sys
from pathlib import Path

DATA = Path(sys.argv[1])
ROOT = Path(__file__).resolve().parent.parent
PATHS = json.loads((DATA / "dataPaths.json").read_text())["pc"]


def numbers(version, direction):
    protocol = json.loads((DATA / PATHS[version]["protocol"] / "protocol.json").read_text())
    mappings = protocol["play"][direction]["types"]["packet"][1][0]["type"][1]["mappings"]
    return {name: int(number, 16) for number, name in mappings.items()}


# protocol number -> the version whose table it shares
VERSIONS = [(338, "1.12.1"), (335, "1.12"), (316, "1.11.2"), (315, "1.11"), (210, "1.10"),
            (110, "1.9.4"), (109, "1.9.2"), (108, "1.9.2"), (107, "1.9")]


def pairs(version, direction, backwards):
    newest, old = numbers("1.12.2", direction), numbers(version, direction)
    table = [(newest[n], old.get(n)) for n in newest]
    if backwards:  # read: the client's number -> the 1.12.2 one
        table = [(o, n) for n, o in table if o is not None]
    return sorted((a, 255 if b is None else b) for a, b in table)


def main():
    tables, of_protocol = [], {}
    for protocol, version in VERSIONS:
        table = (pairs(version, "toClient", False), pairs(version, "toServer", True))
        if table not in tables:
            tables.append(table)
        of_protocol[protocol] = tables.index(table)
    out = ["// Fichier produit par tools/gen_middle.py : ne pas le modifier a la main.", "",
           "// (numero 1.12.2, numero de la version) envoyes ; 255 : le paquet n'existe pas."]
    for i, (to_client, _) in enumerate(tables):
        out.append(f"static OUT_{i}: &[(u8, u8)] = &[{', '.join(f'({a}, {b})' for a, b in to_client)}];")
    out.append("// (numero de la version, numero 1.12.2) recus.")
    for i, (_, to_server) in enumerate(tables):
        out.append(f"static IN_{i}: &[(u8, u8)] = &[{', '.join(f'({a}, {b})' for a, b in to_server)}];")
    out += ["", "/// Les deux tables d'une version ; None si ce n'est pas l'une de 1.9 a 1.12.1.",
            "pub fn tables(protocol: u32) -> Option<(&'static [(u8, u8)], &'static [(u8, u8)])> {",
            "    Some(match protocol {"]
    for i in range(len(tables)):
        protocols = " | ".join(str(p) for p, _ in VERSIONS if of_protocol[p] == i)
        out.append(f"        {protocols} => (OUT_{i}, IN_{i}),")
    out += ["        _ => return None,", "    })", "}"]
    (ROOT / "src" / "modern" / "v112" / "ids.rt").write_text("\n".join(out) + "\n")
    print(f"src/modern/v112/ids.rt: {len(tables)} tables")


if __name__ == "__main__":
    main()
