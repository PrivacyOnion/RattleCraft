# AURA-Rattle v26

Serveur Minecraft 1.8.9 (protocole 47, offline-mode) écrit en
[Rattle Foundation](https://github.com/rattle-foundation/rattle) uniquement,
architecture modulaire (`src/main.rt` + `src/v24_*.rt` + `src/v25_*_bridge.rt`, **49 638 lignes**, **1 773 fonctions**), zéro dépendance.
Couverture stricte honnête : **93,6 %** sur 329 lignes vanilla (**294 ✅, 28 🟡, 7 ❌** —
**95,7 %** sur les 322 fonctionnalités réalisables 1.8.9 offline, **5/5 plugins ✅**, voir `FEATURES-RATTLE.md`).
Binaire release **3,5 Mo** (compile en ~12,80 s).

## Nouveautés v26
- **Raccordement live complet** des ponts `v24_*.rt` / `v25_*_bridge.rt` sur `src/main.rt` (0 `.unwrap()`/`.expect()`/`panic!()` ajoutés) :
  - Chunks **hauteur 256** (`65 536` cellules, sections `4..=16`), clamps `y < 256`, `structure_overrides_for_chunk`, éclairage hybride 256, `view-distance` au login/`send_dimension`/streaming (`7×7` vérifié live).
  - **Ender Dragon & Wither live** (phases, cristaux, 12 000 XP, portail de sortie, œuf `122`, crédits `0x2B` raison 4 ; invocation en T, 220t invulnérabilité, explosion puissance 7, étoile du Nether `399`), **Elder Guardian** `0x2B` raison 10 + Fatigue minière III.
  - **Physique, Redstone & Météo live** : `explode_with_power` raycast 16×16×16 + `0x27` Explosion (y compris routage `MECH_EV_EXPLODE` TNT), chute 1:1, noyade `0x1C` index 1, `0x25` animation de casse, foudre `0x2C` + transformations mobs, accumulation neige, phase de lune, note block `0x24`, lampe redstone 4t (`0x23` corrigé), chaudron/gâteau/éponge BFS 65/panneau `0x12→0x33`.
  - **Gameplay, Inventaire & Combat live** : équipement `0x04` (`0x09`/`0x0E`/`0x10`), stats/succès `0x37` (`0x16` action 1), carte `395→358` + `0x34`, flotteur pêche `0x0E` type 90 + loot + orbes XP `0x11`, lit `0x0A`, lait créatif+survie, pomme de Notch `322:1` corrigée, étiquette `421` (`0x1C`), laisse `420` (`0x1B`), cisailles `359`, enclume cap 39/`>=40`, craft dynamique `craft_with_nbt_live`.
  - **Commandes, Entités, Anti-triche & Plugins live** : `/blockdata` & `/entitydata` SNBT brut, `/commandblock` ordre clé corrigé, `/particle` 42 IDs camelCase, `/playsound` `minVolume`, `/debug stop` fichier `profile-results-*.txt`, `/replaceitem`, `/stats`, `/ignore`, `/aide`, `/donner`, `/vehicle minecart` + `0x0E` unique + wagonnet coffre 27 / hopper 5 / four +3600 fuel, `/summon Ozelot`/`EntityHorse`, village bébé corrigé (`d.count` pains fusionnés → `test_v19_light` **20/20**), anti-triche Survie/Aventure (vol Créatif/Spectateur autorisé), hot-reload plugins par `mtime`, `world_tick` 20 TPS compensé, gravité œuf de dragon `122`, MOTD/bannière `AURA-Rattle v26`.
- **Matrices de preuves live TCP protocole 47** : `test_v26_live_gameplay.py` **75/75**, `test_v26_live_entities.py` **96/97** (91/92 vanilla + 5/5 plugins ; 97/97 sur run précédent), `test_v26_live_world.py` **73/100**.
- **Régressions à 100 % PASS (16 suites)** : `1to1_world` 19/19, `1to1_gameplay` 18/18, `1to1_entities` 20/20, `v2` 17/17, `v4` 17/17, `v5` 31/31, `v8` 17/17, `v9` 10/10, `v11` 11/11, `v13e` 24/24, `v19_light` 20/20, `v20_portal` 17/17, `v20_anvil` 8/8, `v21` 19/19, `v22` 18/18, `v23` 29/29.
- **Mesures v26** : RSS boot **1 956 Ko** / après bench **12 784 Ko**, ping médiane **0,024 ms**, login+25 chunks froid **1 615,0 ms** / chaud **9,4 ms**, stress 50 statut **17,4 ms** (0 erreur).

## Nouveautés v25
- **3 modules de ponts live v25** (`src/v25_world_bridge.rt` 2 489 l. / 83 unit PASS, `src/v25_gameplay_bridge.rt` 2 436 l. / 79 unit PASS, `src/v25_entities_bridge.rt` 2 158 l. / 56 unit PASS) — **525/525 tests unitaires Rattle PASS** (v24 + v25).
- **Anvil 256 complet (`Y=0..15`)** : export/import sans troncature `y >= 128`, vérifié live (`y=200` écrit en section `Y=12` dans `r.0.0.mca`, `0 blocs y>=128 perdus`).
- **Correctifs live** : course table d'enchantement (`test_v4.py` **17/17 PASS** !), Jukebox `0x28` effet `1005` + son `record.*`, `MC|Beacon` pyramide 1..4 + ciel dégagé + paiement, `MC|BEdit`/`MC|BSign` (`386 -> 387` NBT), `/locate desert_well` (`801 65 -1446`), `/blockdata` & `/entitydata` SNBT réels (`Entitydata: 2 cible(s) mise(s) a jour`), Combat Event `0x42` + Hardcore→Spectateur, **sidecar TLS optionnel loopback `auth-proxy=`** (OFF par défaut, `MOCK_AUTH_PROXY_OK`).
- **Suites live v25** : `test_1to1_world_full.py` **19/19**, `test_1to1_gameplay_full.py` **18/18**, `test_1to1_entities_full.py` **20/20**.
- **Régressions état vierge** : `v2` 17/17, `v4` 17/17, `v5` 31/31, `v8` 17/17, `v9` 10/10, `v11` 11/11, `v13e` 24/24, `v20_portal` 17/17, `v20_anvil --selftest` 8/8, `v21` 19/19, `v22` 18/18, `v23` 34/34. (`v13` 19/21 : test dispenser legacy clique fenêtre `1` au lieu de la vraie fenêtre dispenser `12`.)
- **Mesures v25** : RSS **2 132 Ko** boot / **2 132 Ko** après bench, ping médiane **0,116 ms**, login+25 chunks froid **1 841,0 ms** / chaud **12,7 ms**, stress 50 statut **61,5 ms** 0 erreur.

## Nouveautés v23-v24
- **Persistance v23 complète** : snapshot `src/main-v23.rt.bak` sauvegardé (`test_v23.py` 29/29 + 5/5 = 34/34 PASS : inventaire, NBT multi-enchants, XP, spawnpoint, dimension Nether restaurés après redémarrage).
- **3 modules Rattle 1:1 purs** (307/307 tests unitaires Rattle PASS, 0 `.unwrap()`/`.expect()`/`panic!()`):
  - `src/v24_world.rt` (3 260 l., 92/92 unit PASS) : biomes 0..39+mutés, terrain 256, 6 essences d'arbres, structures complètes 1.8.9 (incl. Puits du désert), éclairage 256 occlusion murale, Nether/End/DragonAI, physique/fluides/raycast explosions/redstone/slime/burnout/daylight/tables blocs 0..197, météo/foudre/lune.
  - `src/v24_gameplay.rt` (3 756 l., 102/102 unit PASS) : nourritures/NBT/livres/cartes/disques, tous conteneurs & Click Window modes 0..6, craft dynamique (réparation +5%, teinture cuir, 38 motifs bannières, clonage livre/carte, feux d'artifice), four/éponge mouillée/4 props, 25 enchantements 1.8.9 & enclume complète, potions 16 bits 14 lignées & balise, combat crits/blocage épée/arc/pêche/survie/XP/lit/stats.
  - `src/v24_entities_proto.rt` (2 772 l., 113/113 unit PASS) : 32 mobs/IA/caps/despawn/slime chunk exact/WitherAI, 6 professions/11 carrières villageois/réputation/siège/cure, bateaux/wagonnets 0..6, registres noms & sélecteurs complets, SNBT merge, Tab-complete, `0x15` settings/`0x19` RP/`0x38` actions 0..4/`§` JSON/OP lock/anti-cheat, catalogue sons/42 particules, Anvil 256, Keepalive RTT, UUID offline MD5 exact, TpsTracker, PluginWatchEntry mtime.
- **Câblage live v24** : double coffre 54 slots, dispenser/dropper 9 slots, hopper 5 slots, four 4 `0x31`, alambic prop 0 + fix slot `373|374`, 14 lignées potions, éponge mouillée au four, `/give` noms vanilla (`minecraft:diamond`), `/gamemode` `0x38` action 1, `/tps`, `KeepaliveTracker` RTT `0x38` action 2, `0x15->0x1C` skin parts, `view-distance`, `max-players=1` enforcement, crits `1.5×` + `0x0B` anim 4, blocage épée `-50%`, invulnérabilité 10t, usure armure, `dynamic_craft_match`, `placement_meta_1to1`, `daylight_sensor_power`, `MC|BEdit`/`MC|BSign`/`MC|Beacon`, UUID offline MD5 RFC1321.
- **Tests suites 1:1 & régressions** : `test_1to1_world` 13/13, `test_1to1_gameplay` 12/12, `test_1to1_entities_proto` 12/12, `v2` 17/17, `v5` 31/31, `v8` 17/17, `v9` 10/10, `v11` 11/11, `v13` 21/21, `v13e` 24/24, `v20_portal` 17/17, `v20_anvil --selftest` 8/8, `v21` 19/19, `v22` 18/18, `v23` 34/34. Partiels transparents : `v3` 18/23, `v4` 16/17, `v16` 5/7, `v18` 13/15, `v19_light` 19/20, `v19_crops` 10/12, `v19_physics` 15/19, `v17` 9/15, `v15` 6/10+2/4.
- **Mesures** : RSS **2 160 Ko** boot / **2 160 Ko** après bench, ping statut médiane **0,085 ms**, login+25 chunks froid **1 729,2 ms** / chaud **10,5 ms**, stress 50 statut **16,1 ms** 0 erreur, TPS mesuré **19,74**.

## Nouveautes v21-v22
- Commandes branchees : /execute detect, /spreadplayers
  applique, /trigger + scoreboard players enable,
  /defaultgamemode persiste, /debug start|stop, /publish,
  /blockdata, /entitydata, /testforblock(s) noms/relatifs/
  masked/limite 32768.
- Login : nouveaux joueurs au defaultgamemode ; joueurs
  connus restaures position Overworld/vie/faim/gamemode,
  chunks autour d'eux, hors-ligne conserves a la sauvegarde.
- Modes vanilla : setblock replace/destroy/keep, fill
  replace filtre/destroy/keep/hollow/outline, clone
  replace/masked/filtered + normal/force/move, limites
  32768 ; achievement give/take cible, title cible/times/
  clear/reset, tellraw cible, particle noms, playsound
  cible/volume/pitch.
- Tests instances fraiches : v21 19/19, v22 18/18,
  v2 17/17, v5 31/31, v8 17/17, v13 21/21, entites 24/24,
  portail 17/17, auth 35/35, Anvil 8/8 ; v4 16/17 x2
  (enchantement intermittent historique).
- Mesures load ~0,5 : RSS 1,9 Mo boot / 12,2 Mo apres
  logins+stress, statut+ping mediane 1,5 ms, login+25
  chunks froid 1,54 s / chaud mediane 10,0 ms, stress 50
  statut 13 ms 0 erreur.
- Couverture stricte inchangee 49,4 % (5/315/8) : fidelite
  interne des lignes deja jaunes, aucun score gonfle.

## Nouveautes v20
- Portails : liaison dynamique recherche rayon 128, creation
  cadre obsidienne 4x5 a <=16 blocs, charge 80 ticks survie,
  retour sur portail d'origine, meta axe X corrige.
- Nether : grottes bruit 3D dans le solide, puits du desert
  code (1/1000 chunk, non observe), boussole/horloge
  dereglees Nether/End, spawn monde persistant /setworldspawn.
- Anvil partiel : /export-anvil et /import-anvil, level.dat
  version 19133, regions .mca zlib, playerdata ; hauteur 128,
  inventaires joueurs vides a l'export.
- End : portail de sortie apres dragon, generique de fin
  Change Game State raison 4, credits vus persistes,
  dragon_defeated persiste.
- Handshake : rejet login propre hors protocole 47 (statut
  multi-version conserve), pseudo vanilla 3-16 [A-Za-z0-9_],
  UUID offline MD5 vanilla.
- Tests : portail 17/17, auth hors-ligne 35/35, Anvil
  selftest 8/8 + export valide 32 chunks.

## Nouveautes v19
- Lumiere : halo 15 exact, opacites corrigees (lave opaque,
  glace compacte opaque, transparents manquants), skylight
  envoye Overworld seulement, requetes ponctuelles sky/block.
- Cultures : probabilites exactes conditionnelles au random
  tick (croissance 1/(floor(25/f)+1), verrue 1/10, tiges,
  canne/cactus age, farmland 9x9), plantation items >255,
  poudre d'os, drops cultures/Fortune, durete cultures 0.
- Effets joueur serveur 1..23 tickes : poison/wither/regen/
  faim/force/faiblesse/resistance/anti-feu/respiration/
  absorption/health boost, lait, pomme doree, potions,
  /effect <cible> <nom|clear>.
- NBT slot general : parseur recursif borne, display.Name/Lore
  conserve creatif->curseur, enchants multiples,
  StoredEnchantments livre 403, persistance coffres slot.3.
- Portes bois/fer : pose 2 moities items 324/427-431/330,
  toggle main bois, fer redstone seulement, casse 2 moities,
  drop item porte. Village : portes valides skylight, volonte
  pain/carotte/pdt, reproduction pop<35% portes, golem
  >=10 villageois + >=21 portes cap pop/10.
- Falling blocks : entites type70 gravite/drag, atterrissage,
  enclume degats/usure/casse sur torche, persistance.
  Items : velocite, pickup-delay 10/40, Collect 0x0D, fusion
  piles, despawn 6000, brulure lave, aspiration hopper,
  inventaire plein sans destruction, /give cible drop au sol.
- Tests faux clients instances fraiches : physique 21/21,
  cultures/effets/NBT 12/12, lumiere/portes/village 20/20.
  Regressions etat vierge : v2 17/17, v4 16/17, v5 31/31, v8 17/17, v9 10/10, v11 11/11, v13 21/21, entites 24/24, v15 10/10, v16 7/7 config, v17 14/15, v18 14/15, physique 21/21 puis 19/21 sous charge swarm. Mesures : RSS 1,9 Mo boot / 12,1 Mo apres login+stress, ping statut mediane 0,092 ms, stress 50 statut 18 ms 0 erreur, login+25 chunks 1,54 s VM partagee.

## Nouveautes v17-v18
- Random tick randomTickSpeed : canne/cactus/verrues/tiges, fonte,
  gel, herbe/mycellium, terre labouree, feuilles, neige deposee.
- Environnement : suffocation, cactus, sable des ames/toile,
  courant/flottabilite, particules lucioles/braises, sons ambiance.
- Q/Ctrl+Q, drop mort, respawn Client Status, PvP, ender chest
  persiste, enclume reelle, lait/pomme doree, peche + Chance de la
  mer, sprint/faim, aventure/spectateur/hardcore, houe.
- Spawners actifs, equipement mobs 0x04, beacon pyramide/effet,
  villageois bebe/golem/siege, wagonnets variantes, banniere,
  tripwire, monument oceanique, level-type FLAT/AMPLIFIED,
  chat couleurs section, resource pack 0x48, horloge/boussole, /moon.
- Tests etat vierge : v17 15/15, v18 15/15, v2 17/17, v3 23/23,
  v4 15/17 (four timing + enchantement, flakys connus), v5 31/31,
  v8 17/17, v9 10/10, v11 11/11, v13 21/21, entites 24/24,
  v15 setup 10/10 + verify 4/4, v16 7/7.


## Nouveautés v15-v16
- Interactions entités branchées Use Entity : tonte/teinture mouton,
  traite vache/mooshroom (seau->lait, bol->ragout), apprivoisement
  loup/ocelot, soin/assis, selle cochon, cure zombie villageois si
  faiblesse, nourrissage reproduction avec consommation.
- Commerce par entité : profession/carrière/niveau/offres/usages
  propres à chaque villageois, exécution atomique 2 entrées, nitwit
  sans commerce, restock/déblocage au premier usage.
- Persistance M2/VILL : variant/hp/flags/age/owner par nom/aux +
  villageois seed/usages rechargés au boot sans doublon population ;
  WORLDGEN 2 (Zoom exact = terrain régénéré différent, edits gardés).
- Cache payload chunks borné 64 entrées, versions par chunk + voisins
  (halo lumière), invalidation pose/casse/MechSim/redstone legacy.
- Zoom/FuzzyZoom GenLayer vanilla exacts : bords choice2, diagonale
  modeOrRandom/choice4, reseed cellule parente, ordre des tirages.
  Spawn mesuré y=64, biomes 25 chunks : marais 50,5 %, océan 26,4 %,
  plage 10,1 %, rivière 7,8 %.
- v16 : server.properties (port/motd/max-players/level-seed),
  favicon server-icon.png, /title actionbar, /inventaire, jukebox.
- Tests état vierge : v15 setup 10/10 + verify restart 4/4, v16 7/7,
  v2 17/17, v3 23/23, v4 16/17 (enchantement intermittent),
  v5 31/31, v8 17/17, v9 10/10, v11 11/11, v13 21/21, entités 24/24.

## Nouveautés v13-v14
- Biome GenLayer branché via shim, cache partagé par chunk.
- EntStore IA : ombre 100 ticks comparée, puis autorité 29 kinds
  (dragon/wither/cheval hors store), drops/XP sans double loot.
- MechSim redstone/fluides branché : timing, quasi-connectivité,
  slope-seeking, piston 12, hopper, dispenser, note blocks, TNT.
- Fix v14 : /kill @e en autorité émet Destroy + loot.
- Tests état vierge : v13 21/21 + entités 24/24, v11 11/11,
  v2 17/17, v3 23/23, v5 31/31, v8 17/17, v9 10/10, v4 16/17.

## Nouveautés v11-v12
- Modules w18 genlayer, w19 entities, w20 mechanics, w21 protocol collés (v11-parts/).
- Branché : drops/XP/HP 32 kinds, minage formule vanilla + efficiency, grottes worms, gamerules validées, worldborder 0x44 corrigé, summon 32 kinds, melee par difficulté.
- Non branché alors : biome GenLayer, IA EntStore, MechSim (branchés en v13), auth online-mode (off).
- Tests état vierge : v11 11/11, v2 17/17, v3 23/23, v4 17/17, v5 31/31, v8 17/17, v9 10/10.

## Nouveautés v9-v10
- Table recettes w13 : 366 recettes 1.8.9 shaped/shapeless/meta/wildcard intégrée.
- Plugins home/économie : /sethome /home (cooldown), /balance /pay sans duplication.
- Correctifs plugins : pvar écrivait dans vars ; cooldown parsé mais jamais appliqué.
- Portail Nether au briquet (cadre 4x5), eau évaporée dans le Nether, lit explosif Nether/End.
- Tests : v9 10/10, v2 17/17, v4 17/17, v5 31/31 (v3/v8 partiels sur état pollué, voir FEATURES).

## Nouveautés v8

- Modules v5-parts intégrés : boss-vehicles (Wither/Dragon phases,
  cristaux-entités, barres de boss, cheval montable/selle, rails
  motorisé/détecteur/activateur, wagonnet physique segment),
  admin (scoreboard objectifs multiples, équipes, OP niveaux,
  ban/whitelist au login, sélecteurs @p/@a/@e/@r/@s + arguments,
  command blocks redstone + MC|AdvCdm), worldgen-loot (biomes
  temp/humidité, grottes 3D, ravins, filons, 6 essences d'arbres,
  loot tables mobs/coffres, recettes familles couleurs meta,
  lumière halo inter-chunks)
- Plugins fusionnés w17-A+B : fichiers `plugins/*.aura` et legacy
  `*.txt`, sandbox capacités/budget/circuit-breaker, hot-reload
  mtime (`/plugins reload`), variables par joueur `pvar`,
  `cooldown`, hooks join/quit/chat/commande/casse/pose/tick,
  annulation chat/casse/pose, `/perm add|remove|list`. Exemples
  actifs : bienvenue.txt, kit.aura (/kit, /balance, /spawn) ;
  exemples complets dans `plugins/examples/` (non chargés).
  Doc : PLUGINS.md
- Tests faux clients : v8 17/17, v2 17/17, v3 23/23, v4 17/17,
  v5 31/31. Ping statut médiane 0,12 ms, stress 50 statut 17 ms
  0 erreur, RSS ~5,9 Mo après tests. Client 1.8.9 offline
  uniquement, non testé client graphique, accès distant non vérifié.

Objectif : fidélité vanilla maximale mesurable, sans survendre —
voir `FEATURES-RATTLE.md` pour la checklist stricte 1:1 (✅ = identique
vanilla vérifié, 🟡 = simplifié avec écart noté, ❌ = absent).

## Fonctionnalités v4 (en plus de la v3)

- **Craft motifs 2x2/3x3** (miroir, recettes principales outils/armures/
  redstone), clics gauche/droit vanilla, **four 200 ticks exact**
  (combustibles/XP vanilla), durabilité/dégâts/armures, dureté et
  temps de minage par outil
- **Enchantement** fenêtre + propriétés 0-9 + NBT `ench`, **alambic**
  400 ticks + potions, **commerce villageois** fenêtre réelle
  `MC|TrList`/`MC|TrSel`
- **Lumière propagée** sky/block BFS intra-chunk, **structures**
  procédurales (village, temple désert, donjon, mineshaft, portail End),
  biomes de surface, minerais lapis/redstone/émeraude, mer y=63
- **Pathfinding A*** borné, **projectiles** (arc, squelette, blaze,
  ghast, perle, potion jetable), creeper mèche 30 ticks
- **Redstone** piston 12 blocs collant, hopper 8 ticks verrouillable,
  torche inverseur, note block, détecteur de jour, TNT par redstone
- **Survie exacte** : exhaustion/saturation, régénération 80 ticks,
  noyade, dégâts lave, réduction d'armure 4 %/point
- Handshake, statut/ping, login offline, compression zlib maison
  **dans les deux sens** (inflate entrant anti zip-bomb, seuil 256)
- Génération Overworld fBm, **Nether** (netherrack, lave, glowstone,
  quartz, soul sand, forteresse simplifiée) et **End** (île end stone,
  piliers obsidienne, dragon 200 PV), portails `/nether` `/overworld`
  `/end` et bloc portail 90 (coordonnées /8)
- **Mobs** passifs/hostiles/Nether/End, PV vanilla, IA errance/poursuite/
  attaque (dégâts mêlée vanilla normal), spawn nocturne, loot simplifié,
  drops au sol + ramassage, orbes XP
- **Survie** : vie/faim, regen approximative, dégâts de chute
  `max(0, chute-3)`, nourriture aux valeurs vanilla, XP formule vanilla
- **Physique** : eau (délai 5 ticks, niveaux 0-7, source infinie),
  lave (30/10 ticks), interactions obsidienne/cobble/pierre, sable/
  gravier qui tombent, feu qui se propage, TNT (mèche 80 ticks,
  explosion), cultures et pousses qui poussent
- **Redstone** : fil BFS puissance -1, levier/bouton/plaque/torche/bloc,
  répéteur/comparateur simplifiés, piston (pousse 1 bloc), hopper/
  dispenser, porte/trappe alimentées, lampe
- **Craft** (fenêtre établi, ~25 recettes par comptage), **four**,
  **coffres** 27 slots, inventaire curseur, enchantement simplifié
- **Véhicules** bateau/wagonnet (spawn, monte, steer simplifiés)
- **Persistance disque** texte : éditions des 3 dimensions, coffres,
  temps, météo ; autosave
- Commandes : `/tp /give /gamemode /time /weather /xp /heal /feed
  /kill /nether /overworld /end /summon /vehicle /setblock /fill
  /clear /seed /list /me /say /difficulty /spawnpoint /effect
  /enchant /trade /save-all /help`
- Météo pluie/orage, cycle jour/nuit, sons et particules
- Anti-panic total (panic = SIGILL dans ce runtime)

## Lancer

```sh
export PATH="$HOME/workspace/rattle-exp/rattle-home/current:$PATH"
cargo-rattle build --release
./target/release/aura_rattle 25566
python3 test_v2.py 25566          # 17/17
python3 v3-parts/test_v3.py 25566 # 23/23
python3 test_v4.py 25566          # 17/17
```

## Mesures (24 décembre 2026, VM partagée)

| Mesure | Valeur |
|---|---:|
| Binaire release | 827 456 octets |
| RSS serveur après tests v4 | ~3,4 Mo |
| Tests faux clients | 17/17 v2 + 23/23 v3 + 17/17 v4 |
| Couverture checklist stricte | 5 ✅ / 206 🟡 / 118 ❌ = 32,8 % |
| Stress statut 25 clients | 0 erreur, 6 ms |

## Limites honnêtes (écarts 1:1)

Ce n'est **pas** Minecraft 1:1. Principaux écarts : génération et
structures maison (pas le bruit vanilla, pas de grottes), recettes
principales seulement, enchantement à un seul enchant, potions
encodage simplifié, pathfinding borné, lumière intra-chunk seulement,
commerce offres fixes, pas d'auth Mojang/Microsoft (offline-mode
uniquement, aucun skin authentifié, ne pas exposer sans whitelist).
Détail ligne par ligne dans `FEATURES-RATTLE.md`.
Non prouvé dans son ensemble (voir `../ISSUES.md`) ; les noyaux
redstone/inventaire/worldgen/varint sont prouvés dans les modules
voisins. Non testé avec un vrai client graphique.

## Notes v21-v22 (integrateur)
- Build release ~10 s, 976 fonctions, 0 prouvees, memes
  blocages preuve/IO deja notes. Aucun nouveau probleme
  compilateur bloqueur ; deux erreurs ordinaires corrigees
  (taille tableau, borrow snapshot cleanup).
- Ecarts assumes : restauration Nether/End et inventaire/XP
  joueur absentes, NBT block/entity conserve non applique,
  debug sans fichier, publish sans second listener,
  particle offsets/vitesse non encodes, playsound
  minVolume ignore.
- test_client.py historique obsolete : il ne gere pas Set
  Compression et echoue au login ; mesures login via
  harnais test_v4 a la place.
- Couverture stricte 49,4 % inchangee (5/315/8).
- Rien poste sur GitHub.
