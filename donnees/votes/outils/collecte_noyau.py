"""Collect the scrutins of manifeste-noyau.yaml from their official pages (cached) into releves/noyau.json.

Run from this folder: python collecte_noyau.py
Checks that the group counts add up to the official totals and prints every gap.
"""

import json
import re
from pathlib import Path

import an_scrutin as a
import senat

ICI = Path(__file__).resolve().parent
NOMS_AN = ["Marine Le Pen", "Jean-Luc Mélenchon", "Gabriel Attal"]

manifeste = (ICI.parent / "manifeste-noyau.yaml").read_text(encoding="utf-8")
lignes = re.findall(r"\{ id: ([\w-]+), date: ([\d-]+), texte: ([\w-]+)(?:, senat: ([\w-]+))? \}", manifeste)

out = {"an": {}, "senat": {}}
for ident, date, texte, eq in lignes:
    if ident.startswith("an-"):
        _, leg, num = ident.split("-")
        r = a.analyse(leg, num, NOMS_AN)
        r.update(date=date, texte=texte)
        out["an"][ident] = r
        t = r["totaux"]
        pour = t.get("Pour l'adoption") or t.get("Pour l’adoption")
        somme = {p: sum(g.get(p, 0) for g in r["groupes"]) for p in ("pour", "contre", "abstention")}
        ecart = (somme["pour"], somme["contre"], somme["abstention"]) != (pour, t.get("Contre"), t.get("Abstention"))
        print(
            ident, r["seance"], "ÉCART" if ecart else "ok", somme, {k: v["position"] for k, v in r["candidats"].items()}
        )
    if eq and eq.startswith("senat-"):
        _, session, num = eq.split("-")
        s = senat.voir(session, num, ["Retailleau"])
        s.update(session=int(session), numero=int(num), texte=texte, pour_an=ident)
        out["senat"][eq] = s
        c = s.get("candidats", {}).get("Retailleau", {})
        print("   ", eq, s["date"], s["titre"][:60], c, "INCOHÉRENT" if c.get("incoherence") else "")

(ICI.parent / "releves" / "noyau.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
