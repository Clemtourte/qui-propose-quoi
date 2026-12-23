"""Écrit les promesses passées (content/entrees) et leurs sources (content/sources) à partir du manifeste
donnees/bilan/manifeste-promesses.yaml. Chaque citation de 2017 ou 2022 est recherchée dans le texte extrait du
document (donnees/bilan/pages) : une citation introuvable arrête le script avant toute écriture.

Usage : uv run python donnees/bilan/outils/ecrire_promesses.py
"""

import datetime
import re
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[3]
PAGES = RACINE / "donnees" / "bilan" / "pages"
CONTENT = RACINE / "content"
LU_LE = datetime.date(2026, 12, 22)

PRENOMS = {"le-pen": "Marine Le Pen", "melenchon": "Jean-Luc Mélenchon", "zemmour": "Éric Zemmour"}


def normalise(texte: str) -> str:
    texte = texte.replace("’", "'").replace(" ", " ").replace(" ", " ")
    texte = re.sub(r"(\d)\s+%", r"\1%", texte)
    texte = re.sub(r"(\d)[\s ](\d{3})\b", r"\1\2", texte)
    return re.sub(r"\s+", " ", texte).strip()


def cite(annee: int, candidat: str, citation: str) -> str:
    """Return the quote, after checking that the extracted document holds it word for word."""
    document = (PAGES / f"{annee}-{candidat}.txt").read_text(encoding="utf-8")
    document = "\n".join(line for line in document.splitlines() if not line.startswith(("#", "=====")))
    if normalise(citation) not in normalise(document):
        raise SystemExit(f"citation introuvable dans {annee}-{candidat}.txt : {citation}")
    return citation


def declaration(annee: int, candidat: str, url: str, media: str, note: str) -> tuple[str, dict]:
    ident = f"declaration-{annee}-{candidat}"
    return ident, {
        "url": url,
        "titre": f"Déclaration aux électeurs de {PRENOMS[candidat]}, premier tour de la présidentielle {annee}",
        "media": media,
        "date_publication": f"{annee}-04",
        "date_consultation": LU_LE,
        "type": "primaire",
        "note": note,
        # Never displayed: what was read.
        "note_interne": f"{note} Lue en entier.",
    }


def source(url, titre, media, publie, type_, **extra) -> dict:
    return {
        "url": url,
        "titre": titre,
        "media": media,
        "date_publication": publie,
        "date_consultation": LU_LE,
        "type": type_,
        **extra,
    }


CNCCEP = "Commission nationale de contrôle de la campagne électorale"
NOTE_2022 = "Version générale (non FALC) du document officiel envoyé aux électeurs."
NOTE_2017 = (
    "Copie du document officiel sur un site d'archives privé ; la commission de contrôle ne la garde pas en ligne."
)

