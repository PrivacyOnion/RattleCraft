<div align="center">

<img src="assets/logo.svg" alt="" width="88">

# Roadmap

**From an impressive prototype to a server you can trust.**

</div>

<br>

## Where things stand

RattleCraft v26 covers a remarkable amount of Minecraft. On the scoreboard, 294 of 329 features pass a live test, 28 are waiting for proof and 7 are out of reach for now.

Reading the code closely shows that the next step is **not more features**. It is making sure that what exists can be built by others, behaves as claimed, and holds up when something goes wrong.

```mermaid
flowchart LR
    A["<b>v27</b><br>Foundations"] --> B["<b>v28</b><br>True to vanilla"]
    A --> C["<b>v29</b><br>Hardened"]
    B --> D["<b>v30</b><br>Speed"]
    C --> D
    D --> E["<b>v31</b><br>Yours to run"]
    E --> F["<b>v32</b><br>Release candidate"]

    classDef now fill:#FF4F64,stroke:#0E3B43,color:#0E3B43
    classDef next fill:#FFB81C,stroke:#0E3B43,color:#0E3B43
    classDef later fill:#0E3B43,stroke:#0E3B43,color:#FFF6DC
    class A now
    class B,C next
    class D,E,F later
```

There are no dates. A milestone ends when its finish line is met, and v28 and v29 can move forward side by side.

<br>

## Fix these first

Six findings that matter more than anything else on this page. They come from reading the code at commit `8047c87`, so each one should be reproduced before it is fixed.

| | What happens | Issue |
|:--|:--|:--|
| **Build** | A fresh clone cannot be compiled, because the package manifest is missing | RC-01 |
| **Security** | On a new server, every player is an operator until the first `/op` | RC-30 |
| **Data loss** | A failed save can overwrite a good one | RC-32 |
| **Gameplay** | Only zombies spawn at night, and only near the first player | RC-24 |
| **Gameplay** | Crops near a player grow about 4.5 times too slowly, and not at all further away | RC-13 |
| **Speed** | Every changed block in the Overworld is copied twice per tick | RC-41 |

There is good news too. Several of the 28 unproven features may already work: the test client never confirms teleports, so it probably looks for structures in chunks it never received (RC-10).

<br>

## v27 Foundations

> **Finish line:** a stranger clones the repository, runs one command to build and one to test, and gets the same result as the maintainer.

| Issue | Work | Priority |
|:--|:--|:--:|
| RC-01 | Restore the package manifest | P0 |
| RC-02 | Fix the paths the live tests use | P0 |
| RC-03 | One command for every suite, on a clean world | P0 |
| RC-05 | Choose and add a license | P0 |
| RC-04 | Build and test every pull request | P1 |
| RC-06 | Finish the rename from AURA-Rattle | P1 |
| RC-07 | Bring back the 525 unit tests, or stop claiming them | P1 |
| RC-08 | Bring the missing proofs into the repository | P1 |
| RC-09 | Make the agent script portable and safer | P2 |

## v28 True to vanilla

> **Finish line:** every green line has a test that a real vanilla 1.8.9 server would also pass.

The scoreboard may drop before it rises. That is the point: a lower number that is true is worth more than 93.6%.

| Issue | Work | Priority |
|:--|:--|:--:|
| RC-10 | Make the test client confirm teleports | P0 |
| RC-11 | Check that all 294 green lines are really proven | P0 |
| RC-12 | Correct tests that contradict vanilla | P0 |
| RC-13 | Random ticks per chunk section | P0 |
| RC-16 | Decide what "1:1" means for world generation | P0 |
| RC-21 | Lava damage in the Nether, and burning | P0 |
| RC-24 | Natural mob spawning | P0 |
| RC-14 | Ice and snow melt from block light | P1 |
| RC-15 | Leaves, grass and farmland | P1 |
| RC-17 | Overworld structures | P1 |
| RC-18 | Nether fortress and portal travel | P1 |
| RC-19 | Water flow | P1 |
| RC-20 | TNT, by hand and by redstone | P1 |
| RC-22 | Fall damage | P1 |
| RC-23 | Leave currents and slowdown to the client | P1 |
| RC-25 | Mob spawners and command blocks | P2 |

## v29 Hardened

> **Finish line:** a hostile client cannot crash the server, gain rights, duplicate items or damage a world.

| Issue | Work | Priority |
|:--|:--|:--:|
| RC-30 | Close operator access on a new server | P0 |
| RC-31 | Block lookups at negative coordinates | P0 |
| RC-32 | Saves that cannot destroy a good save | P0 |
| RC-33 | Survive malformed packets | P0 |
| RC-34 | Limit what one address can use | P1 |
| RC-35 | Trust the client less when it moves | P1 |
| RC-36 | Rule out item duplication | P1 |
| RC-37 | Write the audit report | P2 |

## v30 Speed

> **Finish line:** 100 moving players for 30 minutes at 20 ticks per second, with 99% of ticks under 50 ms.

Measure first, then change.

| Issue | Work | Priority |
|:--|:--|:--:|
| RC-40 | A benchmark anyone can repeat | P0 |
| RC-41 | Stop copying every changed block on every tick | P0 |
| RC-42 | Store changed blocks by chunk | P0 |
| RC-43 | Split the single world lock | P1 |
| RC-44 | First login under 200 ms | P1 |
| RC-45 | 100 players at 20 ticks per second | P1 |
| RC-46 | Split `main.rt` into modules | P1 |
| RC-47 | Connect or remove unused rule functions | P2 |

## v31 Yours to run

> **Finish line:** someone who has run a vanilla server can run this one without reading the source.

| Issue | Work | Priority |
|:--|:--|:--:|
| RC-50 | Every vanilla `server.properties` key | P1 |
| RC-51 | Every kind of world seed | P1 |
| RC-52 | Stable plugin API, version 1 | P1 |
| RC-55 | Hosting guide | P1 |
| RC-53 | Plugin variables survive a restart | P2 |
| RC-54 | Example plugins that are tested | P2 |

## v32 Release candidate

> **Finish line:** two people play from the first night to the dragon with the official client, and nothing blocks them.

| Issue | Work | Priority |
|:--|:--|:--:|
| RC-60 | Play through with the real client | P0 |
| RC-61 | A scoreboard people can read | P1 |
| RC-62 | Downloadable releases | P1 |
| RC-63 | Prepare the Rattle language reports | P2 |
| RC-64 | Plan online mode and newer protocols | P2 |

<br>

## Not now

| | Why |
|:--|:--|
| **Account login, encryption, signed capes** | They need TLS, which the Rattle standard library does not have. Encryption is never switched on without it. |
| **Minecraft 1.21.1** | Worth doing, after 1.8.9 is finished. |
| **Shield, elytra, grindstone** | They do not exist in 1.8.9. They should leave the scoreboard rather than stay red forever. |

<br>

## How a line turns green

1. Write down what vanilla 1.8.9 does, with numbers.
2. Write a test over the real protocol that a vanilla server would pass.
3. Watch it fail, or show that it already passes.
4. Fix the code and run every suite.
5. Update the scoreboard in the same pull request.

Full descriptions of every item are in the [issue playbook](agents/CREATE-ISSUES.md#catalogue).
