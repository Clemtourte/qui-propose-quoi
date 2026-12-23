"""Collect the scrutins of manifeste-censures.yaml into releves/censures.json.

Run from this folder: uv run python collecte_censures.py
For each scrutin: the official page is read (and cached in pages/), its per-group counts are summed against its own
totals, then compared group by group with the open data dump, and each candidate deputy's position on the page is
compared with the dump's nominative lists. Every gap is printed. The dump is a cross-check only, never a cited source.
"""

import json
import zipfile
from pathlib import Path

import an_scrutin as a
import yaml

ICI = Path(__file__).resolve().parent
RACINE = ICI.parent
NOMS_AN = ["Marine Le Pen", "Jean-Luc Mélenchon", "Gabriel Attal"]
ACTEURS = {"PA720614": "Marine Le Pen", "PA2150": "Jean-Luc Mélenchon", "PA722190": "Gabriel Attal"}
CLES = {"pours": "pour", "contres": "contre", "abstentions": "abstention", "nonVotants": "non_votant"}


def dump(leg: str, num: str) -> dict:
    """Per-group counts and the candidates' positions, from the open data dump of the legislature."""
    with zipfile.ZipFile(RACINE / "dumps" / f"an-{leg}-scrutins.json.zip") as z:
        s = json.loads(z.read(f"json/VTANR5L{leg}V{num}.json"))["scrutin"]
    groupes, candidats = [], {}
    for g in s["ventilationVotes"]["organe"]["groupes"]["groupe"]:
        d = g["vote"]["decompteVoix"]
        groupes.append(
            {
                "membres": int(g["nombreMembresGroupe"]),
                "pour": int(d["pour"]),
                "contre": int(d["contre"]),
                "abstention": int(d["abstentions"]),
            }
        )
        for cle, pos in CLES.items():
            v = (g["vote"]["decompteNominatif"] or {}).get(cle)
            votants = (v or {}).get("votant") or []
            if isinstance(votants, dict):
                votants = [votants]
            for x in votants:
                if x["acteurRef"] in ACTEURS:
                    candidats[ACTEURS[x["acteurRef"]]] = pos
    return {"groupes": groupes, "candidats": candidats, "pour": int(s["syntheseVote"]["decompte"]["pour"])}


def main() -> None:
    m = yaml.safe_load((RACINE / "manifeste-censures.yaml").read_text(encoding="utf-8"))
    items = [{**x, "pour_candidats": None} for x in m["commun"]]
    items += [{**x, "pour_candidats": [c]} for c, xs in m["candidats"].items() for x in xs]
    out = {}
    for it in items:
        _, leg, num = it["id"].split("-")
        r = a.analyse(leg, num, NOMS_AN)
        d = dump(leg, num)
        t = r["totaux"]
        pour = next((v for k, v in t.items() if k.startswith("Pour")), None)
        somme = sum(g.get("pour", 0) for g in r["groupes"])
        cle_page = sorted(
            (g["membres"], g.get("pour", 0), g.get("contre", 0), g.get("abstention", 0)) for g in r["groupes"]
        )
        cle_dump = sorted((g["membres"], g["pour"], g["contre"], g["abstention"]) for g in d["groupes"])
        cand_page = {k: v["position"] for k, v in r["candidats"].items()}
        ecarts = []
        if somme != pour:
            ecarts.append(f"somme des groupes {somme} ≠ total {pour}")
        if pour != d["pour"]:
            ecarts.append(f"total page {pour} ≠ dump {d['pour']}")
        if cle_page != cle_dump:
            ecarts.append("groupes page ≠ dump")
        if cand_page != d["candidats"]:
            ecarts.append(f"candidats page {cand_page} ≠ dump {d['candidats']}")
        print(it["id"], r["seance"], "ok" if not ecarts else "ÉCART " + " ; ".join(ecarts), cand_page)
        out[it["id"]] = {**r, "manifeste": it, "ecarts": ecarts}
    (RACINE / "releves" / "censures.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
