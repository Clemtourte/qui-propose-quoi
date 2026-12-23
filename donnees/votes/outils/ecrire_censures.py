"""Write content/scrutins/*.yaml for the censure and confidence votes of manifeste-censures.yaml.

Run from the repository root: uv run python donnees/votes/outils/ecrire_censures.py
Reads releves/censures.json (official pages, cross-checked with the dump by collecte_censures.py) and checks every
motion against the Assemblée's official lists (49.2 and 49.3, cached in pages/): vote date, targeted government,
text, votes needed and votes obtained must all be found in the same row. Existing source files are kept.
"""

import json
import re

import yaml
from ecrire_noyau import (
    AUJOURDHUI,
    CANDIDATS_AN,
    SCRUTINS,
    SOURCES,
    VOTES,
    depute,
    ecart,
    ecrire,
    groupes_an,
    propre,
    totaux_an,
)

RECAP_492 = (
    "https://www.assemblee-nationale.fr/dyn/engagements_responsabilite-motions_censures/motions-de-censure-depuis-1958"
)
RECAP_493 = "https://www.assemblee-nationale.fr/dyn/decouvrir-l-assemblee/engagements-de-responsabilite-du-gouvernement-et-motions-de-censure-depuis-1958"
SRC_492 = "an-recapitulatif-motions-censure-49-2"
SRC_493 = "an-recapitulatif-motions-censure-49-3"

# Source ids already in the register (bilan entries replaced by these lines), and press kept with them.
SOURCES_EXISTANTES = {
    "an-15-2707": "an-scrutin-15-2707-censure-2020-03-03",
    "an-16-1240": "an-scrutin-16-1240-censure-2023-03-20",
    "an-16-1241": "an-scrutin-16-1241-censure-2023-03-20-rn",
}
EXTRAS = {
    "an-15-2707": ["franceinfo-2020-02-29-philippe-49-3"],
    "an-16-1240": ["europe1-2023-03-20-motions-censure-retraites"],
    "an-16-1241": ["europe1-2023-03-20-motions-censure-retraites"],
}

# id → (short title, texte key, theme or None, words that must be in the official row: object or bill)
FICHES = {
    "an-15-1114": (
        "Censure du gouvernement Philippe (« dysfonctionnements graves au sommet de l'État »)",
        "censure-2018-07",
        None,
        "Dysfonctionnements graves",
    ),
    "an-15-1115": (
        "Censure du gouvernement Philippe (« dysfonctionnements graves au sommet de l'État »)",
        "censure-2018-07",
        None,
        "Dysfonctionnements graves",
    ),
    "an-15-1573": (
        "Censure du gouvernement Philippe (politique générale)",
        "censure-2018-12",
        None,
        "Politique générale",
    ),
    "an-15-2707": (
        "Censure après le 49.3 sur le système universel de retraite",
        "retraites-2020",
        "retraites",
        "système universel de retraite",
    ),
    "an-16-1": ("Censure du gouvernement Borne (politique générale)", "censure-2022-07", None, "Politique générale"),
    "an-16-358": (
        "Censure après le 49.3 sur le budget de l'État pour 2023 (première partie)",
        "plf-2023",
        "fiscalite-budget",
        "Projet de loi de Finances pour 2023 (1ère partie)",
    ),
    "an-16-359": (
        "Censure après le 49.3 sur le budget de l'État pour 2023 (première partie)",
        "plf-2023",
        "fiscalite-budget",
        "Projet de loi de Finances pour 2023 (1ère partie)",
    ),
    "an-16-1097": ("Censure du gouvernement Borne", "censure-2023-02", None, None),
    "an-16-1240": (
        "Censure après le 49.3 sur la réforme des retraites",
        "retraites-2023",
        "retraites",
        "rectificative de la sécurité sociale pour 2023",
    ),
    "an-16-1241": (
        "Censure après le 49.3 sur la réforme des retraites",
        "retraites-2023",
        "retraites",
        "rectificative de la sécurité sociale pour 2023",
    ),
    "an-16-2798": (
        "Censure après le 49.3 sur le budget de l'État pour 2024 (première partie)",
        "plf-2024",
        "fiscalite-budget",
        "Projet de loi de finances pour 2024 (1ère partie)",
    ),
    "an-16-2799": (
        "Censure après le 49.3 sur le budget de l'État pour 2024 (première partie)",
        "plf-2024",
        "fiscalite-budget",
        "Projet de loi de finances pour 2024 (1ère partie)",
    ),
    "an-16-3335": ("Censure du gouvernement Attal (politique générale)", "censure-2024-02", None, "Politique générale"),
    "an-16-4021": ("Censure du gouvernement Attal (politique générale)", "censure-2024-06", None, "Politique générale"),
    "an-17-1": ("Censure du gouvernement Barnier (politique générale)", "censure-2024-10", None, "Politique générale"),
    "an-17-519": (
        "Censure du gouvernement Barnier après le 49.3 sur le budget de la Sécurité sociale pour 2025",
        "plfss-2025",
        "fiscalite-budget",
        "sécurité sociale pour 2025 (ensemble du texte)",
    ),
    "an-17-526": ("Censure du gouvernement Bayrou (politique générale)", "censure-2025-01", None, "Politique générale"),
    "an-17-3054": ("Confiance refusée au gouvernement Bayrou", "confiance-2025-09", None, None),
    "an-17-3058": (
        "Censure du gouvernement Lecornu (politique générale)",
        "censure-2025-10",
        None,
        "Politique générale",
    ),
    "an-17-3059": (
        "Censure du gouvernement Lecornu (politique générale)",
        "censure-2025-10",
        None,
        "Politique générale",
    ),
    "an-17-4987": (
        "Censure du gouvernement Lecornu (« Mercosur et budget »)",
        "censure-2026-01",
        None,
        "Mercosur et budget",
    ),
    "an-17-5154": (
        "Censure après le 49.3 sur le budget de l'État pour 2026 (première partie, nouvelle lecture)",
        "plf-2026",
        "fiscalite-budget",
        "finances pour 2026 (première partie) - Nouvelle lecture",
    ),
    "an-17-5155": (
        "Censure après le 49.3 sur le budget de l'État pour 2026 (première partie, nouvelle lecture)",
        "plf-2026",
        "fiscalite-budget",
        "finances pour 2026 (première partie) - Nouvelle lecture",
    ),
    "an-17-10419": (
        "Censure après le 49.3 sur le budget de la Sécurité sociale pour 2027 (première partie, nouvelle lecture)",
        "plfss-2027",
        "fiscalite-budget",
        "sécurité sociale pour 2027 (article liminaire et première partie) - Nouvelle lecture",
    ),
}

