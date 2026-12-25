# Changelog

Versions follow the [roadmap](ROADMAP.md). Notes up to v26, when the project was
called AURA-Rattle, are in [docs/history](docs/history/CHANGELOG-aura-v2-v26.md).

## Unreleased (v27)

### Changed

- **The project is RattleCraft everywhere.** The binary is `target/release/rattlecraft`
  and the save file is `rattlecraft-state.txt`. An old `aura-rattle-state.txt` is loaded
  when no new file exists, and is never changed (RC-06).
- **Source folders.** `src/v24_*.rt` is now `src/rules/`, `src/v25_*_bridge.rt` is now `src/bridge/`.
- **The scoreboard is 178 of 329.** An audit of every green line took it from 294 to 177 (RC-11),
  and water flow then earned its line back (RC-19).
- **No operators on a new server.** Use `--op NAME`, `ops.txt` or the console (RC-30).

### Added

- The Apache-2.0 license (RC-05).
- One command for every test suite, with parallel runs: `python3 tests/run_all.py -j 4` (RC-03).
- A repeatable benchmark: `python3 bench/run_benchmark.py` (RC-40).
- Five example plugins in `plugins/`, and the plugin condition `if notcancelled` (RC-54).
- More `server.properties` keys: `gamemode`, `difficulty`, `white-list`, `spawn-monsters`,
  `allow-nether`, `enable-command-block`.
- Vanilla hostile mob spawning (RC-24) and random ticks per chunk section (RC-13).

### Faster

- **Building chunks is about 13 times faster.** Arriving in a new area took about 1,340 ms
  for 25 chunks and now takes about 100 ms. Generated blocks are unchanged.
- **First login takes about 50 ms** instead of 1,555 ms (RC-44).
- Mobs, redstone, fluids and falling blocks reuse the generated terrain instead of computing it
  again. A small scene with a spawner went from 47 to 8 ms per tick.
- The tick no longer copies every changed block (RC-41), and changes are stored per chunk
  (RC-42). With 25 players and 100,000 changes the median tick went from 25.3 to 4.5 ms.

### Fixed

- **Water and lava flow like vanilla.** They look for the nearest drop, so one source placed
  in mid-air changes 687 blocks instead of 13,431, and the server stays at 20 TPS (RC-19).
- Bone meal works on saplings, and trees take the size of their species. A planted sapling
  no longer turns into a tree after five seconds every time.
- Snow settles on tall builds, and no longer under a roof.
- Saves are atomic, with a checksum and a backup (RC-32).
- Malformed packets no longer disturb other players: one million fuzzed packets, no crash (RC-33).
- Blocks at negative coordinates are found correctly (RC-31).
