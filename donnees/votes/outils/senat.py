"""Senate scrutins: list a session, read one analysis.

python senat.py liste <session> [mot ...]        -> numbers, dates and titles of a session (October to September)
python senat.py voir <session> <n> [nom ...]     -> JSON: title, sitting, totals, groups, position of searched names
"""

import json
import re
import sys

import an_scrutin as a

MOIS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


def date_fr(s: str):
    m = re.search(r"(\d{1,2})(?:er)? (\w+) (\d{4})", s)
    if not m or m.group(2) not in MOIS:
        return None
    return f"{m.group(3)}-{MOIS.index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}"


def liste(session: str, mots: list[str]):
    L = a.page(f"https://www.senat.fr/scrutin-public/scr{session}.html")
    date = None
    out = []
    i = 0
    while i < len(L):
        x = L[i]
        d = date_fr(x) if re.fullmatch(r"\d{1,2}(?:er)? \w+ \d{4}", x) else None
        if d:
            date = d
        m = re.fullmatch(r"Scrutin N°(\d+)", x)
        if m:
            j = i + 1
            titre = []
            while j < len(L) and not L[j].startswith("consulter") and not re.fullmatch(r"Scrutin N°\d+", L[j]):
                titre.append(L[j])
                j += 1
            out.append((int(m.group(1)), date, " ".join(titre)))
            i = j
            continue
        i += 1
    # Date headers precede the scrutins of that day in the page: fix by carrying the next header backwards.
    for n, d, t in out:
        if not mots or all(w.lower() in t.lower() for w in mots):
            print(n, d, t[:230])


POS = {"Pour": "pour", "Contre": "contre", "Abstention": "abstention", "Abstentions": "abstention"}


def voir(session: str, n: str, noms: list[str]) -> dict:
    url = f"https://www.senat.fr/scrutin-public/{session}/scr{session}-{n}.html"
    L = a.page(url)
    i = next(i for i, x in enumerate(L) if x.startswith(f"Scrutin n°{n} - séance") and L[i + 1].startswith("sur "))
    res = {"url": url, "titre": L[i + 1], "seance": L[i], "date": date_fr(L[i])}
    k = next(k for k, x in enumerate(L) if x == "Résultat du scrutin")
    tot = {}
    j = k + 1
    res["resultat"] = L[j]
    j += 1
    while not L[j].startswith("Analyse par groupes"):
        if L[j].isdigit() and j + 1 < len(L):
            tot[L[j + 1].rstrip(" :")] = int(L[j])
        if L[j].endswith(":") and j + 1 < len(L) and L[j + 1].isdigit():
            tot[L[j].rstrip(" :")] = int(L[j + 1])
        j += 1
    res["totaux"] = tot
    texte = re.sub(r"\s+", " ", " ".join(L[j:]))
    g0 = texte.find("Ont voté pour")
    nominatif = texte[g0:] if g0 >= 0 else ""
    texte = texte[:g0] if g0 >= 0 else texte
    # Group headings as printed: « Groupe X : n sénateurs », and a few without « Groupe » (La République En Marche, 2017-2020).
    heads = list(
        re.finditer(
            r"((Groupe .+?|La République En Marche) : (\d+) sénateurs?|(Sénateurs ne figurant sur la liste d'aucun groupe) : (\d+))",
            texte,
        )
    )
    LAB = r"(Pour|Contre|Abstentions?|N'ont pas pris part au vote|N'a pas pris part au vote) :"
    groupes = []
    for idx, h in enumerate(heads):
        seg = texte[h.end() : heads[idx + 1].start() if idx + 1 < len(heads) else len(texte)]
        g = {"nom": h.group(2) or h.group(4), "membres": int(h.group(3) or h.group(5))}
        for m in re.finditer(LAB + r" (\d+)", seg):
            g.setdefault(POS.get(m.group(1), "non_votant"), int(m.group(2)))
        groupes.append(g)
        for nom in noms:
            k = seg.find(nom)
            if k >= 0:
                c = res.setdefault("candidats", {}).setdefault(nom, {})
                c["groupe"] = g["nom"]
                labs = list(re.finditer(LAB, seg[:k]))
                c["position_groupe"] = POS.get(labs[-1].group(1), "non_votant") if labs else None
    GLOB = {
        "Ont voté pour": "pour",
        "Ont voté contre": "contre",
        "Abstentions": "abstention",
        "Abstention": "abstention",
        "N'ont pas pris part au vote": "non_votant",
    }
    for nom in noms:
        k = nominatif.find(nom)
        c = res.setdefault("candidats", {}).setdefault(nom, {})
        if k < 0:
            c["position"] = "absent_des_listes"
            continue
        labs = list(
            re.finditer(r"(Ont voté pour|Ont voté contre|Abstentions?|N'ont pas pris part au vote)", nominatif[:k])
        )
        c["position"] = GLOB[labs[-1].group(1)]
        if c.get("position_groupe") and c["position_groupe"] != c["position"]:
            c["incoherence"] = True
    res["groupes"] = groupes
    return res


if __name__ == "__main__":
    if sys.argv[1] == "liste":
        liste(sys.argv[2], sys.argv[3:])
    else:
        print(json.dumps(voir(sys.argv[2], sys.argv[3], sys.argv[4:]), ensure_ascii=False, indent=1))