SOURCES = dict(
    [
        declaration(
            2022,
            "le-pen",
            "https://www.cnccep.fr/pdfs/Candidat-06-Marine-Le-Pen-Declaration-accessible.pdf",
            CNCCEP,
            NOTE_2022,
        ),
        declaration(
            2022,
            "melenchon",
            "https://www.cnccep.fr/pdfs/Candidat-08-Jean-Luc-Melenchon-Declaration-accessible.pdf",
            CNCCEP,
            NOTE_2022,
        ),
        declaration(
            2022, "zemmour", "https://www.cnccep.fr/pdfs/Candidat-12-Eric-Zemmour-Declaration.pdf", CNCCEP, NOTE_2022
        ),
        declaration(
            2017,
            "le-pen",
            "https://www.france-politique.fr/doc/PR-2017/2017-LePen.pdf",
            "france-politique.fr (archives)",
            NOTE_2017,
        ),
        declaration(
            2017,
            "melenchon",
            "https://www.france-politique.fr/doc/PR-2017/2017-Melenchon.pdf",
            "france-politique.fr (archives)",
            NOTE_2017,
        ),
    ]
)
SOURCES |= {
    "impots-2022-08-17-suppression-redevance": source(
        "https://www.impots.gouv.fr/actualite/la-contribution-laudiovisuel-public-est-supprimee-pour-tous-des-2022",
        "La contribution à l'audiovisuel public est supprimée pour tous dès 2022",
        "impots.gouv.fr",
        datetime.date(2022, 8, 17),
        "primaire",
    ),
    "grandcontinent-2026-12-09-le-pen": source(
        "https://legrandcontinent.eu/fr/2026/12/09/comment-marine-le-pen-veut-presider-la-france-entretien-exclusif/",
        "Comment Marine Le Pen veut présider la France. Entretien exclusif",
        "Le Grand Continent",
        datetime.date(2026, 12, 9),
        "presse",
    ),
    "lagazettefrance-2026-12-09-le-pen-rip": source(
        "https://www.lagazettefrance.fr/article/le-pen-toujours-pour-le-referendum-d-initiative-populaire-mais-a-partir-de-2-millions-de-signatures",
        "Le Pen toujours pour le « référendum d'initiative populaire », mais à partir de 2 millions de signatures",
        "La Gazette France (AFP)",
        datetime.date(2026, 12, 9),
        "presse",
    ),
    "an-amendement-2026-10-07-plf2027-316": source(
        "https://www.assemblee-nationale.fr/dyn/17/amendements/3210A/AN/316",
        "Projet de loi de finances pour 2027, amendement n° I-316 (barème de l'impôt sur le revenu à quatorze tranches)",
        "Assemblée nationale",
        datetime.date(2026, 10, 7),
        "primaire",
        note="Amendement d'appel du groupe LFI.",
        note_interne="Amendement d'appel du groupe LFI ; le texte et l'exposé sommaire ont été lus.",
    ),
    "ericzemmour-simulateur": source(
        "https://www.ericzemmour.fr/simulateur",
        "Simulateur de pouvoir d'achat",
        "Éric Zemmour (site de campagne)",
        "2026",
        "primaire",
        note="Page non datée.",
        note_interne="Page non datée ; lue : « Comment c'est calculé ».",
    ),
}

A_2022 = "déclaration du premier tour de la présidentielle de 2022 (référence ancienne)"


