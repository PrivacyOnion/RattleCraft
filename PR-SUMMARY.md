# 04-perf v2 — `ent_mirror_sync_locked` : fin du O(n²) sur y_fix

## Changement
`src/main.rt` : la boucle qui réécrit le Y corrigé dans le store appelait `store.index_of(eid)` (scan linéaire) pour chaque entité corrigée. Remplacé par un `HashMap<i32, usize>` eid→index construit une fois (premier index conservé en cas de doublon, comme `index_of`). Correctif 1 du rapport 05-perf-tick. Aucun changement de gameplay.

## Risque / limites
Faible. Ne traite pas les autres goulots du rapport (clone `g.edits` 2×/tick RC-41, boucle mobs O(n²)) : volontairement chirurgical. Gain non mesuré (pas de build dispo) — à mesurer TPS avant/après.

## Provenance / honnêteté
- Agent Mistral (mistral-5-nano) lancé comme prévu, mais quota hebdomadaire Vibe épuisé (reset 2027-01-01 11:52 UTC) : aucun changement produit. Correctif minimal fait manuellement en fallback, d'après le rapport d'agent du sujet.
- **Non compilé, non testé en live** : pas de toolchain Rattle (`cargo-rattle`) dans l'environnement. Preuve = relecture du diff + rapport source. À valider par build + test live avant merge.
- `FEATURES.md` inchangé : aucun vert revendiqué (zéro faux vert).
