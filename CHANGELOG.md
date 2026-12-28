# Changelog

Versions follow the [roadmap](ROADMAP.md). Notes up to v26, when the project was
called AURA-Rattle, are in [docs/history](docs/history/CHANGELOG-aura-v2-v26.md).

## 0.1.0 (v27), the first download

### Fixed

- **Huge holes in the world on 1.20.5+ clients.** After a portal, a respawn or a reconnection far from the
  centre of the world, chunks were sent before the client knew where it was: it threw them away and they never
  came back.
- Mobs did not see the caves that are actually generated when choosing where to appear.
- **Terrain.** Compared with vanilla 1.8.9 over 16,000 chunks of the same seed, the underground was 16% open
  against 4%: a second, noise-based cave system on top of the vanilla-like one. It is gone (4.4% now), ravines
  are rare, and water, lake and mineshaft carving no longer leave water hanging over air. Cacti stand 1 to 3
  high and touch nothing, sand and gravel no longer float over caves, and plains have more grass and far
  fewer flowers. **On an existing world,** blocks placed or broken are kept but the ground around them is the
  new one: old caves and ravines fill in, and a player who logged out in one comes back inside the rock.
- **Reach is now checked.** A block more than 8 away cannot be mined, and a mob, player or vehicle out
  of reach cannot be hit or used. Spectators cannot hit or place. A mob that was just hit cannot be hit
  again for half a second, as in vanilla.
- **Buckets and flint and steel replaced any block,** bedrock included.
- Pistons move neither mob spawners, End portal blocks and frames, the dragon egg, signs, banners nor
  shulker boxes, and retracting no longer deletes a block that took the head's place.
- Harmful splash potions respect `pvp=false` and spare creative players; a raised sword stops blocking
  once lowered; a tamed animal cannot be taken over; books are only written while holding one.
- `/tell` honours `/ignore`, and selectors in it need an operator. In offline mode, a name is the same
  player whatever its case.
- Blazes and ghasts sank into the ground and then fell through it.
- Mobs could end up inside walls and then walk through them: a hit, an arrow, a leash or even a splash potion
  pushed them in, and no wall stopped them in the first five seconds after a server start. A zombie villager
  being cured no longer despawns.
- A mob that was hit did not flash red.
- Zombies and skeletons at the bottom of a hole open to the sky did not burn in daylight.
- **A creeper exploded at (0, 64, 0) instead of where it stood,** digging a crater at spawn and leaving its
  surroundings intact.
- `mobGriefing=false` now also stops creepers, ghasts and the wither from breaking blocks.
- An ender pearl no longer puts its thrower inside a wall or above the Nether roof.
- A nether portal takes four seconds of game time, however many movement packets the client sends.
- The WorldEdit axe no longer stops an operator in survival from mining: there it selects only after `//wand`.

- **A 1.21.1 client was thrown out on joining** ("Failed to decode ... UPDATE_RECIPES" through ViaVersion):
  the stonecutter and smithing recipes used the wrong type numbers.
- **Mobs walked without turning.** Body and head now face where they go.
- **Grass and flowers floated over caves and ravines,** and grew on sand and stone.
- **1.21.1 clients saw every command as unknown.** They now get the command list, and Tab completes
  commands and their arguments. 1.8.9 completion knows all 81 commands.
- **A 1.21.1 client near a player using a firework rocket with an elytra was sent an allay** carrying
  rocket data, which a real client refuses.
- `/give <player> <item>` gave to whoever typed it, `/clear <player>` emptied the inventory of whoever
  typed it, and `/xp <amount> <player>` ignored the player.
- An emptied slot kept its item's enchantments: after `/clear` the bare hand still hit with them, and
  the next item to arrive there could take them. `/clear <player> <item>` now removes that item only.
- **Positions sent before a portal or a teleport are no longer taken.** On a lagging server they could move
  the player back to where they came from, in the new world after a portal, until the client answered.
  As in vanilla, the server now ignores them, and sends the destination again if the answer does not come.
- **Item duplications, each played out by `tests/test_proof_dupes.py`.**
  A double-click on a crafting, anvil or smithing result gave it without using the ingredients.
  A middle-button drag in survival copied the held stack. Two players clicking the same chest at once could
  each take the whole stack. A connection that stopped reading stayed in the world after being replaced, and
  two logins at the same instant both entered, each with a copy of the inventory.
- **A normal drag over several slots** threw part of the stack on the ground instead of spreading it.
- **Closing a window** puts the stack held by the mouse back in the inventory, as in vanilla.

