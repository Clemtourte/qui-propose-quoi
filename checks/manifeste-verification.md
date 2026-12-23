# Boucle de vérification : état réel et manifeste (23 décembre 2026)

Lot d'outillage : aucun changement de contenu ni d'affichage du site.

## État réel avant le lot

- Site de contenu statique : Astro 7 (TypeScript), contenu YAML dans `content/`, contrôles et scripts de collecte
  en Python 3.14 (uv, pytest, ruff), tests des votes en `node --test`. npm, Node 24. Dépôt GitHub privé, branche `main`.
- Pas de CI, pas de hook git, pas de hook Claude propre au projet. `.claude/` et `CLAUDE.md` étaient ignorés par git.

| Commande | Résultat avant le lot | Durée |
|---|---|---|
| `npm run check` | passe, 0 erreur, 0 avertissement | 8,6 s |
| `npm run test:py` | passe, 35 tests | 12,6 s |
| `npm run test:votes` | passe, 17 tests | 4,0 s |
| `npm run lint` | passe | 2,9 s |
| `ruff format --check` | **échoue** : 5 fichiers à reformater | 0,8 s |
| `astro check` (types) | **absent** : paquet non installé, l'invite d'installation rend un code 0 trompeur | – |
| `npm run build` | passe, 30 pages | 14,2 s |

## Risques propres au projet

- Fichiers générés : `content/scrutins/`, les promesses `type_promesse: non_testee` et les sources
  `declaration-*` (scripts `donnees/*/outils/ecrire_*.py`) ; `dist/`, `.astro/`.
- Copies de pages officielles et relevés dans `donnees/` (`votes`, `bilan/pages`, `soutiens/pages`) : preuves, à ne pas retoucher.
- Contenu fictif [EXEMPLE] qui ne doit jamais sortir en production ; site qui doit rester `noindex`.
- Déploiement par `npm run deploy` ou depuis GitHub : jamais sans accord. Pas de base de données ni de migration.
- Secrets : aucun trouvé dans les fichiers suivis (recherche par motifs, historique git non fouillé).

## Décisions de l'utilisateur (23 décembre 2026)

- Versionner tout le dispositif `.claude/` sauf `CLAUDE.md`, qui reste local.
- Configuration dans le dépôt, plus un relais dans le dossier parent, d'où partent souvent les sessions.
- Une affirmation appuyée seulement sur des agrégateurs fait échouer la vérification. Une source jamais citée et une
  case vide sans raison restent non bloquantes.

## Manifeste fermé

| Fichier | Changement |
|---|---|
| `checks/manifeste-verification.md` | ce document |
| `checks/verifier.mjs`, `checks/etapes.mjs` | la commande unique, rapide ou complète ; le second ajouté après relecture |
| `checks/check_depot.py`, `checks/test_check_depot.py` | secrets, placeholders, fichiers générés, et leurs cas fautifs |
| `checks/check_dist.py`, `checks/test_check_dist.py` | site construit : liens, ancres, `noindex`, contenu fictif, pages attendues |
| `checks/check_content.py`, `checks/test_check_content.py` | agrégateur seul : avertissement → erreur ; format |
| `src/content.config.ts` | `z.object` → `z.strictObject` : une clé inconnue échoue au lieu d'être ignorée |
| `donnees/votes/outils/{collecte_censures,ecrire_censures,ecrire_noyau,senat}.py` | `ruff format` seul |
| `package.json`, `package-lock.json` | scripts `verify`, `verify:rapide`, `typecheck` ; 2 dépendances de dev |
| `README.md` | tableau des commandes |
| `.gitignore` | versionner `.claude/` sauf `launch.json`, `settings.local.json` et `etat/` |
| `tests/outillage.test.mjs` | ajouté après relecture : schémas stricts, codes du Stop hook et de la commande |
| `.claude/settings.json`, `.claude/hooks/stop-verification.mjs` | Stop hook, interdictions |
| `.claude/agents/reviewer.md`, `.claude/skills/fin-de-tache/SKILL.md`, `.claude/rules/donnees-generees.md` | relecteur, procédure, règle par dossier |
| `.github/workflows/verify.yml` | même commande `npm run verify` à chaque push |
| `CLAUDE.md` (local) | sections « Vérification », « Pièges connus », « Livraison » et « Bornes » ; trois lignes retouchées (sous-agents : exception du relecteur ; schémas stricts ; commandes) |
| `../.claude/settings.json` (hors dépôt) | relais du Stop hook et des interdictions |

Dépendances de dev ajoutées : `@astrojs/check` et `typescript`, exigées par `astro check`, seul outil qui vérifie les
types dans les fichiers `.astro`.

## Écarts assumés à la demande

- Les contrôles du site construit passent après le build, puisqu'ils lisent `dist/`.
- Les étapes indépendantes tournent en parallèle ; les groupes vont du plus rapide au plus lent.
- `CLAUDE.md` : la section « Organisation technique », qui décrit en partie l'architecture, est conservée (deux
  lignes mises à jour) pour ne rien effacer des consignes de l'utilisateur. Elle n'est pas déplacée dans `.claude/rules/`, qui est versionné.
- `.claude/launch.json` reste local : il contient des chemins propres au poste.
- Pas de vérificateur de types Python ni de formateur TypeScript/Astro : le projet n'en a pas, rien n'est imposé ici.
