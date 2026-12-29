# Villages and desert terrain

Rattlestone generates its own structures. This version does not ship Minecraft structure files. New worlds use the existing placement grids with a shared village layout. Old worlds keep their previous building and terrain algorithms, including when generating terrain far away from spawn.

## What to look for

With seed 424242 and the default world type, use spectator mode to inspect these sites. Coordinates are in blocks.

| Site | X | Z | Expected features |
| --- | ---: | ---: | --- |
| Plains | -424 | 664 | Timber roofs, a stone tower, a market and crops |
| Desert | 168 | 88 | Sandstone walls, roof parapets, irrigated farmland and a well |
| Desert terrain | 152 | -88 | Varied slopes and sandstone beneath the sand |

Each village has eight plots along a graded road. The seed determines which plots contain the farm, market, workshop, tower, library and three homes. The setback varies by plot. Each door opens onto a path at the elevation of its junction. The square leaves four spawn points clear for villagers. Blocks use the server's legacy state format so the same layout can be sent to multiple client versions.

## Save compatibility

A new world records `GEN villages-v2` in `save/level.txt`. The loader uses the original generator when this marker is absent. Terrain is regenerated from the seed and player edits are applied on top. Changing the generator on a built world can therefore put existing edits inside new buildings or leave them unsupported. Test in a separate folder. Keep the original save and its manifest together.

## Code and checks

- `src/main.rt` calculates terrain, keeps the old village locations where possible and applies structures after caves and lakes.
- `src/bridge/world.rt` selects village plots, shapes foundations, places buildings and grades access paths.
- `src/worldgen.rt` tracks which generator the save uses.
- `tests/test_proof_world.py` checks the terrain received by a client, including entrances, crops, residents and the water in the central well.
- `tests/test_village_generation.py` checks a restart and an unversioned save.

Build the server first. Set `RATTLESTONE_BIN` to the executable if it is outside the default release path or has a Windows extension.

```sh
python tests/test_proof_world.py
python tests/test_village_generation.py
```