### Changed

- **The world is a folder.** `save/` holds one file per region, per player and per kind of data, instead of a
  single `rattlestone-state.txt`. An existing world is converted at its first save, and the old file is kept
  in `old-save/`. Going back to an older version means restoring that file.
- The internal issue scripts and audit report are no longer in the repository.
- The default port is 25565, Minecraft's own, instead of 25566.
- `premium=true` takes its randomness from the system call, which also exists on Windows.
- **The project is RattleCraft everywhere.** The binary is `target/release/rattlecraft`
  and the save file is `rattlecraft-state.txt`. An old `aura-rattle-state.txt` is loaded
  when no new file exists, and is never changed (RC-06).
- **Source folders.** `src/v24_*.rt` is now `src/rules/`, `src/v25_*_bridge.rt` is now `src/bridge/`.
- **The scoreboard is 321 of 329.** An audit of every green line took it from 294 to 177 (RC-11).
  Lines then earn their place back with a proof that plays the game: `tests/test_proof_*.py`.
- **No operators on a new server.** Use `--op NAME`, `ops.txt` or the console (RC-30).

### Added

- Downloads for Linux and Windows, built and started once by GitHub Actions, with their SHA-256.
- `SECURITY.md` and a bug report form. The web panel has its own page, `docs/PANEL.md`, and is optional.
- **Panel file explorer:** search, sorting by column, drag and drop with a progress bar, folders downloaded as
  zip, moving files, and an editor with line numbers, Ctrl+S and a warning before losing changes.

### Added

- **Item duplication fixes**: shift-clicking a trade while holding its product; loot from chests
  placed in the Nether; minecarts and boats not used up; fragile blocks dropped by a piston that
  does not move; a hopper drawing an item already picked up; chest minecarts reading the wrong
  inventory; windows staying usable after their chest is gone; two players picking up one arrow;
  the stack on the cursor kept through death; dead players picking up their own drops.
- More of the same: enchantments no longer pass to the next item in an emptied slot; a stack of
  books gets one enchantment, not sixty-four; a broken anvil stays broken; dispensers throw armour
  as it is; respawn is only for the dead; planting never replaces a block.
- **Crashes and freezes a client could cause**: malformed item data from a 1.21 client; memory
  kept after each 1.21 session; unlimited connections; huge `/me` messages kicking 1.8 clients;
  book text kicking 1.21 clients; `MIN / -1` in `/scoreboard`; endless water ticks at layer 0;
  signs written from anywhere; unbounded item data and `/ignore` lists.
- `/tp`, `/nether` and the like no longer count as a fall.
- **WorldEdit-like commands** for operators: `//wand`, `//set`, `//replace`, `//walls`, `//copy`,
  `//paste`, `//rotate`, `//stack`, `//sphere`, `//cyl`, `//undo`, `//redo`.
- **TNT no longer stalls the server**: each ray step of an explosion searched the whole list of nearby
  blocks. With 1,000 TNT the worst tick goes from 168 ms to 23 ms, and server CPU from 4.2 s to 0.6 s.
- **`/profiler`** (or `/spark`) records where tick time goes and writes a report to `profils/`, **`/tpsbar`**
  shows TPS and tick time above the hotbar, and **`/loopspawn <mob> <count>`** spawns mobs a few each tick.
- **`/fill` and `/clone` are fast**: blocks are written together and sent one packet a chunk, and redstone,
  water, sand and supports are only woken where something can react (clearing 32,768 blocks: 19.6 s before,
  0.02 s after).
- **Clients from 1.9 to 1.12.2 can join** (protocols 107 to 340), with the 1.8 rules of play.
- **1.20.5 and 1.20.6 clients can join** (protocol 766), with their own item and enchantment numbers,
  registries and jukebox songs. 1.21 clients already could (same protocol as 1.21.1).
- Web panel: a file explorer (browse, edit, upload, download, rename, delete inside the server folder),
  a form for every setting, and it restarts itself when an update changes it. `panel/update.sh` updates an
  installed server without reinstalling.
- `server.properties` is written complete and commented, and missing keys are added to an existing one
  without changing anything. New keys: `server-ip`, `spawn-protection`, `force-gamemode`,
  `allow-flight`, `player-idle-timeout`, `op-permission-level`.
- `premium=true` in `server.properties`: only bought Minecraft accounts get in. The connection is
  encrypted, the session is checked with Mojang (through `curl`), and players keep their official name,
  UUID and skin. 1.8.9 and 1.21.1.
