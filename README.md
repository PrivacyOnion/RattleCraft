<div align="center">

![AURA-Rattle](assets/banner.webp)

# AURA-Rattle

### A Minecraft 1.8.9 server written in a language that proves its own code.

**Protocol 47 · Offline-mode · Zero dependencies · 49,638 lines of [Rattle Foundation](https://github.com/rattle-foundation/rattle)**

[![Strict 1:1](https://img.shields.io/badge/strict%201%3A1-294%2F329%20(93.6%25)-brightgreen)](FEATURES.md)
[![Lines](https://img.shields.io/badge/lines-49%2C638-blue)](src/main.rt)
[![Functions](https://img.shields.io/badge/functions-1%2C773-blue)](src/main.rt)
[![Binary](https://img.shields.io/badge/binary-3.5%20MB-orange)](#performance)
[![RAM](https://img.shields.io/badge/RAM%20boot-~2%20MB-purple)](#performance)
[![Ping](https://img.shields.io/badge/ping%20median-0.024%20ms-red)](#performance)

</div>

---

## Why

Every other Minecraft server is Java. AURA-Rattle is written **only** in
[Rattle Foundation](https://github.com/rattle-foundation/rattle), a Rust-like
language whose programs come with machine-checked proofs — and it aims at
the hardest target there is: **vanilla 1.8.9, 1:1**.

No fake greens. A feature only counts as done when a **live protocol test**
proves it behaves exactly like vanilla. The full 329-line scoreboard is in
[FEATURES.md](FEATURES.md).

## The numbers

| Metric | Value |
|---|---|
| Strict vanilla-identical features | **294 / 329 (93.6%)** |
| On the 322 features possible offline in 1.8.9 | **95.7%** |
| Plugins | **5 / 5** |
| Source | **49,638 lines**, 1,773 functions, 7 modules |
| Dependencies | **0** |
| Release binary | **3.5 MB**, compiles in ~12.8 s |
| RAM at boot | **~2 MB** (12.8 MB after bench) |
| Status ping, median | **0.024 ms** |
| Login + 25 chunks | **9.4 ms** warm, 1.6 s cold |
| Stress | 50 status+ping in 17.4 ms, **0 errors** |
| Tick rate | **20 TPS**, compensated |
| Unit tests | **525 / 525** |
| Live proof matrices | gameplay **75/75**, entities **96/97**, world **73/100** |
| Regression suites at 100% | **16** |

## What's inside

- **World** — procedural generation, 40+ biomes, caves, ores, structures,
  height-256 chunks, propagated lighting, weather, day/night, moon phases
- **Dimensions** — Overworld, Nether (portals, fortresses, pigmen), End
  (Ender Dragon with phases and crystals, exit portal, credits)
- **Mobs** — 32 entity kinds, pathfinding, villagers with professions and
  trading, Wither, Elder Guardian, breeding, spawners
- **Gameplay** — survival, hunger, XP, enchanting, brewing (14 potion
  lineages), anvils, beacons, fishing, maps, books, banners, fireworks
- **Redstone & physics** — pistons (12 blocks), hoppers, comparators,
  daylight sensors, fluids, TNT, falling blocks, explosions with raycast
- **Inventory** — every container, Click Window modes 0–6, double chests,
  dynamic crafting with NBT, exact enchant/anvil math
- **Commands** — the full vanilla set, selectors, tab-complete, scoreboard,
  teams, world border, `/execute`, `/clone`, `/fill`, SNBT `/blockdata`
- **Plugins** — sandboxed `.aura` scripts, hot-reload on file change,
  see [docs/PLUGINS.md](docs/PLUGINS.md)
- **Persistence** — Anvil region export/import (full height 256), player
  inventory/NBT/XP/spawn restored after restart
- **Admin** — OP bootstrap lock (first `/op` wins), whitelist, bans,
  anti-cheat that knows creative flight from cheating

## Architecture

```
src/
  main.rt                  live server: protocol, tick, world, entities
  v24_world.rt             1:1 world engine   (92 unit tests)
  v24_gameplay.rt          1:1 gameplay       (102 unit tests)
  v24_entities_proto.rt    entities + protocol (113 unit tests)
  v25_world_bridge.rt      live bridges, proven by TCP matrices
  v25_gameplay_bridge.rt
  v25_entities_bridge.rt
tests/                     29 live protocol-47 test suites (Python)
```

Core invariants are **formally proven** in the Rattle modules: redstone power
≤ 15 and monotone, inventory conservation (no duplication:
`remainder + moved ≡ incoming`), propagated light incremental ≡ recompute,
varint length 1–5.

## Performance

Measured on a shared VM, loopback, protocol 47 fake clients:

| Test | Result |
|---|---|
| Status + ping, median | 0.024 ms |
| Login + 25 chunks, warm | 9.4 ms |
| Login + 25 chunks, cold | 1,615 ms |
| 50 × status+ping stress | 17.4 ms, 0 errors |
| RSS boot / after bench | 1,956 KB / 12,784 KB |
| Binary size | 3.5 MB |

## Honest status

- **28 orange lines** remain: mostly far-away structures and random-tick
  physics whose live proof failed last run. Tracked in
  [issues #1](https://github.com/PrivacyOnion/aura-rattle/issues/1) and
  [#2](https://github.com/PrivacyOnion/aura-rattle/issues/2).
- **7 red lines** are blocked by design: 4 are post-1.8.9 features
  (grindstone, shield, elytra, modern protocols) and 3 need a TLS session
  server the Rattle standard library doesn't have yet (Mojang/Microsoft
  auth, RSA/AES encryption, signed capes). Encryption is **never** enabled
  without TLS. An optional loopback `auth-proxy=` sidecar exists, off by
  default.
- **Offline-mode only.** Usernames can be spoofed: use a whitelist, don't
  expose it raw to the internet.
- Not yet tested with a real graphical client by the maintainers; the proof
  matrices speak raw protocol 47.

## Roadmap

1. **28 orange → green** — structures + physics live proofs
2. **Audit** — panics, overflows, anti-cheat, duplication, fuzzing
3. **Perf** — tick and chunk-streaming profiling, 100+ fake players
4. **Modding** — stable versioned plugin API with events and permissions
5. **Config** — every `server.properties` key, vanilla-exact
6. **Protocol 1.21.1** — after 1.8.9 is done

See the [issues](https://github.com/PrivacyOnion/aura-rattle/issues) — each
one has acceptance criteria. Language problems found along the way are
collected in [docs/RATTLE-LANGUAGE-ISSUES.md](docs/RATTLE-LANGUAGE-ISSUES.md).

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md). Short version: prove it live or it
isn't green, snapshot before every version, measure don't guess.

---

<div align="center">

*Not affiliated with Mojang or Microsoft. Minecraft is a trademark of Mojang AB.*
*Built with [Rattle Foundation](https://github.com/rattle-foundation/rattle) — write it like Rust, prove that it works.*

</div>
