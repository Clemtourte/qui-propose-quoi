"""Write content/scrutins/*.yaml and their content/sources/*.yaml from releves/noyau.json and the cached Congrès text.

Run from the repository root: uv run python donnees/votes/outils/ecrire_noyau.py
Existing source files are kept (never overwritten); scrutin files are rewritten.
"""

import json
import re
from datetime import date
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[3]
VOTES = RACINE / "donnees" / "votes"
SCRUTINS = RACINE / "content" / "scrutins"
SOURCES = RACINE / "content" / "sources"
AUJOURDHUI = date.today().isoformat()

CANDIDATS_AN = {"Marine Le Pen": "le-pen", "Jean-Luc Mélenchon": "melenchon", "Gabriel Attal": "attal"}

# texte → short title, theme
TEXTES = {
    "confiance-vie-politique": ("Loi organique pour la confiance dans la vie politique", "transparence-probite"),
    "ordonnances-travail-2017": ("Habilitation à réformer le code du travail par ordonnances", "social"),
    "plf-2018": ("Budget de l'État pour 2018", "fiscalite-budget"),
    "elan": ("Loi ELAN (logement, aménagement, numérique)", "logement"),
    "ecole-confiance": ("Loi pour une école de la confiance", "education"),
    "urgence-covid": ("Loi d'urgence pour faire face à l'épidémie de covid-19", "sante"),
    "securite-globale": ("Loi « sécurité globale »", "securite-justice"),
    "principes-republique": ("Loi confortant le respect des principes de la République", "securite-justice"),
    "climat-resilience": ("Loi « climat et résilience »", "ecologie-energie"),
    "confiance-justice": ("Loi pour la confiance dans l'institution judiciaire", "securite-justice"),
    "bioethique": ("Loi de bioéthique", "sante"),
    "nucleaire": ("Accélération des procédures pour les nouvelles centrales nucléaires", "ecologie-energie"),
    "lpm-2024-2030": ("Loi de programmation militaire 2024-2030", "europe-defense"),
    "plein-emploi": ("Loi pour le plein emploi", "social"),
    "immigration-2023": ("Loi immigration de 2023", "immigration"),
    "ivg-constitution": ("Liberté de recourir à l'IVG inscrite dans la Constitution", "sante"),
    "ukraine-accord-securite": ("Accord de sécurité franco-ukrainien (déclaration du Gouvernement)", "ukraine-russie"),
    "narcotrafic": ("Loi contre le narcotrafic", "securite-justice"),
    "justice-mineurs": ("Loi sur la justice des mineurs", "securite-justice"),
    "suspension-retraites": (
        "Suspension de la réforme des retraites de 2023 (article 45 bis du PLFSS 2026)",
        "retraites",
    ),
    "presomption-legitime-defense": ("Présomption de légitime défense des forces de l'ordre", "securite-justice"),
    "aide-a-mourir": ("Aide à mourir", "sante"),
}

# Source ids already in the register, kept as they are.
SOURCES_EXISTANTES = {
    "an-17-1473": "an-scrutin-17-1473-narcotrafic-2025-04-29",
    "an-17-1624": "an-scrutin-17-1624-justice-mineurs-2025-05-13",
    "an-17-3684": "an-scrutin-17-3684-suspension-retraites",
    "an-17-7987": "an-scrutin-17-7987-presomption-2026-07-07",
}

# Extra sources and notes, per scrutin (taken over from the bilan entries this replaces).
EXTRAS = {
    "an-17-3684": (
        ["publicsenat-2025-11-12-suspension-retraites"],
        (
            "L'article suspend jusqu'au 1er janvier 2028 le relèvement de l'âge légal prévu par la réforme de 2023. "
            "Vote sur un article, retenu par exception à la règle du vote sur l'ensemble : il porte sur la seule suspension."
        ),
    ),
    "an-17-7987": (
        ["lcp-2026-07-07-presomption-usage-arme"],
        "La version adoptée en première lecture prévoit une « présomption d'usage légitime de l'arme ».",
    ),
}