- **Function blocks of 1.14 to 1.21 work**: composter, campfire cooking (shovel and flint turn it off and on),
  grindstone, stonecutter (a 1.8.9 player gets it as a chest of cuts), sweet berry bushes and cave vines,
  respawn anchor, bell; an axe strips logs and scrapes copper, honeycomb waxes it.
- **Recipes reach 1.21.1 clients** (crafting, stonecutting, netherite smithing): the recipe book opens filled
  and one click puts a recipe in the grid; the stonecutter and the smithing table are no longer empty.
- **The mobs added after 1.8** (43 of them, from husk and drowned to piglins, phantom, warden, allay, frog,
  camel, axolotl, goat): a 1.21.1 player sees the real mob, a 1.8.9 player a close stand-in. They spawn in
  their biomes, drop their loot and are saved. **Spawn eggs** now hatch, old and new.
- **Newer items work**: trident, crossbow (stays loaded), goat horn, wind charge, mace smash, brush on
  suspicious sand and gravel, fish buckets, honey bottle and suspicious stew.
- 1.21.1 players can eat and drink from the off hand.
- **Raids**: drink an ominous bottle (pillagers drop it) near villagers. Waves of pillagers,
  vindicators, ravagers, witches and evokers (3, 5 or 7 by difficulty), a boss bar on 1.21.1, gifts on
  victory. A raid in progress is not saved.
- **A web panel and a one-command installer** (`panel/`) for running one server on a Linux machine.
- **Advancements** (49 of the vanilla ones, five tabs) on 1.21.1 and **achievements** on 1.8.9, granted
  by what you carry and what you do, and saved with the world.

### Fixed

- A blow stronger than a mob's remaining health now kills it even when it drops nothing.
- The statistics screen no longer lists other players' achievements as your own.
- Strays, bogged and pillagers keep their distance and shoot instead of walking into the player.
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
- **240 building blocks of 1.13 to 1.21** (ids 256 and up): deepslate, blackstone, tuff, copper, mud,
  cherry, mangrove, bamboo, crimson and warped wood, their stairs and slabs, leaves and grates, with 352
  recipes. 1.8.9 players see a look-alike. Generated by `tools/gen_newer.py`.
- **Their doors, trapdoors, fences, gates and walls** (64 more blocks), plus the other 1.13+ walls and
  trapdoors; they open by hand and by redstone, and link to their neighbours. Not yet: signs, buttons and
  pressure plates of the new woods, the new non-block items (raw metals, netherite ingots) and world generation.
- **210 new items of 1.13 to 1.21** (ids 1500 and up): raw metals, copper and netherite ingots, dyes,
  sherds, spawn eggs and more. Raw metals and ancient debris smelt, the new recipes craft, netherite gear
  digs, hits and protects harder than diamond, berries and honey can be eaten. A 1.8.9 player holds a
  look-alike with the real name. Not yet: what most other new items do when used.
- **Every block of 1.21.1** now exists: signs, hanging signs, buttons, pressure plates, coloured beds and
  banners, candles, coral, flower pots, lanterns, barrels, smokers, blast furnaces and the rest, 592 blocks
  in all. Buttons and plates power redstone, signs take text, beds are slept in, barrels store, smokers and
  blast furnaces cook twice as fast, candles stack. Not yet: what the other new function blocks do when
  clicked (stonecutter, grindstone, loom, campfire cooking, composter...), and waterlogging.
- **New worlds have 1.21 terrain**: deepslate below y=13 (mixed with stone up to 18) with its ores and
  tuff, copper veins, rare amethyst geodes, cherry groves (one near spawn), and in the Nether ancient
  debris with crimson forests, warped forests and blackstone flats. Netherite is now obtainable in
  survival. A world saved before this keeps its terrain unchanged. This is our own placement, not
  vanilla's: the height stays 0 to 255, and the other 1.13+ biomes and structures are not there.
- **The smithing table** turns diamond gear into netherite, keeping wear and enchantments. A 1.8.9
  player, whose client has no such screen, gets a hopper-shaped one. Armour trims are not there.
- **The project is now Rattlestone** (other projects already use RattleCraft). The binary is
  `target/release/rattlestone`, the save file `rattlestone-state.txt`, the variables `RATTLESTONE_*`.
  A `rattlecraft-state.txt` world is loaded as it is.
- **Fence gates open** when clicked (the server ignored the click, oak ones included).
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