# Official list printing another count than the scrutin page: id → count printed in the list. The page (sum of its
# groups included) is kept, and the gap is written in the note.
ECARTS_LISTE = {"an-15-1115": 59}
# Motions whose row in the official list has no counts yet (checked on government and text only).
SANS_COMPTE_LISTE = {"an-17-10419"}

# Candidates named in the title of the motion they tabled.
DEPOSANTS = {"Marine Le Pen": "le-pen", "Jean-Luc Mélenchon": "melenchon"}


def ministre(candidat: str, jour: str) -> bool:
    """In the government on that day (a minister keeps the seat for a month but does not vote)?"""
    p = yaml.safe_load((VOTES.parents[1] / "content" / "parcours" / f"{candidat}.yaml").read_text(encoding="utf-8"))
    return any(str(g["debut"]) <= jour and ("fin" not in g or jour <= str(g["fin"])) for g in p.get("gouvernement", []))


def recap(url: str) -> list[str]:
    from an_scrutin import page

    return [x.replace("\xa0", " ") for x in page(url)]


def verifier_ligne(
    L: list[str], jour: str, gouvernement: str, mot: str | None, requis: int | None, pour: int | None
) -> None:
    """The official list must hold, around one occurrence of the vote date, the government, the words, and both counts."""
    j, m, a = jour[8:10], jour[5:7], jour[:4]
    dates = {f"{j}.{m}.{a}", f"{int(j)}.{m}.{a}"}
    for i, x in enumerate(L):
        if x not in dates:
            continue
        fen = L[max(0, i - 12) : i + 12]
        texte = " ".join(fen)
        if (
            gouvernement in texte
            and (not mot or mot.lower() in texte.lower())
            and (requis is None or str(requis) in fen)
            and (pour is None or str(pour) in fen)
        ):
            return
    raise AssertionError(f"ligne officielle introuvable : {jour} {gouvernement} {mot} {requis} {pour}")


def source(ident: str, url: str, titre: str, publie: str, note: str | None = None) -> None:
    f = SOURCES / f"{ident}.yaml"
    if f.exists():
        return
    d = {
        "url": url,
        "titre": titre,
        "media": "Assemblée nationale",
        "date_publication": publie,
        "date_consultation": AUJOURDHUI,
        "type": "primaire",
    }
    if note:
        d["note"] = note
    f.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")


