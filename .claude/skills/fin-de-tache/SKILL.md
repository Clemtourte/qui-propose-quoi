---
name: fin-de-tache
description: Procédure obligatoire avant de déclarer finie une tâche qui a modifié le dépôt qui-propose-quoi (code, contenu, données ou configuration). Vérification complète, relecture indépendante, observation du site, rapport de livraison avec preuves.
---

# Fin de tâche

À suivre dans l'ordre, depuis la racine du dépôt. Un échec ramène à l'étape 1 après correction.

## 1. Vérification complète
Préparer le dossier du relecteur (ignoré par git) et y garder la sortie :

```bash
mkdir -p .claude/etat/relecture
npm run verify > .claude/etat/relecture/verify.txt 2>&1; echo "code $?"; cat .claude/etat/relecture/verify.txt
```

Code 0 exigé. Code 3 : le contrôle n'a pas pu tourner, la tâche n'est **pas** vérifiée ; le dire.

## 2. Relecture indépendante
```bash
git diff HEAD > .claude/etat/relecture/diff.patch
git ls-files --others --exclude-standard > .claude/etat/relecture/nouveaux.txt
```

Écrire `.claude/etat/relecture/demande.md` : la demande de l'utilisateur mot pour mot, puis ses réponses et
corrections. Ni résumé, ni justification de ce qui a été fait : le relecteur doit juger sans ton récit.
Git ne voit ni `CLAUDE.md` ni `../.claude/settings.json` : s'ils ont changé, ajouter leur chemin à `nouveaux.txt` avec
les passages modifiés. Si une partie est déjà committée, prendre le diff depuis le commit de départ de la tâche.

Lancer l'agent `reviewer` avec le chemin du dossier. Si ce type d'agent n'existe pas (session ouverte dans le dossier
parent), lancer l'agent `Explore` avec : « Lis `.claude/agents/reviewer.md` du dépôt et applique-le strictement, sans
lancer de commande, sur le dossier … ». À défaut, `/code-review`.

L'utilisateur a donné son accord permanent pour ce relecteur (23 décembre 2026). Un seul lancement par passe.

## 3. Écarts
Vérifier soi-même chaque écart. Prouvé : corriger, puis reprendre à l'étape 1. Réfuté : le garder pour le rapport, avec
la preuve. Au-delà de deux passes du relecteur, s'arrêter et donner les écarts restants à l'utilisateur.

## 4. Lancement réel
Si le changement peut se voir sur le site (`src/`, `content/`, `public/`, configuration Astro) : ouvrir l'aperçu du site
construit (`npm run preview`, ou l'entrée correspondante du `launch.json` local, non versionné), regarder les pages
touchées en largeur ordinateur **et** mobile, lire la console. Noter les adresses vues et ce qui a été constaté. Sinon, écrire « sans effet sur le site » et
pourquoi. Pour un script de `donnees/`, le lancer et regarder sa sortie.

## 5. Rapport de livraison
Au format « Livraison » du `CLAUDE.md` :

1. **Fait** : une phrase par point de la demande.
2. **Preuves** : commandes lancées, code de sortie, lignes de résultat recopiées.
3. **Fichiers touchés**.
4. **Vérifié, et comment** : contrôle automatique, relecteur (écarts trouvés, corrigés, réfutés), pages regardées.
5. **Non résolu ou non vérifié** : explicite, même vide (« rien »).
6. **Commits proposés** : un bloc par lot logique, message en français, sans aucune ligne d'attribution.
