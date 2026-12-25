# PR #62 — agent/06-config : server.properties (passe corrigée après verdict Helium NO-MERGE)

## Ce qui est fait

Clés `server.properties` réellement câblées au runtime (aucun champ mort) :

- `white-list` et `gamemode` : **priorité à la config**. Si la clé est présente
  dans `server.properties` (et valide pour `gamemode`), `load_state()` ne
  l'écrase plus avec l'état persisté (`AWL`/`WL`/`DGM` ignorés dans ce cas,
  via les flags `props_has_white_list` / `props_has_gamemode`). Si la clé est
  absente du fichier, l'état persisté continue de s'appliquer comme avant.
  Scénario du verdict corrigé : état `AWL 0` + `white-list=true` + restart =
  whitelist active.
- `whitelist.txt` (un pseudo par ligne, `#` = commentaire) est fusionné dans
  la whitelist au boot, sans doublon insensible à la casse. Il n'active pas
  la whitelist à lui seul.
- `enable-command-block` (défaut vanilla `false`) : câblé dans
  `admin_cmdblock_execute` (retour immédiat si désactivé) et dans le
  broadcast périodique `say` des command blocks du tick. Aligné dans
  `src/v24_entities_proto.rt` (défaut `false`, même parsing).
- `spawn-monsters` (défaut `true`) : gate sur le spawn hostile nocturne du
  tick (en plus de la gamerule `doMobSpawning`).
- `allow-nether` (défaut `true`) : `false` rend le portail du Nether inerte
  (aucun voyage via bloc portail 90, dans les deux sens). La commande admin
  `/nether` n'est pas gatée (cheat op).
- Parsing booléen vanilla partout (`config_bool`) : seul `true` insensible à
  la casse vaut `true` (`True`/`TRUE` OK ; `False`/`0`/`no` = `false`).
  Appliqué aussi aux clés préexistantes `pvp`, `hardcore`, `online-mode` et
  au parseur `v24_entities_proto.rt`.
- `gamemode` : noms vanilla (`survival`/`creative`/`adventure`/`spectator`)
  et entiers, via `parse_gamemode` existant ; valeur invalide = ignorée avec
  log, valeur courante préservée.
- `difficulty` : noms ou entiers 0-3 ; valeur invalide = ignorée avec log,
  difficulté courante préservée (plus d'écrasement silencieux vers `1`).

## Ce qui n'est PAS fait (documenté, pas de faux vert)

- Clés vanilla **non implémentées**, retirées de la PR (champs morts de la
  première version supprimés, clés ignorées au parsing) : `allow-flight`,
  `spawn-protection`, `max-build-height`, `spawn-npcs`,
  `generate-structures`, `network-compression-threshold` (reste codé en dur
  à 256), `op-permission-level`, `level-name`, `force-gamemode`,
  `player-idle-timeout`. Aucune ne doit être présentée comme fonctionnelle.
- Défaut `default_gamemode` inchangé à `1` (créatif) alors que vanilla 1.8.9
  est `0` (survie) : choix historique du serveur et de ses tests, documenté
  ici plutôt que changé en douce dans cette PR. `gamemode=survival` dans
  `server.properties` donne bien la survie.
- `FEATURES.md` non modifié : aucun nouveau vert. La ligne
  `server.properties` ✅ préexistante reste à requalifier dans une passe
  dédiée si on veut refléter les clés non implémentées ci-dessus.

## Preuves

- **Aucune preuve live, aucun build** : `cargo-rattle` n'est pas disponible
  dans l'environnement de correction. Vérification statique seulement
  (relecture du diff complet, grep des champs morts = 0 référence restante
  dans `src/main.rt`).
- À valider avant merge : `cargo-rattle build --release`, puis tests live
  `white-list=true` après restart avec état `AWL 0`, `gamemode=survival`,
  `difficulty=hard`, `difficulty=invalid` (préserve), `enable-command-block`
  absent/`false` (command block inerte) puis `true`, `spawn-monsters=false`,
  `allow-nether=false`.
