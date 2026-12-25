<div align="center">

<img src="assets/banner.svg" alt="RattleCraft" width="100%">

<br><br>

**A Minecraft 1.8.9 server written from scratch in [Rattle](https://github.com/rattle-foundation/rattle).**<br>
No Java. No dependencies. One 3.5 MB binary.

<br>

[![Minecraft 1.8.9](https://img.shields.io/badge/Minecraft-1.8.9-0E3B43?style=flat-square&labelColor=FFB81C)](#what-works)
[![Protocol 47](https://img.shields.io/badge/protocol-47-0E3B43?style=flat-square&labelColor=FFB81C)](#what-works)
[![Scoreboard](https://img.shields.io/badge/scoreboard-294%20%2F%20329-0E3B43?style=flat-square&labelColor=FFB81C)](FEATURES.md)
[![Dependencies](https://img.shields.io/badge/dependencies-0-0E3B43?style=flat-square&labelColor=FFB81C)](#how-it-is-built)
[![Status](https://img.shields.io/badge/status-experimental-FF4F64?style=flat-square&labelColor=0E3B43)](#before-you-host-it)

[**What works**](#what-works) &nbsp;&nbsp; [**Run it**](#run-it) &nbsp;&nbsp; [**Plugins**](docs/PLUGINS.md) &nbsp;&nbsp; [**Roadmap**](ROADMAP.md) &nbsp;&nbsp; [**Contribute**](CONTRIBUTING.md)

</div>

<br>

## Why it exists

Rattle is a young, Rust-like language that can prove properties of the code you write. RattleCraft is what happens when you point it at something large and unforgiving: a complete game server, with its own network protocol, physics, world generation and players who know exactly how a piston should behave.

The target is simple to state and hard to reach: **behave exactly like vanilla 1.8.9.**

<br>

## At a glance

| Measure | Value |
|:--|:--|
| **Vanilla scoreboard** | 294 of 329 features pass a live protocol test |
| **Memory at boot** | about 2 MB |
| **Status ping, median** | 0.024 ms on loopback |
| **Login with 25 chunks** | 9.4 ms warm, 1.6 s cold |
| **Release binary** | 3.5 MB |
| **Source** | about 49,600 lines of Rattle, in 7 files |

<sub>Measured by the maintainers on v26, on a shared VM over loopback. Your numbers will differ. A reproducible benchmark is planned for <a href="ROADMAP.md#v30-speed">v30</a>.</sub>

<br>

## What works

<table>
<tr>
<td width="50%" valign="top">

### World
Overworld, Nether and End. Biomes, caves, ores, weather, day and night, moon phases. Chunks are 256 blocks high, with propagated light.

</td>
<td width="50%" valign="top">

### Creatures
32 kinds of entity with pathfinding. Villagers who trade, animals that breed, plus the Ender Dragon, the Wither and the Elder Guardian.

</td>
</tr>
<tr>
<td valign="top">

### Survival
Hunger, experience, enchanting, brewing, anvils, beacons, fishing, maps, books, banners and fireworks.

</td>
<td valign="top">

### Redstone
Pistons that push 12 blocks, hoppers, comparators, repeaters, daylight sensors, note blocks and dispensers.

</td>
</tr>
<tr>
<td valign="top">

### Commands
The vanilla command set with selectors and tab completion, scoreboards, teams and world border.

</td>
<td valign="top">

### Plugins
Small sandboxed `.aura` scripts that reload when you save the file. They have no file or network access.

</td>
</tr>
</table>

Worlds can be exported to and imported from the vanilla Anvil format.

<br>

## Run it

You need **Linux x86-64 with AVX2** and **Python 3.11 or newer**.

**1. Install Rattle (`v0.1.0-preview.2`)**

RattleCraft is built and tested against Rattle **`v0.1.0-preview.2`** (`commit af85f4ed9041`, `rattle-foundation/rattle`).

```sh
curl -fsSL https://rattle-foundation.github.io/install.sh | sh -s -- --version v0.1.0-preview.2
. ~/.rattle/env
cargo-rattle --version # expected: cargo rattle 0.1.0-preview.2+af85f4ed9041
```

**2. Build and start the server**

```sh
git clone https://github.com/PrivacyOnion/RattleCraft.git
cd RattleCraft
cargo-rattle build --release
./target/release/aura_rattle 25565
```

**3. Join**

Open Minecraft **1.8.9**, choose *Multiplayer*, then *Direct Connect*, and enter `localhost:25565`.

**4. Grant operator rights**

A fresh server starts with **no operators** — players have level `0` until you explicitly promote someone. Use any of these three ways:

- **Command line** (repeatable, overrides saved level):
  ```sh
  ./target/release/aura_rattle 25565 --op YourName
  ./target/release/aura_rattle 25565 --op=Alice:4 --op Bob:2
  ```
- **`ops.txt`** next to where you start the server (one player per line, optional `:level` from `0` to `4`, default `4`, `#` comments; merged without duplicates and keeps existing operators from `aura-rattle-state.txt`):
  ```
  YourName
  Helper:2
  ```
- **Server console** (stdin while the server is running):
  ```
  op YourName
  op Helper 2
  deop Helper
  list
  save-all
  stop
  help
  ```

> [!NOTE]
> Online-mode authentication is not implemented yet, so anyone can join under any username. Pair operator rights with the whitelist on any shared network.

<details>
<summary><b>Settings the server reads today</b></summary>

<br>

Create a `server.properties` file next to where you start the server.

| Key | Default | Notes |
|:--|:--|:--|
| `server-port` | `25566` | Vanilla uses 25565. A port on the command line wins. |
| `motd` | `AURA-Rattle v26 …` | Text in the server list |
| `max-players` | `20` | From 1 to 1000 |
| `view-distance` | `2` | Vanilla uses 10. Streaming is capped at 7. |
| `level-seed` | `424242` | Positive whole numbers only for now |
| `level-type` | `DEFAULT` | `FLAT`, `AMPLIFIED`, `LARGEBIOMES`, `CUSTOMIZED` |
| `pvp` | `true` | |
| `hardcore` | `false` | |
| `resource-pack` | empty | URL |
| `resource-pack-sha1` | empty | |
| `auth-proxy` | off | Loopback only, experimental |
| `online-mode` | `false` | `true` only prints a warning |

Any other key is ignored without a message. For a server icon, put a 64 × 64 `server-icon.png` in the same folder. There is [one ready to use](assets/server-icon.png).

</details>

<br>

## Before you host it

RattleCraft is an experiment. It is fun to run with friends on a private network, and not ready for the open internet.

- **Names are not verified.** The server runs in offline mode, so anyone can join under any name. Use the whitelist, and put the server behind a VPN or a trusted tunnel.
- **It has not been played through with the real game client.** Tests speak the protocol directly.
- **Parts of the scoreboard are being checked again.** Some tests only show that a block or window appears, not that it behaves like vanilla. The [v28 milestone](ROADMAP.md#v28-true-to-vanilla) covers this.
- **Rattle itself is a research preview.** Its authors say it is unaudited and not meant for production.

<br>

## How it is built

```mermaid
flowchart LR
    client(["Minecraft 1.8.9 client"]) <-->|"protocol 47"| main

    subgraph server ["RattleCraft"]
        main["<b>main.rt</b><br>network, tick loop, state"]
        bridges["<b>v25 bridges</b><br>connect rules to the live server"]
        rules["<b>v24 rules</b><br>world, gameplay, entities"]
        plugins["<b>plugin host</b><br>sandboxed scripts"]
        main <--> bridges <--> rules
        main <--> plugins
    end

    main <--> disk[("World save<br>Anvil import and export")]

    classDef gold fill:#FFB81C,stroke:#0E3B43,color:#0E3B43
    classDef teal fill:#0E3B43,stroke:#0E3B43,color:#FFF6DC
    class client,disk gold
    style server fill:#FFF6DC,stroke:#0E3B43,color:#0E3B43
    class main,bridges,rules,plugins teal
```

| Path | What it holds |
|:--|:--|
| `src/main.rt` | Network, tick loop, saving, commands and the plugin host |
| `src/v24_*.rt` | Vanilla rules as plain functions: world, gameplay, entities and protocol |
| `src/v25_*_bridge.rt` | Code that connects those rules to the running server |
| `tests/` | Fake 1.8.9 clients, in Python, that test the server over TCP |
| `FEATURES.md` | The full scoreboard, line by line |

**What is proven today.** Four small functions in this repository carry machine-checkable contracts, among them the one that gives the length of a protocol VarInt. Everything else is tested, not proven. Extending the proofs to redstone power, inventory moves and lighting is on the roadmap.

<br>

## Where it is going

| Milestone | In one sentence |
|:--|:--|
| [**v27** Foundations](ROADMAP.md#v27-foundations) | Anyone can clone it, build it and run every test |
| [**v28** True to vanilla](ROADMAP.md#v28-true-to-vanilla) | Every green line is backed by a test vanilla itself would pass |
| [**v29** Hardened](ROADMAP.md#v29-hardened) | A hostile client cannot crash it, cheat it or corrupt a world |
| [**v30** Speed](ROADMAP.md#v30-speed) | 100 players at 20 ticks per second |
| [**v31** Yours to run](ROADMAP.md#v31-yours-to-run) | Full configuration and a stable plugin API |
| [**v32** Release candidate](ROADMAP.md#v32-release-candidate) | Played start to finish with the real client |

<br>

## Contribute

The most useful things you can do right now:

- **Play it with a real 1.8.9 client** and report anything that feels wrong.
- **Pick an issue** from the [current milestone](https://github.com/PrivacyOnion/RattleCraft/milestones). Each one says what "done" means.
- **Compare a mechanic with vanilla** and write a test that shows the difference.

One rule matters more than the others: a feature turns green only when a live test proves it behaves like vanilla. Read [CONTRIBUTING.md](CONTRIBUTING.md) first.

<br>

<div align="center">

<img src="assets/logo.svg" alt="" width="72">

<br><br>

<sub>RattleCraft is not affiliated with Mojang or Microsoft. Minecraft is a trademark of Mojang AB.</sub>

</div>
