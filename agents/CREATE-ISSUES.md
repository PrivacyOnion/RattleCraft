<div align="center">

<img src="../assets/logo.svg" alt="" width="88">

# Issue playbook

**Instructions for the agent that fills the RattleCraft tracker.**<br>
52 issues, 6 milestones, 1 script. Safe to run twice.

</div>

<br>

## Your job

Create every issue listed in the [catalogue](#catalogue) on `PrivacyOnion/RattleCraft`, attach each one to its milestone, and link it to its parent issue. Then stop. Do not fix anything in this pass.

## Rules

1. **Nothing twice.** Each issue has an ID such as `RC-10`. If an issue whose title starts with `[RC-10]` exists, open or closed, skip it.
2. **Keep issues #1 to #7.** They are the parent issues. Do not close, rename or rewrite them.
3. **Copy, do not improvise.** Use the title, labels, milestone and text from the catalogue. If something looks wrong, tell the maintainer instead of changing it.
4. **Stay in this repository.** Never open issues on `rattle-foundation/rattle` or anywhere else, even though some issues mention it.
5. **No mentions.** Do not write `@name` in any issue or comment.
6. **Stop on the first error** you do not understand, and report what was created so far.

## Steps

**1. Check access.** You need the GitHub CLI, signed in with write access to the repository.

```sh
gh auth status
gh repo view PrivacyOnion/RattleCraft --json viewerPermission
```

**2. Save the script.** Copy the block in [The script](#the-script) to `/tmp/create_issues.py`.

**3. Preview.** This changes nothing. Show the output to the maintainer and wait for a clear yes.

```sh
python3 /tmp/create_issues.py agents/CREATE-ISSUES.md
```

**4. Create.**

```sh
python3 /tmp/create_issues.py agents/CREATE-ISSUES.md --apply
```

**5. Verify.** Run step 3 again. It must say `0 to create`.

**6. Report** the number of issues created, the number skipped, and a link to the milestones page.

## The script

```python
import json, re, subprocess, sys, time

REPO = "PrivacyOnion/RattleCraft"
MARK = "<!-- rattlecraft-children -->"
LABELS = {
    "P0": ("FF4F64", "Blocks the milestone"),
    "P1": ("FFB81C", "Needed for the milestone"),
    "P2": ("0E3B43", "Worth doing, can wait"),
    "build": ("C5DEF5", "Building, CI and packaging"),
    "tests": ("BFD4F2", "Test suites and harness"),
    "security": ("B60205", "Security"),
    "persistence": ("D4C5F9", "Saving and loading"),
    "protocol": ("C2E0C6", "Minecraft protocol"),
    "refactor": ("E4E669", "Code structure"),
    "needs-decision": ("F9D0C4", "The maintainer must choose"),
    "needs-human": ("F9D0C4", "An agent cannot do this alone"),
    "documentation": ("0075CA", "Documentation"),
    "enhancement": ("A2EEEF", "New feature or request"),
    "bug": ("D73A4A", "Something is not working"),
    "vanilla-1to1": ("0E8A16", "Vanilla parity"),
    "worldgen": ("5319E7", "World generation"),
    "physics": ("1D76DB", "Block and entity physics"),
    "audit": ("B60205", "Code audit"),
    "perf": ("FBCA04", "Performance"),
    "config": ("C5DEF5", "Configuration"),
    "modding": ("D876E3", "Plugins and modding"),
}

def gh(*args, stdin=None):
    r = subprocess.run(["gh", *args], input=stdin, text=True, capture_output=True)
    if r.returncode:
        sys.exit(f"gh {' '.join(args[:3])} failed:\n{r.stderr}")
    return r.stdout

def listing(path):
    pages = json.loads(gh("api", "--paginate", "--slurp", f"repos/{REPO}/{path}"))
    return [item for page in pages for item in page]

def parse(path):
    text = open(path, encoding="utf-8").read().split("\n## Catalogue\n", 1)[1]
    issues, milestone = [], None
    for block in re.split(r"\n(?=#{3,4} )", text):
        head, _, body = block.strip().partition("\n")
        if head.startswith("### "):
            milestone = head[4:].strip()
        elif m := re.match(r"#### (RC-\d+) (.+)", head):
            meta, _, body = body.strip().partition("\n")
            f = re.match(r"`labels: (.+?)` `parent: (.+?)`$", meta)
            if not f:
                sys.exit(f"Bad metadata line under {m[1]}: {meta}")
            labels = [x.strip() for x in f[1].split(",")]
            unknown = set(labels) - set(LABELS)
            if unknown:
                sys.exit(f"Unknown label under {m[1]}: {unknown}")
            parent = None if f[2] == "none" else int(f[2].lstrip("#"))
            issues.append(dict(id=m[1], title=f"[{m[1]}] {m[2]}", labels=labels,
                               parent=parent, milestone=milestone, body=body.strip()))
    ids = [i["id"] for i in issues]
    if len(ids) != len(set(ids)):
        sys.exit("Duplicate ID in the catalogue")
    return issues

def main():
    issues, apply = parse(sys.argv[1]), "--apply" in sys.argv
    found = {}
    for i in listing("issues?state=all&per_page=100"):
        m = re.match(r"\[(RC-\d+)\]", i["title"])
        if m and "pull_request" not in i:
            found[m[1]] = i["number"]
    todo = [i for i in issues if i["id"] not in found]
    for i in todo:
        print(f"{i['milestone']:<24} {i['title']}  ({', '.join(i['labels'])})")
    print(f"\n{len(todo)} to create, {len(issues) - len(todo)} already there")
    if not apply:
        return

    labels = {l["name"] for l in listing("labels?per_page=100")}
    for name, (color, text) in LABELS.items():
        if name not in labels:
            gh("label", "create", name, "-R", REPO, "--color", color, "--description", text)
    milestones = {m["title"] for m in listing("milestones?state=all&per_page=100")}
    for name in dict.fromkeys(i["milestone"] for i in issues):
        if name not in milestones:
            gh("api", f"repos/{REPO}/milestones", "-f", f"title={name}")

    for i in todo:
        body = i["body"]
        if i["parent"]:
            body += f"\n\n---\nPart of #{i['parent']}"
        args = ["issue", "create", "-R", REPO, "--title", i["title"],
                "--milestone", i["milestone"], "--body-file", "-"]
        for label in i["labels"]:
            args += ["--label", label]
        url = gh(*args, stdin=body).strip().splitlines()[-1]
        found[i["id"]] = int(url.rsplit("/", 1)[1])
        print("created", url, flush=True)
        time.sleep(2)

    for parent in sorted({i["parent"] for i in issues if i["parent"]}):
        if any(MARK in (c["body"] or "") for c in listing(f"issues/{parent}/comments?per_page=100")):
            continue
        rows = [f"- [ ] #{found[i['id']]}" for i in issues if i["parent"] == parent]
        gh("issue", "comment", str(parent), "-R", REPO, "--body-file", "-",
           stdin="\n".join([MARK, "Work on this is split into:", "", *rows]))

main()
```

## After the issues exist

This part is for whoever picks one up, human or agent.

1. Take the lowest milestone first, then `P0`, `P1`, `P2`.
2. **Reproduce before you fix.** The catalogue comes from reading the code at commit `8047c87`, not from running it. If a problem does not reproduce, say so in the issue with your evidence and leave it open for the maintainer.
3. One branch and one pull request for each issue. Write `Closes #…` in the description.
4. Show the failing test first, then the fix, then the passing test.
5. Change a line in `FEATURES.md` to green only when the test would also pass against a vanilla 1.8.9 server.
6. Leave `needs-decision` and `needs-human` issues to the maintainer. You may prepare options, not choose.
7. Never enable encryption or account login without TLS.

<br>

## Catalogue

### v27 Foundations

#### RC-01 Restore the package manifest so a fresh clone builds
`labels: build, bug, P0` `parent: none`

**Why.** The repository tracks no package manifest or lock file. `cargo-rattle build --release` has nothing to build from, so nobody outside the original workspace can compile the server or run a test.

**Do**
- Commit the manifest and any lock or proof files the build needs.
- Pin the Rattle version. The language notes were written against `v0.1.0-preview.2`.

**Done when**
- [ ] A fresh clone on a clean Linux x86-64 machine builds with one documented command
- [ ] The README warning about building is removed

#### RC-02 Fix the paths the live tests use to find the server
`labels: tests, bug, P0` `parent: none`

**Why.** The tests moved into `tests/`, but the three v26 matrices still look for the binary next to themselves, in `tests/target/release/aura_rattle`. See `test_v26_live_world.py:27`, `test_v26_live_gameplay.py:30` and `test_v26_live_entities.py:32`. Several other suites use `sys.path.insert(0, ".")`, so they only work when started from inside `tests/`.

**Do**
- Resolve the binary in one shared helper: the `RATTLECRAFT_BIN` variable first, then the repository root.
- Make every suite import its siblings from its own folder.

**Done when**
- [ ] Every suite starts from the repository root and from `tests/`
- [ ] A missing binary gives one clear message

#### RC-03 Run every suite with one command, each on a clean world
`labels: tests, P0` `parent: none`

**Why.** The history in `FEATURES.md` records failures caused by leftover state from an earlier suite. Suites also expect different arguments.

**Do**
- Add `tests/run_all.py`. For each suite: new temporary folder, free port, start the server, run, stop, record.
- Handle the suites that need two phases with a restart between them.
- Retire `test_client.py`, which the changelog already calls obsolete.

**Done when**
- [ ] One command prints a pass or fail line for each suite and exits non-zero on failure
- [ ] Results are also written as JSON
- [ ] Two runs in a row give the same result

#### RC-04 Build and test every pull request automatically
`labels: build, tests, P1` `parent: none`

**Why.** There is no automation, so a regression is only noticed if someone remembers to run the right script.

**Do**
- Add a GitHub Actions workflow that installs the pinned Rattle release, builds, and runs RC-03.
- Upload the JSON results and server logs when a run fails.

**Done when**
- [ ] A pull request that breaks a suite is marked as failing
- [ ] The README shows a real build badge

#### RC-05 Choose and add a license
`labels: documentation, needs-decision, P0` `parent: none`

**Why.** The repository has no license file. Without one, others have no clear permission to use, change or share the code.

**Do**
- The maintainer picks a license. Rattle itself uses Apache-2.0.

**Done when**
- [ ] `LICENSE` exists and the README names it

#### RC-06 Finish the rename from AURA-Rattle to RattleCraft
`labels: refactor, P1` `parent: none`

**Why.** The old name is still in the binary (`aura_rattle`), the startup line, the default server-list text, the save file (`aura-rattle-state.txt`), the docs and the tests.

**Do**
- Rename the binary to `rattlecraft` and update visible text, docs and tests.
- Rename the save file. On start, if only the old file exists, load it and write the new one. Keep the old file untouched.
- Keep the `.aura` plugin extension working.

**Done when**
- [ ] A world saved by v26 opens without loss
- [ ] Searching for `aura` finds only the migration code, plugin files and history

#### RC-07 Bring back the 525 unit tests, or stop claiming them
`labels: tests, documentation, P1` `parent: none`

**Why.** The README and changelog report 525 of 525 unit tests. The published sources contain no unit tests and no way to run any.

**Do**
- Commit the tests and the command that runs them, or remove the claim everywhere.

**Done when**
- [ ] The number in the docs is the number a contributor sees when running the command

#### RC-08 Bring the redstone, inventory and light proofs into this repository
`labels: tests, enhancement, P1` `parent: none`

**Why.** The README says redstone power, inventory conservation and light propagation are formally proven. In `src/`, only four functions carry contracts: `varint_len` (`main.rt:24`) and three small entity helpers (`main.rt:15826` to `15851`). The other proofs appear to live in separate modules that are not published.

**Do**
- Add the proven modules and have the live server call them, so the proof covers code that actually runs.
- Document the command that checks them.

**Done when**
- [ ] `cargo-rattle prove` passes on those modules from a fresh clone
- [ ] The README lists exactly what is proven

#### RC-09 Make the agent script portable and safer
`labels: build, P2` `parent: none`

**Why.** `agents/run_swarm.sh` changes to a folder that exists on one machine only and starts 20 agents with automatic approval of every action.

**Do**
- Find the repository from the script location.
- Remove automatic approval, or run agents in an isolated copy.
- Point their tasks at issues instead of a fixed list.

**Done when**
- [ ] The script runs from any clone and cannot change files outside it

### v28 True to vanilla

#### RC-10 Make the test client confirm teleports like a real client
`labels: tests, vanilla-1to1, P0` `parent: #1`

**Why.** The server sends new chunks only when a movement packet arrives (`main.rt:24067`). A real client answers a teleport with its position, so it gets them. The test client never answers. `scan_at` in `test_v26_live_world.py` clears its chunks, teleports, and probably counts blocks in an empty world. That would explain why the stronghold, dungeon, mineshaft and Nether fortress all report zero.

**Do**
- Reply to every `0x08` packet with the matching position packet.
- Fail loudly when a scan receives no chunks, instead of reporting zero blocks.
- Run the world matrix again before changing any world generation code.

**Done when**
- [ ] No scan can pass or fail on an empty chunk set
- [ ] The new result for each of the 28 orange lines is posted here

#### RC-11 Check that all 294 green lines are really proven
`labels: tests, vanilla-1to1, P0` `parent: none`

**Why.** The project rule is "no fake greens", but several tests are too weak to show vanilla behaviour:
- *Biome plains* passes when the biome ID appears once. Nothing checks terrain or plants.
- *Hopper (transfer, locking)* passes when its window opens. No item moves.
- *Tripwire* passes when the placed block is still there.
- *Pressure plate* passes after a right click, which does nothing in vanilla.
- *Ender Dragon (fight, phases, health bar)* passes when `/summon` spawns one.

**Do**
- Grade the evidence for every green line: **A** behaviour matches vanilla, **B** behaviour partly checked, **C** presence only.
- Move grade C lines back to orange and open a follow-up for each group.

**Done when**
- [ ] Every line has a grade and a test name
- [ ] The scoreboard total is recalculated, even if it drops

#### RC-12 Correct tests that expect something vanilla does not do
`labels: tests, vanilla-1to1, P0` `parent: #2`

**Why.** Some orange lines may be test mistakes rather than server bugs:
- Sugar cane is placed on sand with no water beside it, where vanilla cane cannot stay.
- Ice is expected to melt with no light source. Vanilla ice melts from block light, not daylight.
- Water is expected to freeze without first checking for a cold biome.
- The sapling gets four uses of bone meal. At 45% each and two successes needed, that fails about 39% of the time even in vanilla.
- Cobweb and soul sand slowdown is checked through a walk-speed packet that vanilla does not send for this.

**Do**
- Rewrite each setup so a vanilla 1.8.9 server would pass. Use repeated trials for random events.

**Done when**
- [ ] Each corrected test states the vanilla rule it checks
- [ ] Where possible, the same test is run against a vanilla server and passes

#### RC-13 Tick random blocks per chunk section, as vanilla does
`labels: physics, vanilla-1to1, bug, P0` `parent: #2`

**Why.** `v17_random_tick` (`main.rt:8121`) picks 3 blocks per player inside a 33 × 17 × 33 box. Vanilla picks 3 blocks in every 16 × 16 × 16 section of every active chunk. At the default speed each nearby block is ticked about 4.5 times less often than in vanilla, and anything more than 16 blocks away, or 8 above or below, never grows.

**Do**
- Loop over active chunks and non-empty sections, and pick `randomTickSpeed` blocks in each.
- Do not tick a chunk twice when two players share it.

**Done when**
- [ ] Average wheat growth time matches vanilla within a stated margin
- [ ] Crops grow at the edge of the active area
- [ ] Tick time before and after is posted

#### RC-14 Melt ice and snow from block light, not from daylight
`labels: physics, vanilla-1to1, bug, P1` `parent: #2`

**Why.** `main.rt:8223` to `8236` melts snow and ice during the day in any warm biome. In vanilla a torch melts them and sunlight does not.

**Done when**
- [ ] Ice next to a torch melts, ice in daylight stays
- [ ] Snow layers follow the same rule
- [ ] Freezing and snowfall are tested in a cold biome

#### RC-15 Match vanilla rules for leaves, grass and farmland
`labels: physics, vanilla-1to1, P1` `parent: #2`

**Why.** Leaf decay looks for logs only along three straight lines, not through connected leaves. Grass spreads by time of day rather than light level.

**Done when**
- [ ] Leaves joined to a log by other leaves stay, and disconnected leaves decay
- [ ] Grass and mycelium spread and die by light level
- [ ] Farmland dries, stays wet and turns to dirt under vanilla conditions

#### RC-16 Decide what "1:1" means for world generation
`labels: worldgen, vanilla-1to1, needs-decision, P0` `parent: #1`

**Why.** The terrain uses custom noise, and structures use a custom placement grid (`v25_world_bridge.rt:910`). The same seed therefore gives a different world from vanilla, yet the line is green. This choice changes the size of the whole milestone.

**Options**
- **Same seed, same world.** Port the vanilla generator exactly. Very large.
- **Same rules, different world.** Match biomes, frequencies, structure contents and loot.
- **Declare it out of scope** and mark those lines clearly.

**Done when**
- [ ] The maintainer has chosen and `FEATURES.md` explains it

#### RC-17 Prove the overworld structures
`labels: worldgen, vanilla-1to1, P1` `parent: #1`

**Why.** Villages, temples, witch huts, monuments, dungeons, mineshafts and strongholds are generated but unproven. The current test looks for most of them near a few fixed points instead of where they are placed.

**Do**
- Finish RC-10 and RC-16 first.
- Compute each location from the seed, go there, and check shape, size and loot.
- Prove the desert biome and emerald ore in the same way.

**Done when**
- [ ] Each structure has its own test with a known location
- [ ] Structures that cross chunk borders are complete from every side

#### RC-18 Prove the Nether fortress and portal travel
`labels: worldgen, vanilla-1to1, P1` `parent: #1`

**Why.** Fortress, spawn portal, portal linking and the return from the End all lack live proof. Portal travel is checked only when the player moves, so this depends on RC-10.

**Done when**
- [ ] A round trip through two portals returns to the first one
- [ ] The 80 tick wait applies in survival
- [ ] Leaving the End returns the player to the correct spawn point

#### RC-19 Prove water flow
`labels: physics, vanilla-1to1, P1` `parent: #2`

**Done when**
- [ ] Water reaches 7 blocks on flat ground, one level lower each step
- [ ] It flows towards the nearest drop
- [ ] Two sources create a third
- [ ] Timing is 5 ticks per step

#### RC-20 Prove TNT, lit by hand and by redstone
`labels: physics, vanilla-1to1, P1` `parent: #2`

**Done when**
- [ ] The fuse lasts exactly 80 ticks
- [ ] Obsidian survives and dirt does not
- [ ] TNT set off by another explosion gets the shorter random fuse
- [ ] Redstone lights it the same way

#### RC-21 Fix lava damage in the Nether and add burning
`labels: physics, vanilla-1to1, bug, P0` `parent: #2`

**Why.** `main.rt:8766` checks the player's position against **Overworld** changes in every dimension. When nothing is found outside the Overworld it assumes air. Natural Nether lava therefore does no damage, and lava placed in the Overworld can burn a player standing at the same coordinates in the Nether.

**Done when**
- [ ] Lava hurts in all three dimensions, and only where there is lava
- [ ] Leaving lava keeps the player burning for the vanilla duration, and water puts it out
- [ ] Fire Resistance works

#### RC-22 Prove fall damage
`labels: physics, vanilla-1to1, P1` `parent: #2`

**Done when**
- [ ] Damage matches vanilla for falls of 3, 4, 10 and 23 blocks
- [ ] Water, cobweb, ladder, slime and Feather Falling behave as in vanilla

#### RC-23 Leave water currents and slowdown to the client
`labels: physics, protocol, bug, P1` `parent: #2`

**Why.** The 1.8.9 client moves its own player. The server also pushes players in flowing water, always towards +x whatever the current (`main.rt:8319`), and changes walk speed in cobwebs and on soul sand (`main.rt:8311`). Both work against the real client.

**Done when**
- [ ] The server no longer sends position or speed changes for these cases
- [ ] The movement check accepts normal movement in water, cobweb and soul sand

#### RC-24 Spawn hostile mobs the vanilla way
`labels: vanilla-1to1, bug, P0` `parent: none`

**Why.** Night spawning (`main.rt:9104` to `9141`) runs only when the tick counter is a multiple of 20, then picks the mob with `counter % 4`. That is always 0, so **only zombies appear**. They always appear at the same offset, and only for the first player in the list.

**Do**
- Follow the vanilla cycle: chunks around every player, light level, distance from players, caps, pack sizes.
- Include caves in daytime, plus the Nether and End.

**Done when**
- [ ] Zombies, skeletons, spiders, creepers and endermen all appear over many nights
- [ ] Every player gets spawns
- [ ] Lit areas stay safe, and caps and despawning match vanilla

#### RC-25 Prove mob spawners and command blocks
`labels: vanilla-1to1, P2` `parent: none`

**Done when**
- [ ] A spawner starts within 16 blocks of a player and respects its delay and nearby limit
- [ ] A command block saves, runs from redstone and reports its result
- [ ] The test follows what a vanilla server actually sends

### v29 Hardened

#### RC-30 Close operator access on a new server
`labels: security, bug, P0` `parent: #3`

**Why.** While the operator list is empty, every player has operator level 4 (`main.rt:9891`). The first stranger to join a fresh server owns it.

**Do**
- Give no one operator rights by default.
- Let the owner add the first operator from the console, a file or a command-line option.

**Done when**
- [ ] A new player on a fresh server cannot run any operator command
- [ ] Existing servers keep their operators
- [ ] The README warning is updated

#### RC-31 Fix block lookups at negative coordinates
`labels: bug, audit, P0` `parent: #3`

**Why.** Many places turn a position into a block with `as i32`, which rounds towards zero. At x = -0.5 the server checks block 0 instead of block -1. Portals (`main.rt:24032`), lava (`8766`) and chunk streaming (`24068`) are affected. A simple search finds 33 lines to review.

**Do**
- Add one helper that rounds down, use it everywhere, and give it a contract.

**Done when**
- [ ] Portal, lava, pickup and chunk tests pass in all four quadrants
- [ ] No direct conversion of a player or mob position remains

#### RC-32 Never replace a good save with a broken one
`labels: persistence, bug, P0` `parent: #3`

**Why.** `save_state` (`main.rt:5960`) ignores errors when writing the temporary file, then renames it over the real save. On a full disk that can destroy the world. The unsaved flag is also cleared before the write succeeds.

**Do**
- Write, flush, check, then rename. Keep the previous save as a backup.
- Keep the unsaved flag set until the save has succeeded.
- Save on a normal stop.

**Done when**
- [ ] A full disk or a kill at any moment leaves a loadable save
- [ ] A failed save is logged and tried again
- [ ] A damaged save falls back to the backup with a clear message

#### RC-33 Survive malformed packets
`labels: security, tests, protocol, P0` `parent: #3`

**Why.** A panic in Rattle stops the whole process, so one bad packet that reaches a panic takes every player offline.

**Do**
- Fuzz handshake, login and every play packet: cut short, too long, wrong lengths, bad compression, deep NBT, invalid numbers.
- Turn every crash into a permanent test.

**Done when**
- [ ] One million mutated packets with a fixed seed cause no crash
- [ ] Another player stays connected throughout

#### RC-34 Limit what one address can use
`labels: security, P1` `parent: #3`

**Why.** Each connection gets its own thread (`main.rt:27283`) and can wait 30 seconds before saying anything. There is no visible limit on connections, and a packet may ask for 2 MB before login.

**Done when**
- [ ] There are limits on total connections, connections per address, and packets per second
- [ ] Packets before login have a small size limit and a short timeout
- [ ] 1,000 idle connections do not stop a real player from joining

#### RC-35 Make the movement check trust the client less
`labels: security, audit, P1` `parent: #3`

**Why.** `movement_anticheat_step` (`v25_entities_bridge.rt:1676`) allows 10 blocks sideways in every packet, does not limit packets, and does not limit upward movement. The flight check is skipped whenever the client claims to be on the ground.

**Done when**
- [ ] The server works out for itself whether the player stands on something
- [ ] Distance is limited per tick, not per packet
- [ ] Speed, flight, no-fall and phasing clients are caught by tests
- [ ] Sprint-jumping, ice, boats, knockback, pearls and 300 ms of delay cause no false alarms

#### RC-36 Rule out item duplication
`labels: security, audit, P1` `parent: #3`

**Do**
- Count every item before and after random sequences of clicks, drops, deaths, disconnects and saves.
- Include two players in the same chest, hoppers, and closing a window mid-click.

**Done when**
- [ ] 100,000 random sequences conserve every item
- [ ] Each duplication found has its own test

#### RC-37 Write the audit report
`labels: audit, documentation, P2` `parent: #3`

**Done when**
- [ ] `docs/AUDIT.md` lists each finding with file, line, severity and status
- [ ] Overflow, unchecked indexing and lock order are covered

### v30 Speed

#### RC-40 Add a benchmark anyone can repeat
`labels: perf, tests, P0` `parent: #4`

**Why.** Published numbers come from a shared VM and cannot be reproduced. Finish this before any optimisation.

**Do**
- Measure tick time (median, 99th percentile, worst), memory, login, chunk sending and bandwidth.
- Run with 1, 25, 50 and 100 players, on a new world and on one with 100,000 changed blocks.

**Done when**
- [ ] One command produces a report with hardware and commit
- [ ] The v26 baseline is committed

#### RC-41 Stop copying every changed block on every tick
`labels: perf, P0` `parent: #4`

**Why.** The tick loop clones the full map of changed Overworld blocks twice (`main.rt:8714` and `8786`) while holding the world lock. The more players build, the slower every tick becomes.

**Done when**
- [ ] Neither copy remains
- [ ] Tick time does not grow with the number of changed blocks far from players

#### RC-42 Store changed blocks by chunk
`labels: perf, persistence, P0` `parent: #4`

**Why.** Building one chunk loops over every changed block in the dimension (`main.rt:1891`, and again for light at `1649`).

**Done when**
- [ ] Building a chunk reads only that chunk and its neighbours
- [ ] Old saves load unchanged
- [ ] Before and after numbers with 100,000 changes are posted

#### RC-43 Split the single world lock
`labels: perf, refactor, P1` `parent: #4`

**Why.** One lock protects everything: players, blocks, mobs, chests, permissions. `main.rt` takes it in 391 places, so players wait for each other.

**Do**
- Measure waiting time first.
- Separate world, entities, players and administration, with a written lock order.

**Done when**
- [ ] Waiting time drops in the 100 player benchmark
- [ ] No deadlock in a one hour stress run

#### RC-44 Make the first login fast
`labels: perf, P1` `parent: #4`

**Why.** The first login takes about 1.6 seconds, against 9.4 ms once chunks are cached.

**Done when**
- [ ] The spawn area is prepared at start, in the background
- [ ] First login takes under 200 ms on the reference machine
- [ ] Generating chunks never delays the tick loop

#### RC-45 Hold 20 ticks per second with 100 players
`labels: perf, tests, P1` `parent: #4`

**Done when**
- [ ] 100 moving players for 30 minutes, 99th percentile tick under 50 ms
- [ ] No errors or disconnects, and memory stays level

#### RC-46 Split main.rt into modules
`labels: refactor, P1` `parent: none`

**Why.** `main.rt` has 32,772 lines and includes old integration notes and pasted modules. Reviews and parallel work are difficult.

**Do**
- Move code without changing behaviour: network, world, tick, entities, inventory, commands, saving, plugins.
- One module for each pull request.

**Done when**
- [ ] No file is longer than 4,000 lines
- [ ] All suites pass after every step

#### RC-47 Connect or remove unused rule functions
`labels: refactor, vanilla-1to1, P2` `parent: none`

**Why.** 487 of the 644 public functions in the v24 and v25 modules are never named outside their own file. Some are internal helpers. Others are vanilla rules that the live server does not use, while `main.rt` runs its own version.

**Done when**
- [ ] Each one is connected, made private or deleted
- [ ] Every rule has a single implementation

### v31 Yours to run

#### RC-50 Support every vanilla server.properties key
`labels: config, enhancement, P1` `parent: #6`

**Why.** The server reads 12 keys and silently ignores the rest. Some defaults differ from vanilla: port 25566, creative mode for new players, view distance 2.

**Do**
- Write a table of every 1.8.9 key: vanilla default, our default, status, test.
- Create the file on first start. Warn about unknown keys and bad values.
- Check the 1.8.9 name of the resource pack hash key.

**Done when**
- [ ] Every key works or is listed as unsupported with a reason
- [ ] Defaults match vanilla, or the difference is documented

#### RC-51 Accept every kind of world seed
`labels: config, bug, P1` `parent: #6`

**Why.** `level-seed` is read as a positive whole number (`main.rt:27074`). Negative numbers and words are silently ignored and the default seed is used.

**Done when**
- [ ] Negative numbers work
- [ ] Words are converted as vanilla does
- [ ] An empty value gives a random seed that is saved with the world

#### RC-52 Define a stable plugin API, version 1
`labels: modding, enhancement, P1` `parent: #5`

**Do**
- Let a plugin state the API version it needs, and refuse unknown versions clearly.
- Write down every event, condition and action, and which are guaranteed to stay.
- Reload a plugin fully or not at all.

**Done when**
- [ ] v26 plugins still load
- [ ] Each event and action has a test
- [ ] A broken edit keeps the previous version running

#### RC-53 Keep plugin variables after a restart
`labels: modding, persistence, P2` `parent: #5`

**Why.** Plugin variables survive a reload but not a restart, so economy or progress plugins lose their data.

**Done when**
- [ ] Global and per-player variables survive a restart and a crash
- [ ] Size limits apply on disk too

#### RC-54 Ship example plugins that are tested
`labels: modding, documentation, P2` `parent: #5`

**Why.** The changelog points to `plugins/examples/`, which is not in the repository.

**Done when**
- [ ] Five examples exist: welcome, kits, homes, protected spawn, simple economy
- [ ] Automated tests load and use each one
- [ ] `docs/PLUGINS.md` starts with a plugin you can write in five minutes

#### RC-55 Write a hosting guide
`labels: documentation, P1` `parent: #6`

**Done when**
- [ ] It covers installing, first operator, whitelist, private access through a VPN, backup, restore and upgrade
- [ ] A service file and a container recipe are included and tested

### v32 Release candidate

#### RC-60 Play through the game with the real client
`labels: vanilla-1to1, needs-human, P0` `parent: none`

**Why.** Every test so far uses a simulated client. Only the real one shows rendering, sound, animation and feel.

**Do**
- Follow a written checklist with two people on the official 1.8.9 client: first night, mining, farming, Nether, enchanting, brewing, End, dragon, restart.

**Done when**
- [ ] `docs/PLAYTEST.md` holds the checklist, results and screenshots
- [ ] Every problem has its own issue, and no `P0` remains

#### RC-61 Make the scoreboard readable
`labels: documentation, P1` `parent: none`

**Why.** `FEATURES.md` is over 200 KB, with a column pair for almost every past version. Current status is hard to find.

**Do**
- Keep the data in one file with: feature, status, evidence grade, test, note.
- Generate a short `FEATURES.md` from it and move the history to `docs/`.

**Done when**
- [ ] The page opens on the current totals and what is missing
- [ ] Automation fails when the page and the data disagree

#### RC-62 Publish downloadable releases
`labels: build, P1` `parent: none`

**Done when**
- [ ] Each tag produces a Linux binary, checksums and release notes
- [ ] The README installs the server without a compiler

#### RC-63 Prepare the Rattle language reports for review
`labels: documentation, needs-human, P2` `parent: none`

**Why.** `docs/RATTLE-LANGUAGE-ISSUES.md` holds 21 reports for the Rattle project. The file says not to post them without review.

**Do**
- Retest each one on the current Rattle release and reduce it to a small example.
- Leave posting to the maintainer.

**Done when**
- [ ] Each report is marked as still present, fixed or withdrawn

#### RC-64 Write the plan for online mode and newer protocols
`labels: documentation, protocol, needs-decision, P2` `parent: #7`

**Why.** Account login needs TLS, which the Rattle standard library does not have. Protocol 1.21.1 changes much of the network layer. Neither should start by accident.

**Done when**
- [ ] A design note lists the options, cost and risks of each
- [ ] The maintainer has decided whether they belong after v32
