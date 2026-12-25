# 05-modding v2 — Commandes plugin : casse normalisée au parsing (RC-52)

## Changement
`src/main.rt`, `parse_rule_line` : le nom de `command /X` est lowercasé au parsing. Avant, le dispatch lowercasait la commande tapée mais pas le nom déclaré, donc `command /Kit` ne matchait jamais `/kit` (rapport 07-modding-api §1.2). Le check `builtin_command` voit aussi le nom normalisé (ferme le contournement `/HELP`).

## Risque
Faible : les noms déjà en minuscules sont inchangés.

## Provenance / honnêteté
- Agent Mistral (mistral-5-nano) lancé comme prévu, mais quota hebdomadaire Vibe épuisé (reset 2027-01-01 11:52 UTC) : aucun changement produit. Correctif minimal fait manuellement en fallback, d'après le rapport d'agent du sujet.
- **Non compilé, non testé en live** : pas de toolchain Rattle (`cargo-rattle`) dans l'environnement. Preuve = relecture du diff + rapport source. À valider par build + test live avant merge.
- `FEATURES.md` inchangé : aucun vert revendiqué (zéro faux vert).
