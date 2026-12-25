# Plugins RattleCraft

## Un plugin en cinq minutes

1. Crée `plugins/bonjour.txt` à côté du serveur :

   ```
   plugin bonjour
   requires chat player.give
   on join do tell Bienvenue {player} !
   command /pain do give 297 3 ; tell Bon appetit
   ```

2. Lance le serveur. La ligne `[plugins] N plugins, N regles, 0 erreurs`
   confirme le chargement ; sinon la ligne fautive est indiquée.
3. Connecte-toi et tape `/pain`.
4. Modifie le fichier : il est rechargé tout seul, sans redémarrage.

Exemples fournis dans `plugins/` :

| Fichier | Rôle |
|---|---|
| `00_protect_spawn.txt` | seuls les opérateurs construisent au spawn |
| `economy.txt` | pièces gagnées en minant, `/balance`, `/pay` |
| `home.txt` | `/sethome`, `/home` |
| `kit.txt` | `/kit`, une fois par heure |
| `welcome.txt` | message d'accueil, `/rattlecraft` |


Plugins = fichiers texte `plugins/*.aura` (ou `.txt`), une règle par
ligne, rechargés à chaud quand le mtime (ou la taille) change. Aucune
compilation, aucune IO possible depuis un plugin : le langage n'a que
les verbes ci-dessous, tout le reste est rejeté au parsing.

## Structure d'un fichier

```
# commentaire
plugin mon-plugin
requires chat vars player.give
on join do tell Bienvenue {player} ; addvar joins 1
command /kit do give 297 3 ; tell Kit recu
every 1200 do broadcast Rappel: /kit est disponible
```

- `plugin <nom>` optionnel (sinon nom du fichier sans extension).
- `requires <cap>...` : capacités demandées. Une action dont la
  capacité n'est pas déclarée **et** accordée par l'opérateur est
  ignorée (erreur journalisée, le reste de la règle continue).
- Ordre d'exécution : fichiers triés par nom, règles dans l'ordre du
  fichier. `stop` arrête le plugin courant pour cet événement,
  `cancel` annule l'événement côté serveur (chat non diffusé, bloc
  non cassé/posé) sans empêcher les autres plugins de réagir. Une
  règle qui ne doit pas s'appliquer à un événement déjà refusé ajoute
  `if notcancelled`. Un plugin qui protège doit donc passer en premier :
  préfixe son fichier par `00_`.

## Événements

| Événement | Quand | Champs utiles |
|---|---|---|
| `join` / `quit` | connexion / déconnexion | player, x y z dim |
| `chat` | message chat (avant diffusion, annulable) | msg, player |
| `command` | via `command /nom ...` (voir plus bas) | args, arg1 arg2 |
| `block_place` / `block_break` | pose / casse (avant application, annulable) | block (id), x y z, item |
| `tick` | chaque tick serveur (20/s) | tick |
| `every <n>` | tous les n ticks (1..72000) | tick |
| `death` / `respawn` | mort / réapparition | x y z dim |
| `move` / `interact` | déplacement (à throttler côté hôte) / clic bloc | x y z, block |
| `enable` / `disable` | chargement / déchargement du plugin | — |

## Conditions (`if <cond> [and <cond>...]`, max 8, ET logique)

```
op | notop
notcancelled                                (aucune règle précédente n'a annulé)
player==Nom | player!=Nom
msg contains mot | msg starts /prefixe      (insensible à la casse)
block==46 | block!=7 | item==267 | dim==-1 | gamemode==0
health<5 | x>-17 | x<17 | y>=64 | z<=100    (== != < > <= >=)
var:compteur>=10                            (variable du plugin)
perm:rattlecraft.vip                               (node du joueur, op = tout)
arg1==maison                                (argument de commande)
chance:25                                   (% déterministe tick+joueur)
```

## Actions (`do <action> [; <action>...]`, max 8)

