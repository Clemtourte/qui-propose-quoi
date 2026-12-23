---
paths:
  - "donnees/**"
  - "content/scrutins/**"
  - "content/sources/declaration-*.yaml"
  - "content/sources/{an,senat}-scrutin-*.yaml"
  - "content/sources/an-recapitulatif-*.yaml"
  - "content/entrees/**/*promesse*.yaml"
---

# Fichiers générés et preuves

- `content/scrutins/`, les promesses `type_promesse: non_testee` et les sources `declaration-20*` sont écrits par
  `donnees/votes/outils/ecrire_noyau.py`, `ecrire_censures.py` et `donnees/bilan/outils/ecrire_promesses.py`. Pour les
  changer : modifier le script ou le manifeste, relancer le script depuis la racine, puis `npm run verify`.
  `checks/check_depot.py` les régénère dans une copie et échoue sur toute différence, tout ajout, tout manque.
- Un nouveau script qui écrit dans `content/` s'ajoute à `GENERATORS` et à `generated_files` dans `check_depot.py`.
- Les scripts créent aussi les sources de scrutin, puis les gardent telles quelles : seuls leur titre et leur date de
  consultation peuvent être retouchés à la main, tout autre champ est contrôlé.
- `donnees/votes/pages`, `index` et `releves`, `donnees/bilan/pages` et `donnees/soutiens/pages` sont des copies et
  relevés de pages officielles : jamais retouchés à la main, seulement recollectés. Les archives (`dumps/*.zip`, `donnees/bilan/pdf/`) ne sont ni versionnées ni présentes
  en CI : aucun contrôle ne doit en dépendre.
