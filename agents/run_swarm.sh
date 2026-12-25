#!/bin/bash
# Starts one read-only audit agent per task and collects their reports in agents/reports/.
# The agents approve their own actions, so they work in a throwaway copy of the
# repository. That protects this clone, not the rest of the machine.
set -u
export PATH="$HOME/.local/bin:$PATH"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
command -v vibe >/dev/null || { echo "vibe is not installed" >&2; exit 1; }
WORK="$(mktemp -d)"
git clone -q --no-hardlinks "$REPO" "$WORK/repo" || exit 1
cd "$WORK/repo" || exit 1
mkdir -p agents/reports "$REPO/agents/reports"
declare -a TASKS=(
"01-structures|Structures 1:1: villages, temples, stronghold, monument, forteresse Nether. Lis src/rules/world.rt et FEATURES.md, diagnostique pourquoi les preuves live echouent, ecris le plan de correction exact avec fonctions a modifier."
"02-physics|Physique 1:1: ecoulement eau, degats lave/feu, meche TNT 80 ticks, random tick, neige/glace. Diagnostic + plan exact."
"03-audit-panics|Audit: cherche panic/unwrap/expect/overflow atteignables par un client malveillant dans src/. Liste fichier:ligne, severite, correctif."
"04-audit-anticheat|Audit anti-triche et anti-duplication: faux positifs, exploits inventaire/conteneurs, speed/fly. Liste + correctifs."
"05-perf-tick|Perf: profile mentalement world_tick et tick entites, allocations boucles chaudes, propositions mesurees."
"06-perf-chunks|Perf: encodage/streaming chunks, compression, view-distance. Propositions + bench a lancer."
"07-modding-api|Modding: design API plugin stable versionnee, evenements, permissions, exemples. Compare a docs/PLUGINS.md actuel."
"08-config|Config: audite server.properties vs vanilla 1.8.9, table cle/defaut/comportement/test manquant."
"09-worldgen|Worldgen 1:1: biomes, ravins, mines abandonnees, emeraude, desert. Ecarts vs vanilla + plan."
"10-portals|Portails: liaison dynamique, portail fixe spawn, respawn End. Diagnostic + plan."
"11-spawners|Spawners donjon/forteresse + regles spawn mobs/caps/despawn 1:1. Diagnostic."
"12-redstone|Redstone 1:1: timings, quasi-connectivite, pistons, hoppers. Ecarts restants + tests a ajouter."
"13-combat|Combat/survie 1:1: degats, armure, faim, XP, enchantements. Ecarts + tests."
"14-entities|Entites/IA 1:1: pathfinding, villageois, boss Wither/Dragon. Ecarts + plan."
"15-protocol|Protocole 47: paquets manquants/incorrects, robustesse malformed packets, fuzz plan."
"16-persistence|Persistance: Anvil, sauvegarde joueur/monde, crash recovery, corruption. Audit + plan."
"17-commands|Commandes vanilla: completude, selecteurs, tab-complete, permissions OP. Ecarts."
"18-tests|Tests: trous de couverture, flaky connus, matrice live a completer pour les 145 orange."
"19-docs|Docs: README, FEATURES, PLUGINS - incoherences, chiffres a verifier, ameliorations."
"20-security|Securite: offline-mode risques, whitelist, auth-proxy sidecar, exposition reseau, durcissement."
)
for entry in "${TASKS[@]}"; do
  name="${entry%%|*}"; task="${entry#*|}"
  (
    timeout 1800 vibe --model mistral-5-nano --auto-approve -p "Tu es un agent Mistral du swarm RattleCraft (serveur Minecraft 1.8.9 protocole 47 offline en Rattle Foundation, environ 51 200 lignes, 177/329 verts stricts, repo courant). Mission: $task Lis les fichiers concernes avant de conclure. Ecris ton rapport complet dans agents/reports/$name.md (diagnostic, preuves fichier:ligne, correctifs exacts, tests de preuve live a lancer). Ne modifie AUCUN fichier src/ ni FEATURES.md: rapport seulement. Sois precis, zero faux vert." > "agents/reports/$name.log" 2>&1
    echo "$name done $?" >> agents/reports/_done.txt
  ) &
done
wait
echo SWARM_DONE >> agents/reports/_done.txt
cp agents/reports/* "$REPO/agents/reports/"
rm -rf "$WORK"
