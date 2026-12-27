# Changelog

Versions follow the [roadmap](ROADMAP.md). Notes up to v26, when the project was
called AURA-Rattle, are in [docs/history](docs/history/CHANGELOG-aura-v2-v26.md).

## Unreleased (v27)

### Changed

- **The project is RattleCraft everywhere.** The binary is `target/release/rattlecraft`
  and the save file is `rattlecraft-state.txt`. An old `aura-rattle-state.txt` is loaded
  when no new file exists, and is never changed (RC-06).
- **Source folders.** `src/v24_*.rt` is now `src/rules/`, `src/v25_*_bridge.rt` is now `src/bridge/`.
- **The scoreboard is 321 of 329.** An audit of every green line took it from 294 to 177 (RC-11).
  Lines then earn their place back with a proof that plays the game: `tests/test_proof_*.py`.
- **No operators on a new server.** Use `--op NAME`, `ops.txt` or the console (RC-30).

### Added

- **Blocks of 1.9 to 1.12**: purpur, end stone bricks, end rods, chorus, beetroots, dirt paths, magma, bone and
  nether wart blocks, red nether bricks, observers, shulker boxes, glazed terracotta, concrete and concrete
  powder, with their recipes and furnace recipes. Powder falls and hardens in water, magma burns, beetroot
  grows, a shovel makes a path, chorus fruit teleports. A 1.8.9 player sees the nearest old block; the item
  keeps its identity when moved and placed. Not yet at that step: shulker box storage, observers that fire, the new combat,
  elytra, shields and totems (the items exist).
- **1.9 combat for 1.21.1 players**: the attack cooldown, 1.9 weapon damage and speeds, sweeping with a
  sword, the 1.9 armour formula, shields (an axe disables them) and totems of undying, which work for 1.8.9
  players too. 1.8.9 players keep 1.8 combat.
- **The off hand** for 1.21.1 players: the F key, the slot in the inventory, shields, totems, arrows and
  placing blocks from it. Saved with the player. 1.8.9 players do not see it. Not yet: eating from the off
  hand and shift-clicking a shield into it.
- **Elytra** for 1.21.1 players: gliding, gentle landings, wear, hitting a wall, and firework rockets for a
  boost. Every rocket lasts as long as a one-gunpowder rocket. Right-clicking armour now puts it on.
- **Shulker boxes** store 27 stacks and keep them when broken, for both versions. No box goes in a box.
  Not yet: dyeing a box, hoppers, and seeing the content in the item's tooltip.
- **Observers fire**: a short redstone pulse out of the back when the block they watch changes.
- **Minecraft 1.21.1 clients can join** (protocol 767), next to 1.8.9 ones: world, blocks, chat, entities,
  chests, furnaces and inventory. A first version, tested with a protocol client and mineflayer, not yet with
  the official game. Signs, chests and beds are drawn, and scoreboards, titles, boss bars, particles,
  explosions and riding reach the modern client. Stairs turn their corners, items keep their enchantments
  and names.
- 1.21.1 players can enchant at the table, rename on the anvil, set a beacon, trade with villagers, write and
  read books, see maps and tell potions apart.
- **Faster join and exploration.** A player is placed as soon as the 9 chunks around them are sent
  (10 joining at once: 800 ms to 150 ms here). Chunks are generated about three times faster, with the
  same world block for block.
- **A lighter tick with many players.** Mob positions go only to players close enough to see them, in one
  write per player, and a mob that has not moved is repeated once a second. Random block ticks read their
  neighbourhood under one lock. Growth, decay and light give the same results as before. A changed block is
  sent only to players who have its chunk, as in vanilla: this was most of the random tick cost.
- **20 TPS holds with 100 exploring players** (17.9 before, on the same machine). Each connection has its
  own send queue and writer thread, so the tick never waits for a socket, and a late tick is caught up, as
  in vanilla.
- Fix: a single client that stopped reading froze the whole server.
- Fix: `/gamemode` on another player was undone by that player's next packet.
- Fix: a 1.21.1 player saw someone eating or blocking as swimming.
- Fix: a change to an open furnace, brewing stand, chest or hopper could stay invisible when it happened
  just after the window was opened.
- Fix: the Ender Dragon gave its experience twice, directly to everyone in the End and as orbs, and the
  first orb picked up replaced the total. It now drops 12,000 XP as orbs where it dies, as in vanilla.
- `/give` takes the data value, as in vanilla: `/give <player> <item> <count> <data>`.
- Fix: the operator status packet now has the 1.8.9 layout.
- Fix: a villager flees the nearest zombie, not the first one of the world, and ignores zombies more than
  3 blocks above or below, as in vanilla (a zombie in a cave under a village no longer sends it running).
- Mobs that are not chasing no longer walk off drops of more than 3 blocks.
- Fix: mobs walk through a thin snow layer; a snow golem no longer climbs its own trail.
- Fix: picked-up items go to the hotbar, then the backpack, never into the crafting grid or armour slots.
- Faster chunk translation for 1.21.1 clients, with one lock per connection.
- Fix: players exploring apart no longer stall the server. The terrain and biome caches were emptied
  whenever they overflowed, so each tick rebuilt them (10 players: about 2 s a tick, now 7 ms).
- Much less CPU: biome cells are now kept, where every block lookup of the physics rebuilt them
  (3 players and 200 mobs: 76 % of a core down to 6 %).
- Faster chunk lighting: empty sky is skipped and each block's opacity is read once. Same light as before.

### Closer to vanilla

- **The terrain follows the biomes** (hills, oceans, swamps, rivers), large-biome worlds work,
  and nether fortresses moved onto the bridges. Existing worlds get new terrain in chunks
  that were never changed.
- Villages, witch huts and monuments have their mobs; bats stay underground; mushroom
  islands, swamp vines, snowfall, skins and mob sounds.
- Fix: a player hovering in survival is now kicked, as intended.
- Crafting, furnaces, brewing and the beacon follow the 1.8.9 recipes and timings.
- Hunger, damage, armour, saving and restart behave as in the game.
- Block hardness, tools, drops, XP, placement direction and support.
- Fluid currents move items and mobs; fire spreads, burns out and obeys `doFireTick`;
  TNT is a visible entity and chains; ice and snow melt from block light only.
- Repeaters, comparators and redstone torches point the vanilla way.
- Leads, saddles, name tags, soul sand, cobwebs, footstep sounds, giant trees.
- Pressure plates and tripwire react to what stands on them; droppers fill containers;
  the daylight sensor follows the sun and can be inverted; command blocks can be edited
  from the vanilla screen.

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
