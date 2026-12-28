<div align="center">

<img src="assets/banner.svg" alt="Rattlestone" width="100%">

<br><br>

**A Minecraft 1.8.9 server written from scratch in [Rattle](https://github.com/rattle-foundation/rattle).**<br>
Clients from 1.9 to 1.12.2 and from 1.20.5 to 1.21.1 can join too. No Java. No dependencies. One 6 MB binary.

<br>

[![Minecraft 1.8.9](https://img.shields.io/badge/Minecraft-1.8.9-0E3B43?style=flat-square&labelColor=FFB81C)](#what-works)
[![Minecraft 1.21.1](https://img.shields.io/badge/Minecraft-1.21.1-0E3B43?style=flat-square&labelColor=FFB81C)](#minecraft-1211)
[![Protocols 47 and 767](https://img.shields.io/badge/protocols-47%20%7C%20767-0E3B43?style=flat-square&labelColor=FFB81C)](#what-works)
[![Scoreboard](https://img.shields.io/badge/scoreboard-321%20%2F%20329-0E3B43?style=flat-square&labelColor=FFB81C)](FEATURES.md)
[![Lines](https://img.shields.io/badge/lines-101k-0E3B43?style=flat-square&labelColor=FFB81C)](#size)
[![Dependencies](https://img.shields.io/badge/dependencies-0-0E3B43?style=flat-square&labelColor=FFB81C)](#how-it-is-built)
[![License](https://img.shields.io/badge/license-Apache--2.0-0E3B43?style=flat-square&labelColor=FFB81C)](LICENSE)
[![Status](https://img.shields.io/badge/status-experimental-FF4F64?style=flat-square&labelColor=0E3B43)](#before-you-host-it)

[**What works**](#what-works) &nbsp;&nbsp; [**Run it**](#run-it) &nbsp;&nbsp; [**Plugins**](docs/PLUGINS.md) &nbsp;&nbsp; [**Roadmap**](ROADMAP.md) &nbsp;&nbsp; [**Contribute**](CONTRIBUTING.md)

</div>

<br>

## Why it exists

Rattle is a young, Rust-like language that can prove properties of the code you write. Rattlestone is what happens when you point it at something large and unforgiving: a complete game server, with its own network protocol, physics, world generation and players who know exactly how a piston should behave.

The target is simple to state and hard to reach: **behave exactly like vanilla 1.8.9.**

<br>

## At a glance

| Measure | Value |
|:--|:--|
| **Vanilla 1.8.9 scoreboard** | 321 of 329 features proven by a live test, 2 partial, 6 outside the target |
| **Client versions** | 1.8.9 natively; 1.9 to 1.12.2 and 1.20.5 to 1.21.1 through translation layers |
| **CPU, 3 players and 200 mobs** | 6 % of one core |
| **Memory at boot** | about 10 MB |
| **Status ping, median** | 0.024 ms on loopback |
| **Login with 25 chunks** | 9.4 ms warm, 1.6 s cold |
| **Release binary** | 6 MB |

<sub>Measured on a shared VM over loopback, ping and login on v26. Your numbers will differ. Repeat them with <code>python3 bench/run_benchmark.py</code>.</sub>

<br>

## Size

**99,843 lines** of code and documentation.

| Part | Files | Lines |
|:--|--:|--:|
| The server, in Rattle | 33 | 64,143 |
| Tests, tools and benchmark, in Python | 84 | 32,387 |
| Documentation | 14 | 3,313 |
| **Total** | **131** | **99,843** |

<sub>Every line of the tracked <code>.rt</code>, <code>.py</code> and <code>.md</code> files, blank lines and comments included. Generated tables, images and saves are not counted.</sub>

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
Small sandboxed text scripts that reload when you save the file. They have no file or network access. [Five examples](plugins/) are included.

</td>
</tr>
</table>

Worlds can be exported to and imported from the vanilla Anvil format.

### Building and performance tools

Building tools, for operators:

| Command | What it does |
|---|---|
| `//wand`, `//pos1`, `//pos2` | Select two corners (the wooden axe: left click, right click) |
| `//set`, `//replace`, `//walls`, `//outline` | Fill the selection, up to 500,000 blocks |
| `//copy`, `//cut`, `//paste [-a]`, `//rotate`, `//stack` | Move builds around |
| `//sphere`, `//hsphere`, `//cyl`, `//hcyl` | Shapes around you |
| `//undo`, `//redo` | The last 15 edits |
| `/profiler` (or `/spark`) `[start seconds / stop]` | Where tick time goes, saved in `profils/` |
| `/tpsbar` | TPS and tick time above the hotbar |
| `/loopspawn <mob> <count>` | Spawn many mobs, ten a tick |

Blocks placed by `//` commands stay as they are: sand does not fall and water does not flow until touched.

### Minecraft 1.9 to 1.12.2

These clients get what a 1.8.9 client gets, rewritten for their version (`src/modern/v112.rt`): same world,
same blocks and items, 1.8 combat. Blocks and items newer than 1.8 appear as their nearest old neighbour,
there is no off hand, and riding boats or mounts has not been checked.

### Minecraft 1.21.1

A 1.21.1 client plays in the same world as 1.8.9 players (1.21, 1.20.6 and 1.20.5 too). The server translates at the edge, and newer content is being added version by version. A 1.21.1 player fights the 1.9 way, a 1.8.9 player the 1.8 way. The blocks of 1.9 to 1.12 are in: a 1.8.9 player sees each of them as the nearest old block, and using it still does the real thing.

| Works | Missing |
|:--|:--|
| World, blocks, chat, players and mobs | Vanilla's exact terrain: the generator is our own |
| Inventory, crafting, chests, furnaces | The −64 to 319 world height |
| Enchanting, anvil, beacon, brewing potions, command suggestions, recipe book | Versions 1.13 to 1.20.4 |
| Blocks of 1.9 to 1.12: purpur, end stone bricks, concrete, terracotta, magma, beetroot, paths, shulker box storage, observers… | Dyeing shulker boxes |
| Every block and item of 1.13 to 1.21 (592 blocks, 210 items), and deepslate, copper, cherry groves, netherite in new worlds | Armour trims, waterlogging |
| The mobs added after 1.8, trident, crossbow, mace, and the newer function blocks | Some mob details |
| 1.9 combat for 1.21.1 players: cooldown, sweep, shields, totems, off hand, elytra | |
| Villager trading, books, maps | |
| Signs, scoreboards, titles, boss bars | |
| Particles, sounds, explosions, riding | |

<br>

## Run it

You need a **64-bit Intel or AMD processor with AVX2** (most PCs since 2013).

### Download

1. Get the archive for your system from the [releases page](https://github.com/PrivacyOnion/Rattlestone/releases): Windows (`.zip`) or Linux (`.tar.gz`). A `.sha256` file beside it lets you check the download.
2. Unpack it and run `start.bat` (Windows) or `./start.sh` (Linux). There is nothing to install.
3. In Minecraft **1.8.9** to **1.12.2**, or **1.20.5** to **1.21.1**, choose *Multiplayer*, then *Direct Connect*, and enter `localhost`.

The Windows program is not code-signed, so SmartScreen may warn on the first start. There is no macOS build: Rattle does not target it yet.

### Build from source

Needs Python 3.11 or newer and Rattle **`v0.1.0-preview.2`** (`commit af85f4ed9041`).

```sh
curl -fsSL https://rattle-foundation.github.io/install.sh | sh -s -- --version v0.1.0-preview.2
. ~/.rattle/env

git clone https://github.com/PrivacyOnion/Rattlestone.git
cd Rattlestone
cargo-rattle build --release
./target/release/rattlestone
```

On Windows, install Rattle with `install.ps1` from the same site.

### Web panel (optional)

The server does not need it. To run a dedicated Linux machine from a browser, see [docs/PANEL.md](docs/PANEL.md).

### Grant operator rights


A fresh server starts with **no operators** — players have level `0` until you explicitly promote someone. Use any of these three ways:

- **Command line** (repeatable, overrides saved level):
  ```sh
  ./rattlestone --op YourName
  ./rattlestone --op=Alice:4 --op Bob:2
  ```
- **`ops.txt`** next to where you start the server (one player per line, optional `:level` from `0` to `4`, default `4`, `#` comments; merged without duplicates and keeps existing operators from `rattlestone-state.txt`):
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

### The world on disk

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

To back it up, copy the folder; `save.bak` is the save before the last one. To edit it by hand, stop the
server, make the change, then delete `save/manifest.txt`. A world saved by an earlier version, in a single
file, is converted at the first save and the old file is kept in `old-save/`.

> [!NOTE]
> With `premium=false` (the default), anyone can join under any username: set `premium=true`, or pair operator rights with the whitelist.

<details>
<summary><b>Settings (<code>server.properties</code>)</b></summary>

<br>

The server writes this file on its first start, with every key and its explanation, and adds the keys
missing from an older one without changing how it behaves. An empty value leaves the default, or what an
in-game command set. Restart after a change.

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

<br>

## Before you host it

Rattlestone is an experiment. It is fun to run with friends on a private network, and not ready for the open internet.

- **Names are not verified unless `premium=true`.** In offline mode anyone can join under any name: use the whitelist, and put the server behind a VPN or a trusted tunnel. The premium login uses the server's own RSA and AES code, which nobody has audited, and has not been tried with a real account.
- **Most of it is tested by programs that speak the protocol,** not by hours of play. Report what feels wrong with the real client.
- **Rattle itself is a research preview.** Its authors say it is unaudited and not meant for production.

<br>

## How it is built

```mermaid
flowchart LR
    client(["Minecraft 1.8.9 client"]) <-->|"protocol 47"| main
    modern(["Minecraft 1.21.1 client"]) <-->|"protocol 767"| translate

    subgraph server ["Rattlestone"]
        main["<b>main.rt</b><br>network, tick loop, state"]
        bridges["<b>bridge/</b><br>connect rules to the live server"]
        rules["<b>rules/</b><br>world, gameplay, entities"]
        plugins["<b>plugin host</b><br>sandboxed scripts"]
        translate["<b>modern.rt</b><br>1.21.1 translation"]
        translate <--> main
        main <--> bridges <--> rules
        main <--> plugins
    end

    main <--> disk[("World save<br>Anvil import and export")]

    classDef gold fill:#FFB81C,stroke:#0E3B43,color:#0E3B43
    classDef teal fill:#0E3B43,stroke:#0E3B43,color:#FFF6DC
    class client,modern,disk gold
    style server fill:#FFF6DC,stroke:#0E3B43,color:#0E3B43
    class main,bridges,rules,plugins,translate teal
```

| Path | What it holds |
|:--|:--|
| `src/main.rt` | Network, tick loop, saving, commands and the plugin host |
| `src/rules/` | Vanilla rules as plain functions: world, gameplay, entities and protocol |
| `src/bridge/` | Code that connects those rules to the running server |
| `src/modern.rt` | The 1.20.5 to 1.21.1 translation, with tables built by `tools/gen_modern.py` |
| `src/modern/v112.rt` | The 1.9 to 1.12.2 translation, with packet numbers built by `tools/gen_middle.py` |
| `src/legacy.rt` | What a 1.8.9 player sees for blocks and items newer than its game |
| `tests/` | Fake 1.8.9 and 1.21.1 clients, in Python, that test the server over TCP |
| `plugins/` | Five small example plugins |
| `bench/` | The benchmark, with 1 to 100 simulated players |
| `FEATURES.md` | The full scoreboard, line by line |

**Run the tests** with one command, after a build. Each suite gets its own server and its own empty world.

```sh
python3 tests/run_all.py -j 4 --json results.json
```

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
| [**v33** One server, several protocols](ROADMAP.md#v33-one-server-several-protocols) | The game rules no longer depend on one protocol |
| [**v34** Minecraft 1.12.2](ROADMAP.md#v34-minecraft-1122) | 1.8.9 and 1.12.2 players share a world |
| [**v35** Minecraft 1.21.1](ROADMAP.md#v35-minecraft-1211) | The modern client can join |

<br>

## Contribute

The most useful things you can do right now:

- **Play it with a real 1.8.9 or 1.21.1 client** and report anything that feels wrong.
- **Pick an issue** from the [current milestone](https://github.com/PrivacyOnion/Rattlestone/milestones). Each one says what "done" means.
- **Compare a mechanic with vanilla** and write a test that shows the difference.

One rule matters more than the others: a feature turns green only when a live test proves it behaves like vanilla. Read [CONTRIBUTING.md](CONTRIBUTING.md) first.

<br>

## License

Rattlestone is under the [Apache License 2.0](LICENSE), the same license as Rattle.

<br>

<div align="center">

<img src="assets/logo.svg" alt="" width="72">

<br><br>

<sub>Rattlestone is not affiliated with Mojang or Microsoft. Minecraft is a trademark of Mojang AB.</sub>

</div>
