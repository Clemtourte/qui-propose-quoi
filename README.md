# Qui propose quoi · 2027

Site d'information sur les candidats à la présidentielle 2027, par thème et par candidat, chaque affirmation
renvoyant à une source. Site statique (Astro), destiné à un cercle restreint : non indexé (`noindex`), accès
protégé à l'hébergement.

## Prérequis

- **Node.js 24** (voir `.node-version` ; minimum déclaré dans `package.json` : 22.22). Les tests des votes
  (`node --test` sur des fichiers `.ts`) s'appuient sur la lecture native du TypeScript par Node.
- **uv** (https://docs.astral.sh/uv/) pour les contrôles Python ; uv installe lui-même Python 3.14
  (`.python-version`) et les dépendances de `pyproject.toml` au premier lancement.
- Pour déployer seulement : un compte Cloudflare.

## Installation

```bash
npm ci          # dépendances Node, y compris wrangler et yaml (devDependencies)
uv sync         # facultatif : uv le fait à la première commande `uv run`
```

## Commandes

| Commande | Ce qu'elle fait |
|---|---|
| `npm run dev` | Site local sur http://localhost:4321, contenu de démonstration visible |
| `npm run build` | Construit `dist/` (Astro, puis index de recherche Pagefind). Les schémas Zod de `src/content.config.ts` sont vérifiés à cette étape : une entrée invalide fait échouer le build. **Le build ne lance pas les contrôles éditoriaux.** |
| `npm run check` | Contrôles éditoriaux Python (`checks/check_content.py`) : références vers des sources, thèmes ou candidats inexistants, source fictive dans du contenu réel, domaine exclu, jugement sans auteur, source de type agrégateur seule, doublons d'URL de source, une seule synthèse par candidat et par thème, type de ralliement des soutiens, arithmétique des scrutins ; affiche le tableau de couverture candidat × thème |
| `npm run test:py` | Tests des contrôles (`uv run pytest`) |
| `npm run test:votes` | Tests des règles d'étiquetage des votes passés, y compris sur les données réelles |
| `npm run test:outillage` | Tests du Stop hook, des codes de sortie de `verify` et des schémas stricts |
| `npm run lint` | `ruff` sur `checks/` et `donnees/` |
| `npm run typecheck` | `astro check` : types de `src/` et `tests/`, et schémas du contenu |
| `npm run verify` | **La vérification complète, à lancer avant chaque commit** (`checks/verifier.mjs`) : format, lint, contenu, dépôt (secrets, textes provisoires, fichiers générés modifiés à la main), tests, types et schémas, build, puis site construit (liens, ancres, `noindex`, contenu fictif). Code 0 : tout passe ; 1 : un contrôle échoue ; 3 : contrôle impossible à lancer. La CI lance la même commande à chaque push. |
| `npm run verify:rapide` | La même chose sans le build ni le contrôle du site construit |
| `npm run deploy` | `verify`, puis `wrangler deploy` |

## Déploiement (Cloudflare Workers)

Le site est 100 % statique : `wrangler.jsonc` sert le dossier `dist/` comme assets d'un Worker, avec la page
`404.html` du site pour les adresses inconnues.

```bash
npx wrangler login    # une fois, ouvre le navigateur
npm run deploy
```

À régler côté Cloudflare, hors dépôt :

- **Accès restreint** : Cloudflare Access (Zero Trust), application sur le domaine du Worker, code à usage unique
  par e-mail et liste d'adresses autorisées.
- **Aperçus par branche** : la variable `PUBLIC_SHOW_DEMO=true` affiche le candidat fictif de démonstration
  (masqué en production).
- Le nom du Worker (`qui-propose-quoi`) et l'URL du site (`site` dans `astro.config.mjs`) sont à adapter pour un
  autre compte.

`public/_headers` et `public/robots.txt` empêchent l'indexation.

## Organisation

- `content/` : le contenu, en YAML, une entrée par fichier (candidats, thèmes, entrées, synthèses, sources,
  scrutins, parcours, formations…). Les schémas sont dans `src/content.config.ts`. Journal des vérifications
  dans `content/CHANGELOG.md`, corrections publiées sur `/corrections/` dans `content/corrections/`, points incertains dans `content/a-verifier.md`.
- `src/` : pages, composants et fonctions de lecture des données (`src/lib/`).
- `checks/` : contrôles éditoriaux Python et leurs tests.
- `tests/` : tests Node des votes passés.
- `donnees/votes/` : collecte des scrutins (manifestes, scripts, pages officielles en cache, index tiré des
  données ouvertes). Les archives open data de l'Assemblée (51 Mo) ne sont pas versionnées : leur provenance et
  la façon de reconstruire l'index sont dans `donnees/votes/dumps.md`. Le site n'en a pas besoin pour se construire.