| Action | Capacité | Effet |
|---|---|---|
| `tell <texte>` | chat | message au joueur |
| `broadcast <texte>` | chat | message à tous (même dimension) |
| `title <texte>` | chat | titre écran (fallback tell si non implémenté) |
| `log <texte>` | chat | ligne dans la console serveur |
| `cancel` / `stop` | — | annule l'événement / arrête ce plugin |
| `teleport x y z [dim]` | player.teleport | dim -1/0/1, absent = actuelle |
| `give item [n [meta]]` | player.give | item 1..1024, n 1..64 |
| `setblock x y z id [meta]` | world.write | id 0..255 |
| `spawn kind [x y z]` | entity.spawn | kind mob 1..200, défaut = pos événement |
| `heal` / `feed` | player.heal | vie / faim au max |
| `kick <raison>` | player.kick | **non accordée par défaut** |
| `sound <nom>` / `particle id [n]` | fx | son / particules à la pos événement |
| `setvar nom v` / `addvar nom d` | vars | variable i64 du plugin (max 64) |

Coordonnées relatives acceptées partout : `~`, `~+2`, `~-3`.
Placeholders dans les textes : `{player} {msg} {x} {y} {z} {dim}
{block} {item} {tick} {arg1} {arg2} {var:nom}` (texte tronqué à 256).

## Commandes custom

```
command /pet perm rattlecraft.pet do spawn 95 ~+2 ~ ~ ; tell Un loup !
```

- `perm <node>` optionnel : joueur sans le node (et non-op) reçoit
  « Permission refusee: <node> », la commande est quand même
  considérée gérée.
- Un plugin ne peut **pas** masquer une commande native (`/op`,
  `/give`, `/tp`... rejetés au parsing).
- Commande inconnue des plugins : l'hôte garde son comportement
  habituel (`handled_command=false`).

## Permissions, deux niveaux

1. **Capacités plugin** (`requires` + accord opérateur) : ce que le
   plugin a le droit de faire. Accord par défaut : `chat vars
   world.write player.teleport player.give player.heal entity.spawn
   fx`. `player.kick` doit être accordée explicitement.
2. **Nodes joueur** (`perm` sur commande, `perm:` en condition) : ce
   que le joueur a le droit d'invoquer. Les ops ont tous les nodes.

## Sandbox / budgets

- Fichiers : max 64, 64 Kio, 1000 lignes, ligne 512 car., 256 règles.
- Budget : 200 instructions (conditions évaluées + actions) par
  plugin et par événement ; dépassement = plugin tronqué pour cet
  événement + strike ; 3 strikes = plugin désactivé (circuit breaker)
  jusqu'au prochain rechargement du fichier.
- Max 16 actions émises par événement, tous plugins confondus.
- Erreurs de parsing isolées par ligne (numéro + raison), les autres
  règles du fichier restent actives. Erreurs runtime isolées par
  action/plugin. Aucun chemin ne panique (pas d'unwrap/indexation
  dans le moteur, arithmétique saturante/clampée).
- Variables : survivent au hot-reload (par nom de plugin), pas au
  redémarrage serveur (persistance disque = extension future).
- Pas de boucles, fonctions, récursion ni variables texte : le coût
  d'une règle est borné par construction.

## Hot-reload

L'hôte re-scanne `plugins/` périodiquement (proposé : toutes les
20 ticks) et sur `/plugins reload`. Empreinte = mtime (s+ns) +
taille. Fichier nouveau = chargé, modifié = re-parsé (vars
conservées, strikes remis à zéro), supprimé = déchargé, inchangé =
intact. Le rapport (added/changed/removed/unchanged + erreurs) est
renvoyé à l'appelant pour log/réponse chat.

## Compatibilité format actuel de main.rt

Les règles déjà supportées par `plugin_event` restent valides et sont
traduites : `on join say <texte>`, `on chat contains <mot> say
<texte>`, `command /<nom> say <texte>` (→ `broadcast`). Attention :
elles n'ont pas de ligne `requires`, l'intégrateur doit accorder
`chat` d'office aux fichiers legacy ou migrer les fichiers.

## Fusion v8 (état réel intégré)

Moteur B intégré dans main.rt + greffes A : variables par joueur
`pvar:nom` (conditions, `setpvar`/`addpvar`, placeholder
`{pvar:nom}`), action `cooldown nom ticks`. Hooks branchés :
join, quit, chat (annulable), commande custom, block_break et
block_place (annulables), tick/every (toutes les 20 ticks serveur).
Actions appliquées : tell/title/broadcast/log/teleport/give/heal/
feed/setblock/spawn/sound/particle/kick (kick non accordé par
défaut). `/plugins reload`, `/perm add|remove|list` (op 4).
Legacy .txt `on join say ...` compatible. Reporté : plugins
statiques/priorités A, home/économie intégrés (pvar suffit pour un
solde), reload atomique tout-ou-rien.
