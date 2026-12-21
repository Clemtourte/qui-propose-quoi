"""Index local des scrutins de l'Assemblée nationale, construit depuis les dumps open data.

Les dumps (data.assemblee-nationale.fr, un zip JSON par législature) sont dans
donnees/votes/dumps/, hors dépôt (taille) ; leur URL, leur date et leur empreinte
sont dans donnees/votes/dumps.md. L'index produit, lui, est versionné :
donnees/votes/index/an-<leg>.csv, une ligne par scrutin.

L'index sert à retrouver un identifiant officiel ; il n'est jamais cité. La source
publiée reste la page officielle du scrutin, ouverte et mise en cache par an_scrutin.py.

Usage : uv run python donnees/votes/outils/index_an.py
"""

import csv
import json
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DUMPS = RACINE / "dumps"
INDEX = RACINE / "index"
CHAMPS = [
    "legislature",
    "numero",
    "date",
    "type",
    "sort",
    "votants",
    "exprimes",
    "requis",
    "pour",
    "contre",
    "abstentions",
    "titre",
]


def lignes(zip_path: Path):
    with zipfile.ZipFile(zip_path) as z:
        for nom in z.namelist():
            if not nom.endswith(".json"):
                continue
            s = json.loads(z.read(nom))["scrutin"]
            synth = s["syntheseVote"]
            dec = synth["decompte"]
            yield {
                "legislature": s["legislature"],
                "numero": int(s["numero"]),
                "date": s["dateScrutin"],
                "type": s["typeVote"]["codeTypeVote"],
                "sort": s["sort"]["code"],
                "votants": synth["nombreVotants"],
                "exprimes": synth["suffragesExprimes"],
                "requis": synth["nbrSuffragesRequis"],
                "pour": dec["pour"],
                "contre": dec["contre"],
                "abstentions": dec["abstentions"],
                "titre": " ".join(s["titre"].split()),
            }


def main() -> None:
    INDEX.mkdir(exist_ok=True)
    for zp in sorted(DUMPS.glob("an-*-scrutins.json.zip")):
        leg = zp.name.split("-")[1]
        rows = sorted(lignes(zp), key=lambda r: r["numero"])
        out = INDEX / f"an-{leg}.csv"
        with out.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=CHAMPS)
            w.writeheader()
            w.writerows(rows)
        print(f"{out.name}: {len(rows)} scrutins")


if __name__ == "__main__":
    main()
