<div align="center">

<img src="assets/logo.svg" alt="" width="88">

# Roadmap

**From an impressive prototype to a server you can trust.**

</div>

<br>

## Where things stand

Rattlestone runs Minecraft 1.8.9, and 1.9 to 1.12.2 and 1.20.5 to 1.21.1 clients join the same world. An audit of the scoreboard (RC-11) checked each green line against the test behind it: 177 of the 294 claimed features held up. Today 321 of 329 are proven, 2 wait for a real proof and 7 are out of reach for now. The server did not lose anything, the claim got honest.

The next step is still **not more features**. It is making sure that what exists can be built by others, behaves as claimed, and holds up when something goes wrong.

## Versions

| Version | Theme | Minecraft | State |
|:--|:--|:--|:--|
| [**v27**](#v27-foundations) | Foundations | 1.8.9 | **In progress**, 6 of 9 done |
| [**v28**](#v28-true-to-vanilla) | True to vanilla | 1.8.9 | **In progress**, 9 of 16 done |
| [**v29**](#v29-hardened) | Hardened | 1.8.9 | Started, 4 of 8 done |
| [**v30**](#v30-speed) | Speed | 1.8.9 | Started, 4 of 8 done |
| [**v31**](#v31-yours-to-run) | Yours to run | 1.8.9 | Started |
| [**v32**](#v32-release-candidate) | Release candidate | 1.8.9 | Not started |
| [**v33**](#v33-one-server-several-protocols) | One server, several protocols | 1.8.9 | Proposed |
| [**v34**](#v34-minecraft-1122) | Second version | 1.8.9 and 1.12.2 | In place |
| [**v35**](#v35-minecraft-1211) | Modern version | 1.8.9, 1.12.2 and 1.21.1 | Started |

```mermaid
flowchart LR
    A["<b>v27</b><br>Foundations"] --> B["<b>v28</b><br>True to vanilla"]
    A --> C["<b>v29</b><br>Hardened"]
    B --> D["<b>v30</b><br>Speed"]
    C --> D
    D --> E["<b>v31</b><br>Yours to run"]
    E --> F["<b>v32</b><br>Release candidate"]
    F --> G["<b>v33</b><br>Protocol layer"]
    G --> H["<b>v34</b><br>1.12.2"]
    H --> I["<b>v35</b><br>1.21.1"]

    classDef now fill:#FF4F64,stroke:#0E3B43,color:#0E3B43
    classDef next fill:#FFB81C,stroke:#0E3B43,color:#0E3B43
    classDef later fill:#0E3B43,stroke:#0E3B43,color:#FFF6DC
    class A now
    class B,C,D next
    class E,F,G,H,I later
```

There are no dates. A version ends when its finish line is met, and v28 and v29 can move forward side by side.

In the tables below, ✅ is done and tested, 🟡 is partly done, ⬜ is open.

<br>

## v27 Foundations

> **Finish line:** a stranger clones the repository, runs one command to build and one to test, and gets the same result as the maintainer.

| Issue | Work | Priority | State |
|:--|:--|:--:|:--|
| RC-01 | Restore the package manifest | P0 | ✅ |
| RC-02 | Fix the paths the live tests use | P0 | ✅ |
| RC-03 | One command for every suite, on a clean world | P0 | ✅ |
| RC-05 | Choose and add a license | P0 | ✅ Apache-2.0 |
| RC-04 | Build and test every pull request | P1 | ✅ GitHub Actions, on every pull request |
| RC-06 | Finish the rename to RattleCraft | P1 | ✅ |
| RC-07 | Bring back the 525 unit tests, or stop claiming them | P1 | ⬜ |
| RC-08 | Bring the missing proofs into the repository | P1 | ⬜ |
| RC-09 | Make the agent script portable and safer | P2 | 🟡 |

## v28 True to vanilla

> **Finish line:** every green line has a test that a real vanilla 1.8.9 server would also pass.

The scoreboard dropped from 294 to 177 with the RC-11 audit. That is the point: a lower number that is true is worth more. It left 117 lines to prove again.

| Issue | Work | Priority | State |
|:--|:--|:--:|:--|
| RC-10 | Make the test client confirm teleports | P0 | 🟡 done, results per line not posted |
| RC-11 | Check that all 294 green lines are really proven | P0 | ✅ |
| RC-12 | Correct tests that contradict vanilla | P0 | 🟡 |
| RC-13 | Random ticks per chunk section | P0 | ✅ |
| RC-16 | Decide what "1:1" means for world generation | P0 | 🟡 needs a decision |
| RC-21 | Lava damage in the Nether, and burning | P0 | 🟡 burning is done, the Nether case is not proven |
| RC-24 | Natural mob spawning | P0 | ✅ |
| RC-14 | Ice and snow melt from block light | P1 | ✅ |
| RC-15 | Leaves, grass and farmland | P1 | ✅ |
| RC-17 | Overworld structures | P1 | 🟡 found live, not compared |
| RC-18 | Nether fortress and portal travel | P1 | 🟡 |
| RC-19 | Water flow | P1 | ✅ |
| RC-20 | TNT, by hand and by redstone | P1 | ✅ |
| RC-22 | Fall damage | P1 | ✅ |
| RC-23 | Leave currents and slowdown to the client | P1 | ✅ |
| RC-25 | Mob spawners and command blocks | P2 | ⬜ |

## v29 Hardened

> **Finish line:** a hostile client cannot crash the server, gain rights, duplicate items or damage a world.

| Issue | Work | Priority | State |
|:--|:--|:--:|:--|
| RC-30 | Close operator access on a new server | P0 | ✅ |
| RC-31 | Block lookups at negative coordinates | P0 | ✅ |
| RC-32 | Saves that cannot destroy a good save | P0 | ✅ |
| RC-33 | Survive malformed packets | P0 | ✅ |
| RC-34 | Limit what one address can use | P1 | ⬜ |
| RC-35 | Trust the client less when it moves | P1 | ⬜ |
| RC-36 | Rule out item duplication | P1 | ⬜ |
| RC-37 | Write the audit report | P2 | ⬜ |

## v30 Speed

> **Finish line:** 100 moving players for 30 minutes at 20 ticks per second, with 99% of ticks under 50 ms.

Measure first, then change. Arriving in a new area went from 1,340 to 100 ms for 25 chunks, and the first login from 1,555 to 51 ms. With 25 players and 100,000 changed blocks, the median tick went from 25.3 to 4.5 ms, and ticks over 50 ms from 34 of 125 to none of 180 (4 cores). With 100 players standing still it is 11.2 ms, with 1 tick of 174 over 50 ms (8 second run). Moving players are not measured yet, that is RC-45.

| Issue | Work | Priority | State |
|:--|:--|:--:|:--|
| RC-40 | A benchmark anyone can repeat | P0 | ✅ |
| RC-41 | Stop copying every changed block on every tick | P0 | ✅ |
| RC-42 | Store changed blocks by chunk | P0 | ✅ |
| RC-43 | Split the single world lock | P1 | ⬜ |
| RC-44 | First login under 200 ms | P1 | ✅ 51 ms |
| RC-45 | 100 players at 20 ticks per second | P1 | ⬜ |
| RC-46 | Split `main.rt` into modules | P1 | 🟡 rules and bridges are out |
| RC-47 | Connect or remove unused rule functions | P2 | ⬜ |

## v31 Yours to run

> **Finish line:** someone who has run a vanilla server can run this one without reading the source.

| Issue | Work | Priority | State |
|:--|:--|:--:|:--|
| RC-50 | Every vanilla `server.properties` key | P1 | 🟡 |
| RC-51 | Every kind of world seed | P1 | ⬜ |
| RC-52 | Stable plugin API, version 1 | P1 | 🟡 |
| RC-55 | Hosting guide | P1 | ⬜ |
| RC-53 | Plugin variables survive a restart | P2 | ⬜ |
| RC-54 | Example plugins that are tested | P2 | ✅ |

## v32 Release candidate

> **Finish line:** two people play from the first night to the dragon with the official client, and nothing blocks them.

| Issue | Work | Priority | State |
|:--|:--|:--:|:--|
| RC-60 | Play through with the real client | P0 | ⬜ |
| RC-61 | A scoreboard people can read | P1 | ⬜ |
| RC-62 | Downloadable releases | P1 | ⬜ |
| RC-63 | Prepare the Rattle language reports | P2 | ⬜ |
| RC-64 | Plan online mode and newer protocols | P2 | ⬜ |

## v33 One server, several protocols

> **Finish line:** nothing changes for a 1.8.9 player, but the game rules no longer know which protocol a player speaks.

Today packet numbers, block numbers and item formats of protocol 47 are written directly in the game code. This has to change before a second version is possible. The items of v33 to v35 are proposals: they have no issue yet, and RC-64 decides on them.

| Work | Why |
|:--|:--|
| Read the version in the handshake and pick the matching protocol | A wrong client gets a clear message instead of a broken login |
| One module per protocol for reading and writing packets | `src/protocol/v47.rt` first, taken out of `main.rt` |
| Internal names for blocks and items, with a table per version | Block numbers changed completely in Minecraft 1.13 |
| Every live suite runs once per protocol | No version may break another |

## v34 Minecraft 1.12.2

> **Finish line:** a 1.8.9 player and a 1.12.2 player build in the same world.

Protocol 340. It is the closest useful step, because it still uses the old block numbers. Blocks that 1.8.9 does not know are shown as the nearest one it does.

## v35 Minecraft 1.21.1

> **Finish line:** the official 1.21.1 client joins, builds and saves.

Protocol 767. A first version is in: `src/modern.rt` translates at the edge, so the game rules still run in 1.8.9
terms and a 1.21.1 player shares the world with 1.8.9 players. Join, chunks, blocks and their joined states, chat,
entities, chests, furnaces, inventory clicks, signs, scoreboards, titles, boss bars, particles, explosions,
riding, enchanted items, crafting, the enchanting table, the anvil, beacons, villager trading, books, maps and
potions work. The block and item numbers come from
[minecraft-data](https://github.com/PrismarineJS/minecraft-data) (`tools/gen_modern.py`).

Newer content is added version by version. The blocks of 1.9 to 1.12 are in (`src/legacy.rt` gives 1.8.9
players a look-alike), and so is 1.9 combat with the off hand, for modern players. Elytra, shulker boxes, observers, every block and item of 1.13 to 1.21 too (netherite included).
New worlds get deepslate, copper, geodes, cherry groves, ancient debris and the two Nether forests.
Next: what the new function blocks and items do, then mobs, more of the 1.18+ terrain and the world height.

Still to do: a test with the official client, more entity details, and the worlds from -64 to 319 that the
modern game expects.

<br>

## Not now

| | Why |
|:--|:--|
| **Account login, encryption, signed capes** | They need TLS, which the Rattle standard library does not have. Encryption is never switched on without it. |
| **Shield, elytra, grindstone** | They do not exist in 1.8.9. They should leave the scoreboard rather than stay red forever. |

<br>

## How a line turns green

1. Write down what vanilla 1.8.9 does, with numbers.
2. Write a test over the real protocol that a vanilla server would pass.
3. Watch it fail, or show that it already passes.
4. Fix the code and run every suite.
5. Update the scoreboard in the same pull request.

Each item is tracked in the [issues](https://github.com/PrivacyOnion/Rattlestone/issues).