def promesses() -> list[dict]:
    lp, jlm, ez = "le-pen", "melenchon", "zemmour"
    q17 = lambda c, t: f"« {cite(2017, c, t)} »"
    liste = [
        # Marine Le Pen
        (
            lp,
            "retraites",
            "retraites",
            "modifiee",
            "Retraite à partir de 60 ans, 40 à 42 annuités",
            "Je garantirai à chacun une retraite juste et digne à partir de 60 ans avec un système progressif de 40 à 42 annuités.",
            (
                f"En 2017, la déclaration disait : {q17(lp, 'Rétablir la retraite à 60 ans avec 40 annuités de cotisations pour percevoir une retraite pleine.')} "
                "Pour 2027 (annonce du 17 novembre 2026) : départ entre 60 et 62 ans selon l'âge du premier emploi stable, avec 160 à 168 trimestres, soit 40 à 42 annuités."
            ),
            [
                "declaration-2017-le-pen",
                "franceinfo-2026-11-17-reforme-retraites-rn",
                "euronews-2026-11-17-reforme-retraites-rn",
            ],
        ),
        (
            lp,
            "ecologie-energie",
            "energie",
            "reprise",
            "Baisser les taxes sur les carburants, le gaz et l'électricité",
            "je baisserai massivement les taxes sur le gazole, l’essence, le gaz, le fioul, l’électricité.",
            (
                f"En 2017, la déclaration disait : {q17(lp, 'Baisser de 5 % les tarifs du gaz et de l’électricité.')} "
                "Pour 2027, le contre-budget du 6 octobre 2026 prévoit une TVA réduite sur les énergies, chiffrée à 12,2 milliards d'euros dans son annexe."
            ),
            ["declaration-2017-le-pen", "idep-2026-10-06-contre-budget-rn"],
        ),
        (
            lp,
            "immigration",
            "immigration",
            "reprise",
            "Restreindre l'immigration, dont le regroupement familial",
            "je restreindrai drastiquement l’immigration, notamment le regroupement familial, et mettrai fin à l’appel d’air en réservant les aides sociales aux Français.",
            (
                f"En 2017, la déclaration disait : {q17(lp, 'Réduire l’immigration légale à un solde annuel de 10000.')} "
                "Pour 2027 (franceinfo, 13 octobre 2026), elle annonce un référendum constitutionnel mettant fin au regroupement familial et au droit du sol et instaurant la préférence nationale pour les aides sociales."
            ),
            [
                "declaration-2017-le-pen",
                "franceinfo-2026-10-13-ferrand-referendum",
                "lagazettefrance-2026-12-09-le-pen-rip",
            ],
        ),
        (
            lp,
            "fiscalite-budget",
            "fiscalite",
            "sans_objet",
            "Supprimer la redevance audiovisuelle",
            "supprimerai la redevance audiovisuelle",
            "La déclaration de 2017 ne parle pas de la redevance. La contribution à l'audiovisuel public a été supprimée dès 2022 par la loi de finances rectificative du 16 août 2022, sous le gouvernement en place : la promesse n'a plus d'objet.",
            ["impots-2022-08-17-suppression-redevance", "declaration-2017-le-pen"],
        ),
        (
            lp,
            "social",
            "peages",
            "non_documente",
            "Réduire les tarifs des péages",
            "Je réduirai également les tarifs des péages",
            (
                f"En 2017, la déclaration disait : {q17(lp, 'Renationaliser les sociétés d’autoroutes')}. "
                "Pour 2027, aucune position sur les péages dans ce qui a été lu au 22 décembre 2026 : la présentation du contre-budget du 6 octobre (Public Sénat, franceinfo) et l'entretien au Grand Continent du 9 décembre."
            ),
            [
                "declaration-2017-le-pen",
                "publicsenat-2026-10-06-contre-budget-rn",
                "franceinfo-2026-10-06-le-pen-140-milliards",
                "grandcontinent-2026-12-09-le-pen",
            ],
        ),
        (
            lp,
            "institutions-participation",
            "institutions",
            "modifiee",
            "Référendum d'initiative citoyenne et proportionnelle",
            "j’instaurerai le référendum d’initiative citoyenne (RIC) et la proportionnelle aux élections.",
            (
                f"En 2017, la déclaration disait : {q17(lp, 'Instaurer le référendum d’initiative populaire.')} Le programme de 2022 fixait le seuil à 500 000 électeurs. "
                "Pour 2027 (entretien du 9 décembre 2026) : un « référendum d'initiative populaire » à partir de deux millions de signatures, qui ne pourrait pas modifier la Constitution, et une proportionnelle avec prime majoritaire."
            ),
            [
                "declaration-2017-le-pen",
                "publicsenat-2022-04-12-le-pen-referendum",
                "grandcontinent-2026-12-09-le-pen",
                "lagazettefrance-2026-12-09-le-pen-rip",
            ],
        ),
        # Jean-Luc Mélenchon
        (
            jlm,
            "retraites",
            "retraites",
            "reprise",
            "Retraite à 60 ans avec 40 années de cotisation",
            "Le droit à la retraite à 60 ans avec 40 années de cotisation sera rétabli",
            (
                f"En 2017, la déclaration disait : {q17(jlm, 'Je rétablirai le droit à la retraite à 60 ans avec 40 années de cotisations.')} "
                "Pour 2027, le programme du 6 novembre 2026 prévoit d'abroger la réforme portant l'âge à 64 ans, puis de revenir à 60 ans à taux plein avec 40 annuités."
            ),
            ["declaration-2017-melenchon", "aec-2026-11-06-securite-sociale-ch1", "lcp-2026-11-06-programme-melenchon"],
        ),
        (
            jlm,
            "ecologie-energie",
            "energie",
            "modifiee",
            "100 % d'énergies renouvelables et sortie du nucléaire",
            "Faisons le choix du 100 % d’énergies renouvelables dès 2050, sortons du nucléaire et de ses dangers irréversibles.",
            (
                f"En 2017, la déclaration disait : {q17(jlm, 'Nous sortirons du nucléaire et des énergies carbonées pour atteindre 100% d’énergies renouvelables d’ici à 2050.')} "
                "Pour 2027, le programme du 6 novembre 2026 prévoit 100 % d'énergies renouvelables au plus tard en 2060 et une fermeture progressive des centrales, sans prolongation au-delà de 60 ans."
            ),
            ["declaration-2017-melenchon", "aec-2026-11-06-bifurcation-ch3", "aec-2026-11-06-bifurcation-ch1"],
        ),
        (
            jlm,
            "fiscalite-budget",
            "fiscalite",
            "reprise",
            "Moins d'impôts jusqu'à 4 000 euros de revenus par mois",
            "Et jusqu’à 4 000 euros de revenus mensuels, on paiera moins d’impôts !",
            (
                f"En 2017, la déclaration disait : {q17(jlm, 'J’engagerai la révolution fiscale pour baisser les impôts pour toute personne gagnant moins de 4000 euros net par mois')}. "
                "Pour 2027, l'amendement déposé par le groupe LFI le 7 octobre 2026, au nom du programme de son candidat, propose un barème à quatorze tranches et affirme que les personnes gagnant moins de 4 000 euros nets par mois paieraient moins. L'amendement n'a pas été adopté."
            ),
            ["declaration-2017-melenchon", "an-amendement-2026-10-07-plf2027-316"],
        ),
        (
            jlm,
            "social",
            "smic",
            "modifiee",
            "Porter le Smic à 1 400 euros net",
            "Dès mon élection, le SMIC sera porté à 1 400 euros net",
            (
                f"En 2017, la déclaration disait : {q17(jlm, 'J’augmenterai le Smic de 175 euros net')}. "
                "Pour 2027, le programme du 6 novembre 2026 prévoit un Smic à 1 700 euros net."
            ),
            ["declaration-2017-melenchon", "aec-2026-11-06-economie-ch2", "lcp-2026-11-06-programme-melenchon"],
        ),
        (
            jlm,
            "institutions-participation",
            "institutions",
            "reprise",
            "Assemblée constituante, RIC et révocation des élus",
            "Il est temps de convoquer une Assemblée Constituante et de lui confier le pouvoir de fixer de nouvelles règles démocratiques comme le droit au référendum d’initiative citoyenne ou le droit de révoquer un élu en cours de mandat.",
            (
                f"En 2017, la déclaration disait : {q17(jlm, 'Aussitôt élu, je convoquerai une Assemblée constituante pour écrire une nouvelle Constitution.')} "
                "Pour 2027, le programme du 6 novembre 2026 prévoit un référendum pour engager le processus constituant et un référendum d'initiative citoyenne permettant de révoquer des élus."
            ),
            ["declaration-2017-melenchon", "aec-2026-11-06-6e-ch1", "lcp-2026-11-06-programme-melenchon"],
        ),
        # Éric Zemmour
        (
            ez,
            "retraites",
            "retraites",
            "non_documente",
            "Revaloriser les petites retraites inférieures à 1 300 euros",
            "Revaloriser jusqu’à 600€/an les petites retraites inférieures à 1300€ en les exonérant totalement de CSG et CRDS",
            "Pour 2027, rien de retrouvé sur les petites retraites au 22 décembre 2026. Ses « priorités » prévoient de supprimer la CSG « pour tous les actifs » ; son simulateur ne compte, pour un retraité, que les baisses de taxes sur le carburant et l'électricité.",
            ["ericzemmour-priorites", "ericzemmour-simulateur"],
        ),
        (
            ez,
            "ecologie-energie",
            "energie",
            "non_documente",
            "Interdire tout nouveau projet d'éoliennes",
            "Interdire tout nouveau projet d’éoliennes",
            "Pour 2027, rien de retrouvé sur les éoliennes au 22 décembre 2026 : ni dans ses « priorités », ni dans les prises de position datées de 2026 relevées sur ce site.",
            ["ericzemmour-priorites"],
        ),
        (
            ez,
            "immigration",
            "immigration",
            "reprise",
            "Mettre fin à l'immigration",
            "je veux réussir ce qu’aucun politicien n’a tenté, ni même osé envisager réellement : mettre fin à l’immigration, rétablir l’ordre et baisser les impôts.",
            "Pour 2027, ses « priorités » prévoient d'arrêter l'immigration légale et illégale, et ajoutent l'objectif d'une « immigration négative » avec la « remigration » (deux millions d'immigrés en moins en cinq ans, annoncé le 10 novembre 2026).",
            ["ericzemmour-priorites", "sudradio-afp-2026-11-10-zemmour-candidature"],
        ),
        (
            ez,
            "fiscalite-budget",
            "fiscalite",
            "non_documente",
            "Exonérer les heures supplémentaires d'impôts et de charges",
            "Exonérer d’impôts et de charges les heures supplémentaires",
            "Pour 2027, rien de retrouvé sur les heures supplémentaires au 22 décembre 2026. Ses « priorités » prévoient la suppression de la CSG, une baisse des taxes sur les carburants et la fin des droits de succession et de l'impôt sur la fortune.",
            ["ericzemmour-priorites", "ericzemmour-simulateur"],
        ),
        (
            ez,
            "social",
            "salaires",
            "modifiee",
            "Augmenter le salaire net sous 2 000 euros",
            "Augmenter le salaire net des salariés, fonctionnaires, indépendants touchant - de 2000€/mois, jusqu’à un 13ème mois supplémentaire",
            "Pour 2027, ses « priorités » (page non datée, lue le 22 décembre 2026) annoncent « 10 % de hausse de revenus pour tous les actifs avec la suppression de la CSG » : la mesure ne vise plus seulement les revenus inférieurs à 2 000 euros par mois.",
            ["ericzemmour-priorites", "ericzemmour-simulateur"],
        ),
    ]
    entrees = []
    for candidat, theme, court, sort, titre, promesse, texte, sources in liste:
        entrees.append(
            {
                "chemin": CONTENT / "entrees" / candidat / f"{court}-promesse-2022.yaml",
                "donnees": {
                    "candidat": candidat,
                    "theme": theme,
                    "rubrique": "promesse",
                    "nature": "position",
                    "type_promesse": "non_testee",
                    "sort_2027": sort,
                    "titre": titre,
                    "promesse": {"texte": cite(2022, candidat, promesse), "date": "2022-04", "contexte": A_2022},
                    "texte": texte,
                    # The entry is the 2022 promise; the dates of what came after are written in the text.
                    "date": "2022-04",
                    "sources": [f"declaration-2022-{candidat}", *sources],
                },
            }
        )
    return entrees


def ecrire(chemin: Path, donnees: dict) -> None:
    chemin.write_text(yaml.safe_dump(donnees, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")


def main() -> None:
    entrees = promesses()  # every quote is checked here, before anything is written
    manquantes = [
        s
        for e in entrees
        for s in e["donnees"]["sources"]
        if s not in SOURCES and not (CONTENT / "sources" / f"{s}.yaml").exists()
    ]
    if manquantes:
        raise SystemExit(f"sources inconnues : {sorted(set(manquantes))}")
    for ident, donnees in SOURCES.items():
        ecrire(CONTENT / "sources" / f"{ident}.yaml", donnees)
    for e in entrees:
        ecrire(e["chemin"], e["donnees"])
    print(f"{len(entrees)} promesses et {len(SOURCES)} sources écrites")


if __name__ == "__main__":
    main()