def main() -> None:
    releve = json.loads((VOTES / "releves" / "censures.json").read_text(encoding="utf-8"))
    index = {}
    for leg in ("15", "16", "17"):
        for line in (VOTES / "index" / f"an-{leg}.csv").read_text(encoding="utf-8").splitlines()[1:]:
            c = line.split(",")
            index[f"an-{c[0]}-{c[1]}"] = int(c[7])  # votes needed, cross-checked against the official list
    L2, L3 = recap(RECAP_492), recap(RECAP_493)
    source(
        SRC_492,
        RECAP_492,
        "Motions de censure depuis 1958 (article 49, alinéa 2 de la Constitution)",
        "2026-01-15",
        "Liste officielle : auteurs, objet, gouvernement visé, majorité requise et voix obtenues.",
    )
    source(
        SRC_493,
        RECAP_493,
        "Engagements de responsabilité du Gouvernement et motions de censure depuis 1958 (article 49, alinéa 3)",
        "2026-12-17",
        "Liste officielle : gouvernement, projet de loi, dates, suffrages requis et obtenus.",
    )
    for ident, r in releve.items():
        _, leg, num = ident.split("-")
        man = r["manifeste"]
        jour = str(man["date"])
        titre, texte, theme, mot = FICHES[ident]
        intitule = propre(re.sub(r"^Scrutin public n\W*\d+ ", "", r["titre"]))
        confiance = "politique générale du Gouvernement" in intitule
        sid = SOURCES_EXISTANTES.get(ident, f"an-scrutin-{leg}-{num}-{'confiance' if confiance else 'censure'}")
        source(sid, r["url"], f"Scrutin public n° {num} {intitule}", jour)
        tot, maj = totaux_an(r["totaux"])
        groupes = groupes_an(r)
        sources = [sid]
        if not confiance:
            alinea3 = "alinéa 3" in intitule
            if ident in SANS_COMPTE_LISTE:
                verifier_ligne(L3 if alinea3 else L2, jour, man["gouvernement"], mot, None, None)
                maj = "non indiquée sur la page du scrutin ni encore dans la liste officielle des motions de censure"
            else:
                requis = index[ident]
                verifier_ligne(
                    L3 if alinea3 else L2, jour, man["gouvernement"], mot, requis, ECARTS_LISTE.get(ident, tot["pour"])
                )
                tot["requis"] = requis
                maj = f"majorité des membres composant l'Assemblée ({requis}), d'après la liste officielle des motions de censure"
            sources.append(SRC_493 if alinea3 else SRC_492)
        votes = {}
        for nom, c in r["candidats"].items():
            votes[CANDIDATS_AN[nom]] = {"position": c["position"], "groupe": c["groupe"]}
        for cand in CANDIDATS_AN.values():
            if cand not in votes and depute(cand, jour) and not ministre(cand, jour):
                votes[cand] = {"position": "absent"}
        deposants = re.search(r"Constitution,? par (.+?)\.?$", intitule)
        for nom, cand in DEPOSANTS.items():
            if deposants and nom in deposants.group(1):
                votes.setdefault(cand, {}).update(porteur="auteur", sources=[sid])
        ecrire(
            ident,
            {
                "assemblee": "an",
                "legislature": int(leg),
                "numero": int(num),
                "date": jour,
                "titre": titre,
                "intitule": intitule,
                "objet": "confiance" if confiance else "motion_censure",
                "rang": "censure",
                "candidats": man.get("pour_candidats"),
                "texte": texte,
                "theme": theme,
                "initiative": "gouvernement" if confiance else "parlementaire",
                "gouvernement": man["gouvernement"],
                "deposants": None
                if confiance
                else re.sub(r" de l'Assemblée$", "", deposants.group(1)).replace("CIotti", "Ciotti"),
                "equivalent_senat": None,
                "ecart_imprime": True if ecart(tot, groupes) else None,
                "majorite_requise": maj,
                "resultat": "adopte" if re.search(r"a adopté", r["resultat"]) else "rejete",
                "totaux": tot,
                "groupes": groupes,
                "votes": votes,
                "note": " ".join(
                    n
                    for n in (
                        "Sur une motion de censure, seuls les votes pour sont recensés : ni vote contre, ni abstention."
                        if not confiance
                        else None,
                        "Le Sénat ne vote pas les motions de censure."
                        if not confiance
                        else "Le Sénat ne vote pas la confiance au gouvernement.",
                        ecart(tot, groupes),
                        (
                            f"La liste officielle des motions de censure indique {ECARTS_LISTE[ident]} voix ; la page du "
                            f"scrutin en donne {tot['pour']}, comme la somme de ses groupes : ce chiffre est retenu."
                        )
                        if ident in ECARTS_LISTE
                        else None,
                    )
                    if n
                ),
                "sources": [*sources, *EXTRAS.get(ident, [])],
            },
        )
        print(ident, man["gouvernement"], tot, {k: v.get("position") for k, v in votes.items()})
    print(len(list(SCRUTINS.glob("an-*.yaml"))), "scrutins AN au total")


if __name__ == "__main__":
    main()