# Role of a candidate on the text, with its source.
PORTEURS = {
    ("an-17-1624", "attal"): ("auteur", "an-dossier-17-justice-mineurs"),
    ("an-16-3461", "attal"): ("premier_ministre", "an-compte-rendu-2024-03-12-declaration-ukraine"),
}

OBJETS = {
    "an-17-3684": "article",
    "an-16-3461": "declaration",
    "senat-2023-155": "declaration",
    "senat-2020-136": "motion_rejet",
    "senat-2025-328": "motion_rejet",
}


def propre(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip().rstrip(".")


def lecture(intitule: str) -> str | None:
    for m in reversed(re.findall(r"\(([^()]*)\)", intitule)):
        if "lecture" in m or "commission mixte" in m:
            return m
    if "commission mixte paritaire" in intitule:
        return "texte de la commission mixte paritaire"
    if "nouvelle lecture" in intitule:
        return "nouvelle lecture"
    return None


def initiative(intitule: str) -> str | None:
    if "proposition de loi" in intitule:
        return "parlementaire"
    if "projet de loi" in intitule or "déclaration du Gouvernement" in intitule:
        return "gouvernement"
    return None


def depute(candidat: str, jour: str) -> bool:
    """Was the candidate a deputy on that day, according to content/parcours/<candidat>.yaml?"""
    p = yaml.safe_load((RACINE / "content" / "parcours" / f"{candidat}.yaml").read_text(encoding="utf-8"))
    return any(
        m["assemblee"] == "an" and str(m["debut"]) <= jour and ("fin" not in m or jour <= str(m["fin"]))
        for m in p.get("mandats", [])
    )


def source(ident: str, url: str, titre: str, publie: str, note: str | None = None) -> None:
    f = SOURCES / f"{ident}.yaml"
    if f.exists():
        return
    d = {
        "url": url,
        "titre": titre,
        "media": "Assemblée nationale" if "assemblee" in url else "Sénat",
        "date_publication": publie,
        "date_consultation": AUJOURDHUI,
        "type": "primaire",
    }
    if note:
        d["note"] = note
    f.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")


def ecrire(ident: str, d: dict) -> None:
    # None means "no value", except for equivalent_senat, where null says the Senate held no vote on it.
    d = {k: v for k, v in d.items() if v is not None or (k == "equivalent_senat" and d.get("rang") == "censure")}
    (SCRUTINS / f"{ident}.yaml").write_text(
        yaml.safe_dump(d, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8"
    )


def groupes_an(r: dict) -> list[dict]:
    return [
        {
            "nom": g["nom"],
            "membres": g["membres"],
            **{p: g.get(p, 0) for p in ("pour", "contre", "abstention", "non_votant")},
        }
        for g in r["groupes"]
    ]


def totaux_an(t: dict) -> tuple[dict, str]:
    get = lambda debut: next((v for k, v in t.items() if k.startswith(debut)), None)
    tot = {
        "votants": get("Nombre de votants"),
        "exprimes": get("Nombre de suffrages"),
        "pour": get("Pour"),
        "contre": get("Contre"),
        "abstention": get("Abstention"),
    }
    maj = next(((k, v) for k, v in t.items() if k.startswith("Majorit")), None)
    return {k: v for k, v in tot.items() if v is not None}, (
        f"{maj[0][0].lower()}{maj[0][1:]} ({maj[1]})".replace("membres composants composant", "membres composant")
        if maj
        else "non indiquée sur la page du scrutin"
    )


def ecart(tot: dict, groupes: list[dict]) -> str | None:
    diffs = []
    for p, mot in (("pour", "pour"), ("contre", "contre"), ("abstention", "abstentions")):
        s = sum(g[p] for g in groupes)
        if p in tot and s != tot[p]:
            diffs.append(f"{mot} : {s} par groupe, {tot[p]} au total")
    return (
        ("Écart imprimé sur la page officielle entre les groupes et le total (" + " ; ".join(diffs) + ").")
        if diffs
        else None
    )


def main() -> None:
    SCRUTINS.mkdir(exist_ok=True)
    releve = json.loads((VOTES / "releves" / "noyau.json").read_text(encoding="utf-8"))
    manifeste = (VOTES / "manifeste-noyau.yaml").read_text(encoding="utf-8")
    eqs = dict(re.findall(r"\{ id: ([\w-]+), date: [\d-]+, texte: [\w-]+, senat: ([\w-]+) \}", manifeste))

    # Senate
    for ident, r in releve["senat"].items():
        texte = r["texte"]
        titre, theme = TEXTES[texte]
        sid = f"senat-scrutin-{r['session']}-{r['numero']}-{texte}"
        intitule = propre(r["titre"])
        source(
            sid, r["url"], f"Scrutin n° {r['numero']} (session {r['session']}-{r['session'] + 1}) {intitule}", r["date"]
        )
        t = r["totaux"]
        ab = next((v for k, v in t.items() if k.startswith("Abstention")), None)
        groupes = [
            {
                "nom": re.sub(r"^Groupe ", "", g["nom"]),
                "membres": g["membres"],
                **{p: g.get(p, 0) for p in ("pour", "contre", "abstention", "non_votant")},
            }
            for g in r["groupes"]
        ]
        tot = {
            "votants": t["votants"],
            "exprimes": t["suffrages exprimés"],
            "pour": t["pour"],
            "contre": t["contre"],
            "abstention": ab,
        }
        c = r["candidats"]["Retailleau"]
        assert c["position"] in ("pour", "contre", "abstention", "non_votant") and not c.get("incoherence"), (ident, c)
        ecrire(
            ident,
            {
                "assemblee": "senat",
                "legislature": r["session"],
                "numero": r["numero"],
                "date": r["date"],
                "titre": titre,
                "intitule": intitule,
                "objet": OBJETS.get(ident, "ensemble"),
                "lecture": lecture(intitule),
                "rang": "noyau",
                "texte": texte,
                "theme": theme,
                "initiative": initiative(intitule),
                "majorite_requise": "non indiquée sur la page du scrutin",
                "resultat": "adopte" if "a adopté" in r["resultat"] else "rejete",
                "totaux": {k: v for k, v in tot.items() if v is not None},
                "groupes": groupes,
                "votes": {"retailleau": {"position": c["position"], "groupe": re.sub(r"^Groupe ", "", c["groupe"])}},
                "ecart_imprime": True if ecart(tot, groupes) else None,
                "note": ecart(tot, groupes),
                "sources": [sid],
            },
        )

    # Assemblée
    for ident, r in releve["an"].items():
        _, leg, num = ident.split("-")
        texte = r["texte"]
        titre, theme = TEXTES[texte]
        sid = SOURCES_EXISTANTES.get(ident, f"an-scrutin-{leg}-{num}-{texte}")
        intitule = propre(re.sub(r"^Scrutin public n\W*\d+ ", "", r["titre"]))
        source(sid, r["url"], f"Scrutin public n° {num} {intitule}", r["date"])
        tot, maj = totaux_an(r["totaux"])
        groupes = groupes_an(r)
        votes = {}
        for nom, c in r["candidats"].items():
            votes[CANDIDATS_AN[nom]] = {"position": c["position"], "groupe": c["groupe"]}
        # A deputy at the date who is not in the analysis: the page lists no absentees, so the record says « absent ».
        for cand in CANDIDATS_AN.values():
            if cand not in votes and depute(cand, r["date"]):
                votes[cand] = {"position": "absent"}
        extra_src, extra_note = EXTRAS.get(ident, ([], None))
        for (sc, cand), (role, src) in PORTEURS.items():
            if sc == ident:
                votes.setdefault(cand, {}).update(porteur=role, sources=[src])
        notes = [n for n in (extra_note, ecart(tot, groupes)) if n]
        eq = eqs.get(ident)
        ecrire(
            ident,
            {
                "assemblee": "an",
                "legislature": int(leg),
                "numero": int(num),
                "date": r["date"],
                "titre": titre,
                "intitule": intitule,
                "objet": OBJETS.get(ident, "ensemble"),
                "lecture": lecture(intitule),
                "rang": "noyau",
                "texte": texte,
                "theme": theme,
                "initiative": initiative(intitule),
                "equivalent_senat": eq if eq and eq.startswith("senat-") else None,
                "majorite_requise": maj,
                "resultat": "adopte" if re.search(r"a adopté|a approuvé", r["resultat"]) else "rejete",
                "totaux": tot,
                "groupes": groupes,
                "votes": votes,
                "ecart_imprime": True if ecart(tot, groupes) else None,
                "note": " ".join(notes) or None,
                "sources": [sid, *extra_src],
            },
        )

    # Congrès (cached text of the official PDF)
    pdf = next((VOTES / "pages").glob("*congres_2024*"))
    L = pdf.read_text(encoding="utf-8").split("\n")[3:]
    i = next(k for k, x in enumerate(L) if x.startswith("I - ASSEMBL"))
    j = next(k for k, x in enumerate(L) if k > i and x.startswith("Sénateurs non inscrits"))
    texte = re.sub(r"\s+", " ", " ".join(L[i : j + 1]))
    milieu = texte.index("II - SÉNAT")
    heads = list(re.finditer(r"(Groupe .+?|Deput[ée]s non inscrits|Sénateurs non inscrits) \((\d+)\)", texte))
    POS = {"pour": "pour", "contre": "contre", "abstention": "abstention", "non-votant(s)": "non_votant"}
    groupes = []
    for k, h in enumerate(heads):
        seg = texte[h.end() : heads[k + 1].start() if k + 1 < len(heads) else len(texte)]
        g = {
            "nom": re.sub(r"^Groupe ", "", h.group(1)).replace("Deputés", "Députés"),
            "chambre": "an" if h.start() < milieu else "senat",
            "membres": int(h.group(2)),
            "pour": 0,
            "contre": 0,
            "abstention": 0,
            "non_votant": 0,
        }
        for m in re.finditer(r"(Pour|POUR|Contre|CONTRE|Abstention|ABSTENTION|Non-votant\(s\)) : (\d+)", seg):
            g[POS[m.group(1).lower()]] = int(m.group(2))
        groupes.append(g)
        for nom, cand in (("Mme Marine Le Pen", "le-pen"), ("M. Bruno Retailleau", "retailleau")):
            p = seg.find(nom)
            if p >= 0:
                lab = list(re.finditer(r"(Pour|POUR|Contre|CONTRE|Abstention|ABSTENTION|Non-votant\(s\)) :", seg[:p]))[
                    -1
                ]
                g.setdefault("_votes", {})[cand] = POS[lab.group(1).lower()]
    tot = {"votants": 902, "exprimes": 852, "pour": 780, "contre": 72}
    assert re.search(
        r"Nombre de votants : [ .]*902 Nombre de suffrages exprimés : [ .]*852 Majorité requise : [ .]*512",
        re.sub(r"\s+", " ", " ".join(L)),
    )
    assert (sum(g["pour"] for g in groupes), sum(g["contre"] for g in groupes)) == (780, 72), [
        (g["nom"], g["pour"], g["contre"]) for g in groupes
    ]
    votes = {}
    for g in groupes:
        for cand, pos in g.pop("_votes", {}).items():
            votes[cand] = {"position": pos, "groupe": g["nom"]}
    ecrire(
        "congres-2024-03-04",
        {
            "assemblee": "congres",
            "legislature": 16,
            "date": "2024-03-04",
            "titre": TEXTES["ivg-constitution"][0],
            "intitule": "Sur le projet de loi constitutionnelle relatif à la liberté de recourir à l'interruption volontaire de grossesse",
            "objet": "ensemble",
            "rang": "noyau",
            "texte": "ivg-constitution",
            "theme": TEXTES["ivg-constitution"][1],
            "initiative": "gouvernement",
            "majorite_requise": "trois cinquièmes des suffrages exprimés (512)",
            "resultat": "adopte",
            "totaux": tot,
            "groupes": groupes,
            "votes": votes,
            "note": "Le Congrès réunit les députés et les sénateurs ; les groupes sont donnés pour chaque assemblée.",
            "sources": ["congres-2024-03-04-ivg-compte-rendu"],
        },
    )
    print(len(list(SCRUTINS.glob("*.yaml"))), "scrutins écrits ; Congrès :", votes)


if __name__ == "__main__":
    main()
