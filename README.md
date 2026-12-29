<div align="center">

<img src="assets/banner.svg" alt="Rattlestone" width="100%">

<br><br>

**A Minecraft server written from scratch in [Rattle](https://github.com/rattle-foundation/rattle).**<br>
Players on 1.8 and on 1.21.1 share the same world. No Java, no plugins to stack, one 6 MB program.

<br>

[![Minecraft 1.8 to 1.12.2](https://img.shields.io/badge/Minecraft-1.8_to_1.12.2-0E3B43?style=flat-square&labelColor=FFB81C)](#supported-versions)
[![Minecraft 1.20.5 to 1.21.1](https://img.shields.io/badge/Minecraft-1.20.5_to_1.21.1-0E3B43?style=flat-square&labelColor=FFB81C)](#supported-versions)
[![Windows and Linux](https://img.shields.io/badge/Windows%20%7C%20Linux-x86__64-0E3B43?style=flat-square&labelColor=FFB81C)](#quick-start)
[![Tests](https://github.com/PrivacyOnion/Rattlestone/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/PrivacyOnion/Rattlestone/actions/workflows/tests.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-0E3B43?style=flat-square&labelColor=FFB81C)](LICENSE)
[![Status](https://img.shields.io/badge/status-experimental-FF4F64?style=flat-square&labelColor=0E3B43)](#before-you-host-it)

[**Quick start**](#quick-start) &nbsp;&nbsp; [**Versions**](#supported-versions) &nbsp;&nbsp; [**Features**](#features) &nbsp;&nbsp; [**Run a server**](#run-a-server) &nbsp;&nbsp; [**Performance**](#performance) &nbsp;&nbsp; [**Build**](#build-from-source)

</div>

<br>

## Why Rattlestone

- **One program.** Download it, start it, join. There is no runtime to install and no dependency to update.
- **Several generations of Minecraft together.** Each client gets the game in its own protocol: nothing to install on either side.
- **Light.** About 14 MB of memory with one player, 33 MB with 25 standing still.
- **Written to be checked.** Every change runs the whole test suite: programs that join over TCP and play.

Rattlestone is **experimental**: good for a private server with friends, not yet for a public one. [Read why](#before-you-host-it).

<br>

## Quick start

You need a **64-bit Intel or AMD processor with AVX2** (most PCs since 2013).

1. Download the archive for your system from the [releases page](https://github.com/PrivacyOnion/Rattlestone/releases): Windows (`.zip`) or Linux (`.tar.gz`). The `.sha256` file beside it lets you check the download.
2. Unpack it and run `start.bat` (Windows) or `./start.sh` (Linux).
3. In Minecraft, open *Multiplayer*, then *Direct Connect*, and enter `localhost`.
4. To become operator, type `op YourName` in the server window.

The Windows program is not code-signed, so SmartScreen may warn on the first start. There is no macOS build: Rattle does not target it yet.

<br>

## Supported versions

| Minecraft client | Joins | What it gets |
|:--|:--:|:--|
| **1.8 – 1.8.9** | ✅ | The native protocol, 1.8 combat |
| **1.9 – 1.12.2** | ✅ | The same game, rewritten for the client. Newer blocks look like their nearest old one, no off hand, 1.8 combat |
| **1.13 – 1.20.4** | ❌ | Not yet |
| **1.20.5 – 1.21.1** | ✅ | Modern blocks, items and mobs, 1.9 combat, off hand, elytra |

Everyone is in one world. A newer block is shown to an older player as its closest match, and still does its real job.

<br>

## Features

<table>
<tr>
<td width="50%" valign="top">

### World
Overworld, Nether and End. Biomes, caves, ravines, ores, weather, day and night, propagated light. Deepslate, copper and cherry groves in new worlds. Anvil import and export.

New worlds use [terrain-aware village streets and buildings](docs/VILLAGES.md), plus rolling desert ridges. Existing saves keep their previous terrain generator.

</td>
<td width="50%" valign="top">

### Creatures
The 1.8 mobs with pathfinding, and 43 added since, from the husk to the warden. Villagers who trade, animals that breed, the Ender Dragon, the Wither and the Elder Guardian.

</td>
</tr>
<tr>
<td valign="top">

### Survival
Hunger, experience, enchanting, brewing, anvils, beacons, fishing, maps, books, banners and fireworks.

</td>
<td valign="top">

### Redstone
Pistons that push 12 blocks, hoppers, comparators, repeaters, observers, daylight sensors, note blocks and dispensers.

</td>
</tr>
<tr>
<td valign="top">

### Commands
The vanilla command set with selectors and tab completion, scoreboards, teams, titles, boss bars and world border.

</td>
<td valign="top">

### Modern content
The blocks and items of 1.9 to 1.21, netherite, trident, crossbow, mace, shields, totems and shulker boxes.

</td>
</tr>
</table>

Against vanilla 1.8.9, **321 of 329 features are proven by a live test**: the line-by-line list is in [FEATURES.md](FEATURES.md).

### Not there yet

- Vanilla's exact terrain: the generator is our own.
- The −64 to 319 world height: chunks are 256 blocks high.
- Armour trims, waterlogging, dyeing shulker boxes, some mob details.
- Riding boats and mounts from 1.9 to 1.12.2 has not been checked.

<br>

## Run a server

### Operators

A new server has **no operators**. Use any of these:

```sh
./rattlestone --op YourName           # repeatable; --op=Alice:4 sets a level
```

- an `ops.txt` file next to the server, one `name` or `name:level` per line (levels `0` to `4`);
- the server window: `op YourName`, `op Helper 2`, `deop Helper`, `list`, `save-all`, `stop`, `help`.

### Settings

The first start writes `server.properties`, with every key explained. Restart after a change.

<details>
<summary><b>All settings</b></summary>

<br>

| Key | Default | Notes |
|:--|:--|:--|
| `premium` | `false` | `true`: only bought Minecraft accounts, encrypted, with their skin. Needs `curl`. `online-mode` is accepted too. |
| `server-port` | `25565` | A port on the command line wins. |
| `server-ip` | all | Address listened on |
| `motd` | `Rattlestone v26 …` | Text in the server list |
| `max-players` | `20` | From 1 to 1000 |
| `white-list` | saved value | Names go in `whitelist.txt`, one per line |
| `op-permission-level` | `4` | Level given by `/op` |
| `gamemode` | `creative` | Name or number, for new players |
| `force-gamemode` | `false` | Puts that mode back at every join |
| `difficulty` | saved value | `peaceful` to `hard`, or `0` to `3` |
| `hardcore` | `false` | |
| `pvp` | `true` | |
| `allow-flight` | `false` | Stop correcting players who hover |
| `spawn-protection` | `0` | Radius where only operators build |
| `player-idle-timeout` | `0` | Minutes, `0` for never |
| `enable-command-block` | `false` | |
| `level-seed` | `424242` | Positive whole numbers only for now |
| `level-type` | `DEFAULT` | `FLAT`, `AMPLIFIED`, `LARGEBIOMES`, `CUSTOMIZED` |
| `view-distance` | `2` | Vanilla uses 10. Streaming is capped at 7. |
| `spawn-monsters`, `spawn-animals`, `allow-nether` | `true` | |
| `resource-pack`, `resource-pack-sha1` | empty | URL and hash |

For a server icon, put a 64 × 64 `server-icon.png` in the same folder. There is [one ready to use](assets/server-icon.png).

</details>

### Saves and backups

The world is in the `save` folder, next to where you start the server:

```text
save/
  level.txt          time, weather, spawn point
  overworld/         blocks changed, one file per 512 x 512 region
  nether/  end/
  containers.txt     chests, furnaces, signs
  players/           one file per player, inventory and ender chest
  entities.txt       mobs, villagers, dropped items
  progress.txt       advancements
  server.txt         operators, whitelist, bans, scoreboard, teams
```

To back it up, copy the folder. `save.bak` is the save before the last one. To edit a file by hand, stop the
server, make the change, then delete `save/manifest.txt`. A world saved by an earlier version, in a single
file, is converted at the first save and the old file is kept in `old-save/`.

### Plugins

Small sandboxed text scripts, with no file or network access, reloaded when you save them.
[Five examples](plugins/) are included, and [docs/PLUGINS.md](docs/PLUGINS.md) explains how to write one (in French).

### Building and performance tools

| Command (operators) | What it does |
|:--|:--|
| `//wand`, `//pos1`, `//pos2` | Select two corners (the wooden axe: left click, right click) |
| `//set`, `//replace`, `//walls`, `//outline` | Fill the selection, up to 500,000 blocks |
| `//copy`, `//cut`, `//paste [-a]`, `//rotate`, `//stack` | Move builds around |
| `//sphere`, `//hsphere`, `//cyl`, `//hcyl` | Shapes around you |
| `//undo`, `//redo` | The last 15 edits |
| `/profiler` (or `/spark`) `[start seconds / stop]` | Where tick time goes, saved in `profils/` |
| `/tpsbar` | TPS and tick time above the hotbar |
| `/loopspawn <mob> <count>` | Spawn many mobs, ten a tick |

Blocks placed by `//` commands stay as they are: sand does not fall and water does not flow until touched.

### Web panel (optional)

Manage a local Windows server or a dedicated Linux server from your browser. The [web panel](docs/PANEL.md) includes live logs, player controls, a file editor, settings, backups and updates.

![Rattlestone web panel showing an example session with simulated players and resource usage](assets/panel-overview.png)

<br>

## Before you host it

Rattlestone is an experiment. Run it for friends on a private network, not on the open internet.

- **Names are not verified unless `premium=true`.** By default anyone can join under any name: use the whitelist, and put the server behind a VPN or a trusted tunnel.
- **Premium login is unaudited.** It uses the server's own RSA and AES code, and has not been tried with a real account.
- **New players are in creative** unless you set `gamemode=survival`.
- **Most of it is tested by programs that speak the protocol,** not by hours of play. Report what feels wrong with the real client.
- **Rattle itself is a research preview.** Its authors say it is unaudited and not meant for production.

Security reports: see [SECURITY.md](SECURITY.md).

<br>

## Performance

### 30 bots exploring

![30 bots exploring on one machine. Rattlestone, PaperSpigot 1.8.8 and Vanilla 1.8.9 reached 20, 19.3 and 9.5 TPS respectively. Memory after exploration was 335 MB, 1.3 GB and 1.3 GB. Empty servers used 40 MB, 970 MB and 730 MB.](assets/exploration-30-bots.png)

One reported run per server on the same four-core VM, with view distance 7 and Java heap flags `-Xms1G -Xmx4G`. The chart is a snapshot of that run. Raw logs and the exact Rattlestone revision are unavailable, so these results cannot be verified against the current build.

### Stationary players

| Simulated 1.8.9 players, standing still | 1 | 25 |
|:--|--:|--:|
| Tick time, median | 0.4 ms | 0.6 ms |
| Tick time, 99th percentile (the budget is 50 ms) | 5.4 ms | 5.3 ms |
| Memory | 14 MB | 33 MB |
| Login, median | 5 ms | 14 ms |

<sub>Measured on 28 December 2026 on a shared 4-core Xeon VM over loopback, view distance 2. Players who explore cost much more than players who stand still. Repeat it with <code>python3 bench/run_benchmark.py --quick</code>.</sub>

<br>

## Build from source

Use Python 3.11 or newer. CI uses Rattle **v0.1.0-preview.2** on Linux and **v0.1.0-preview.4** on Windows.

```sh
curl -fsSL https://rattle-foundation.github.io/install.sh | sh -s -- --version v0.1.0-preview.2
. ~/.rattle/env

git clone https://github.com/PrivacyOnion/Rattlestone.git
cd Rattlestone
cargo-rattle build --release
./target/release/rattlestone
```

On Windows, use [Rattle v0.1.0-preview.4](https://github.com/rattle-foundation/rattle/releases/tag/v0.1.0-preview.4). The earlier preview.2 Windows runtime cannot launch curl, even when it is installed. Rebuild the executable after upgrading the compiler.

For premium login, check that `curl.exe --version` works, set `premium=true` in server.properties, leave `session-server` empty to use Mojang and restart the server. Look for `premium` in the startup line. If session verification fails, the connection is refused. The premium test suite uses a local session server and needs no Minecraft account.

**Run the tests** after a build. Each suite gets its own server and its own empty world.

```sh
python3 tests/run_all.py -j 4 --json results.json
```

**What is proven.** Four small functions carry machine-checkable contracts, among them the one that gives the length of a protocol VarInt. Everything else is tested, not proven.

<br>

## How it is built

```mermaid
flowchart LR
    old(["1.8 client"]) <-->|"protocol 47"| main
    middle(["1.9 – 1.12.2 client"]) <--> v112
    modern(["1.20.5 – 1.21.1 client"]) <--> translate

    subgraph server ["Rattlestone"]
        v112["<b>modern/v112.rt</b><br>1.9 – 1.12.2 translation"]
        translate["<b>modern.rt</b><br>modern translation"]
        main["<b>main.rt</b><br>network, tick loop, state"]
        bridges["<b>bridge/</b><br>connect rules to the live server"]
        rules["<b>rules/</b><br>world, gameplay, entities"]
        plugins["<b>plugin host</b><br>sandboxed scripts"]
        v112 <--> main
        translate <--> main
        main <--> bridges <--> rules
        main <--> plugins
    end

    main <--> disk[("save/ folder")]

    classDef gold fill:#FFB81C,stroke:#0E3B43,color:#0E3B43
    classDef teal fill:#0E3B43,stroke:#0E3B43,color:#FFF6DC
    class old,middle,modern,disk gold
    style server fill:#FFF6DC,stroke:#0E3B43,color:#0E3B43
    class main,bridges,rules,plugins,translate,v112 teal
```

| Path | What it holds |
|:--|:--|
| `src/main.rt` | Network, tick loop, commands and the plugin host |
| `src/rules/` | Vanilla rules as plain functions: world, gameplay, entities and protocol |
| `src/bridge/` | Code that connects those rules to the running server |
| `src/savedir.rt` | The `save` folder |
| `src/modern.rt` | The 1.20.5 to 1.21.1 translation, with tables built by `tools/gen_modern.py` |
| `src/modern/v112.rt` | The 1.9 to 1.12.2 translation, with packet numbers built by `tools/gen_middle.py` |
| `src/legacy.rt` | What a 1.8.9 player sees for blocks and items newer than its game |
| `tests/` | Fake clients, in Python, that test the server over TCP |
| `bench/` | The benchmark, with 1 to 100 simulated players |

### Size

**99,868 lines** of code and documentation.

| Part | Files | Lines |
|:--|--:|--:|
| The server, in Rattle | 33 | 64,157 |
| Tests, tools and benchmark, in Python | 84 | 32,416 |
| Documentation | 14 | 3,295 |
| **Total** | **131** | **99,868** |

<sub>Every line of the tracked <code>.rt</code>, <code>.py</code> and <code>.md</code> files, blank lines and comments included. GitHub does not know Rattle yet, so its language bar counts the <code>.rt</code> files as Rust.</sub>

<br>

## Where it is going

1. **Versions 1.13 to 1.20.4**, the gap in the middle.
2. **The modern world:** −64 to 319 height, trims, waterlogging.
3. **Hardening:** a hostile client should not be able to crash it, cheat it or corrupt a world.
4. **Speed:** 100 players who explore at 20 ticks per second.

The detailed milestones are in [ROADMAP.md](ROADMAP.md).

## Contribute

- **Play it** with a real client and [report](https://github.com/PrivacyOnion/Rattlestone/issues) anything that feels wrong.
- **Compare a mechanic with vanilla** and write a test that shows the difference.
- **Pick an issue** from the [current milestones](https://github.com/PrivacyOnion/Rattlestone/milestones).

A feature turns green only when a live test proves it behaves like vanilla. Read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## License

[Apache License 2.0](LICENSE), the same license as Rattle.

<br>

<div align="center">

<img src="assets/logo.svg" alt="" width="72">

<br><br>

<sub>Rattlestone is not affiliated with Mojang or Microsoft. Minecraft is a trademark of Mojang AB.</sub>

</div>
