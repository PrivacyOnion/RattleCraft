# 02-physics v2 — Briquet sur TNT sans feu parasite (RC-20)

## Changement
`src/main.rt`, branche briquet (item 259) : si le bloc visé est de la TNT (id 46), on amorce (mèche 80 ticks via `mech_bridge` mode 5, inchangé) **sans** poser de bloc de feu (51) au-dessus et sans tenter d'allumer un portail. Vanilla 1.8.9 amorce sans poser de feu (rapport 02-physics §4, bug de fidélité identifié).

## Risque
Faible : une condition ajoutée, comportement inchangé pour tout autre bloc visé.

## Provenance / honnêteté
- Agent Mistral (mistral-5-nano) lancé comme prévu, mais quota hebdomadaire Vibe épuisé (reset 2027-01-01 11:52 UTC) : aucun changement produit. Correctif minimal fait manuellement en fallback, d'après le rapport d'agent du sujet.
- **Non compilé, non testé en live** : pas de toolchain Rattle (`cargo-rattle`) dans l'environnement. Preuve = relecture du diff + rapport source. À valider par build + test live avant merge.
- `FEATURES.md` inchangé : aucun vert revendiqué (zéro faux vert).
