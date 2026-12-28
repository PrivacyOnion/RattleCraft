# Contributing

Rattlestone is a Minecraft server written only in
[Rattle](https://github.com/rattle-foundation/rattle). Its game rules run in 1.8.9 terms (protocol 47);
1.9 to 1.12.2 and 1.20.5 to 1.21.1 clients are served by translation layers.

## Rules

- A feature is only marked green in `FEATURES.md` when a live protocol test
  proves vanilla-identical behaviour. No fake greens.
- Keep the server dependency-free and fast: measure, don't guess.
- Language problems go to `docs/RATTLE-LANGUAGE-ISSUES.md` first.

## Where things go

| Path | Put here |
|:--|:--|
| `src/rules/` | Vanilla rules as plain functions, without network or shared state |
| `src/bridge/` | Code that applies those rules to the running server |
| `src/main.rt` | Network, tick loop, saving, commands. Prefer the two folders above for new code |
| `tests/` | One Python file per suite, registered in `tests/run_all.py` |
| `plugins/` | Example plugins, each used by a test |
| `docs/history/` | Old notes. Do not update them |

## Before you open a pull request

```sh
cargo-rattle build --release
python3 tests/run_all.py -j 4
```

Name the issue in the title, for example `RC-19: water flow`. Update
`FEATURES.md`, `ROADMAP.md` and `CHANGELOG.md` in the same pull request when
they change.

Not affiliated with Mojang or Microsoft. Minecraft is a trademark of Mojang AB.
