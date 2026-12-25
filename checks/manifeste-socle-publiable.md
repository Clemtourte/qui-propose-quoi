# Socle publiable (ticket 9) : inventaire et manifeste fermé (23 décembre 2026)

## État constaté

Référence : `npm run verify` vert avant modification (30 pages, 3 864 liens internes). Le site déployé répond par une
redirection vers la page de connexion de Cloudflare Access : l'inventaire porte sur le site construit localement
depuis le même `main`.

| Sujet | Constat |
|---|---|
| Page À propos, pied de page | Méthode, choix des candidats, usage de l'IA. Ni contact, ni mentions légales, ni journal des corrections. |
| Compteurs de sources | Fiches, thèmes et registre lisent la même liste (`getRegistre`). Le nombre annoncé est égal au nombre de lignes sur chaque page. Aucun contrôle ne l'impose. |
| Dates de vérification | Date du programme recopiée dans le texte de `programme_statut` sur cinq fiches ; absente de l'écran sur les trois autres. |
| Transparence, « En un coup d'œil » | 4/8 annoncés, trois lignes remplies : la position d'Édouard Philippe ne répond à aucune des trois questions du tableau, et rien ne le dit. |
| Notes de source | Filtre par motifs : il laisse passer des remarques de travail (« partie gratuite de l'article seulement ») et des phrases coupées. |
| Notes internes ailleurs | « Piste non lue », « contenu non lu », « passes » dans les notes de recherche, les absences et des synthèses. |
| En-têtes de fiche | `fonction` en texte libre. Marine Le Pen y est encore présidente du groupe RN, en tête et dans son parcours ; fin le 27 octobre 2026 selon l'Assemblée. |
| Partage | Titre, description et adresse présents ; ni image, ni `rel=canonical`. « Ce que propose chaque candidat » est inexact quand la couverture est partielle. |
| En-têtes HTTP | `X-Robots-Tag` seul. |
| Indexation | `noindex` (balise, en-tête, robots.txt) : inchangé. |
| Dépendances, README | `wrangler` et `yaml` déjà déclarés, README exact sur la construction et la vérification. |

## Manifeste du lot A

| Fichiers | Changement |
|---|---|
| `src/content.config.ts`, `src/lib/data.ts` | `note` (affichée) séparée de `note_interne` ; fonctions sourcées ; collection `corrections` ; descriptions de partage |
| `content/sources/` | `note` relue une à une ; entrées qui ne sont pas des sources |
| `donnees/votes/outils/`, `donnees/bilan/outils/` | note publique écrite par les scripts pour les fichiers générés |
| `content/candidats/`, `content/syntheses/`, `content/themes/` | fonctions, dates recopiées, notes internes |
| `content/entrees/`, `content/soutiens/` (amendement) | remarques de travail et fonctions périmées trouvées en cours de route : Zemmour (européennes 2024), Philippe (Le Point), Attal (Pannier-Runacher), Raffarin |
| `content/corrections/` | journal public des corrections |
| `src/pages/`, `src/components/`, `src/layouts/` | page Corrections, tableau, comparateur, notes, partage, accessibilité |
| `public/` | image de partage, en-têtes de sécurité |
| `checks/`, `tests/` | contrôles et leurs cas fautifs |
| `README.md`, `content/CHANGELOG.md`, `content/a-verifier.md` | documentation, pistes de travail déplacées |

## Manifeste du lot B, après les réponses de l'utilisateur

Contact et « Signaler une erreur » (pied de page, À propos), correction et droit de réponse, mentions légales,
financement, critère de sélection des candidats, sort de la fiche courte dans les filtres du registre.

Critère testé et écarté le 23 décembre : « parti représenté au Parlement français ou européen, ou 5 % en 2022 ».
Il retient bien David Lisnard, mais impose aussi Fabien Roussel (PCF), candidat, et sans doute Delphine Batho
(Génération écologie). Ajouter des candidats est hors périmètre.
Critère retenu par l'utilisateur : seuil de 5 % aux européennes de 2024, écrit « a obtenu des élus », et David Lisnard en exception.

Livré sans contact, à la demande de l'utilisateur. Reste ouvert avant une diffusion plus large :

- adresse e-mail et « Signaler une erreur » (pied de page, À propos), avec la procédure de correction ;
- phrase sur le financement, à confirmer par l'utilisateur ;
- identité complète à jour chez l'hébergeur, condition de l'anonymat, à confirmer par l'utilisateur.

## Accessibilité : constaté, non traité

- Tableau « En un coup d'œil » : la raison d'une case vide n'est donnée qu'au survol de la souris (`title`), donc ni au doigt ni au clavier. Corrigé le 25 décembre 2026 (lien vers la carte).
- Comparateur sur téléphone : affiché en liste, il n'est plus annoncé comme un tableau par un lecteur d'écran.
- Aucun essai avec un lecteur d'écran.
- `Content-Security-Policy` ne limite pas encore les scripts (`script-src`).
- Une comparaison partagée montre l'aperçu de la page thème.

## Hors périmètre

Nouvelles positions ou recherches de contenu, colonnes vides, nouveaux thèmes, statut du dépôt, indexation et accès.
