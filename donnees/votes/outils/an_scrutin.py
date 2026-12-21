"""Read an Assemblée nationale scrutin page (dyn/<leg>/scrutins/<n>) and print a JSON summary.

Usage: python an_scrutin.py <leg> <numero> [nom cherché ...]
Reads the page with curl (no file saved), returns title, sitting, totals, per-group counts and the
position of each searched name (exact "M. Prénom Nom" / "Mme Prénom Nom" match on the analysis list).
"""

import html
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

POSITIONS = {
    "Pour": "pour",
    "Contre": "contre",
    "Abstention": "abstention",
    "Non-votant": "non_votant",
    "Non-votants": "non_votant",
    "Non votant": "non_votant",
    "Non votants": "non_votant",
}


def lire(url: str) -> str:
    import time

    for essai in range(4):
        out = subprocess.run(
            ["curl", "-s", "-L", "-m", "60", "-A", "Mozilla/5.0", url],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        ).stdout
        if len(out) > 5000:
            return out
        time.sleep(3 * (essai + 1))
    return out


CACHE = Path(__file__).resolve().parent.parent / "pages"


def cle(url: str) -> str:
    """File name of a cached page: host and path, without punctuation."""
    u = re.sub(r"^https?://(www\.)?", "", url)
    k = re.sub(r"[^A-Za-z0-9]+", "_", u).strip("_")
    if len(k) > 120:  # Windows path limit: keep the start, add a short hash of the full URL
        import hashlib

        k = k[:100] + "_" + hashlib.sha1(url.encode()).hexdigest()[:10]
    return k + ".txt"


def page(url: str) -> list[str]:
    """Text lines of an official page, read once then served from donnees/votes/pages/ (URL and reading date in the header)."""
    f = CACHE / cle(url)
    if f.exists():
        return f.read_text(encoding="utf-8").split("\n")[3:]
    L = lignes(lire(url))
    if len(L) > 50:
        f.write_text(f"# {url}\n# lu le {date.today().isoformat()}\n#\n" + "\n".join(L), encoding="utf-8")
    return L


def lignes(page: str) -> list[str]:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.DOTALL)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
    out = []
    for raw in t.split("\n"):
        line = raw.strip()
        if line and line not in ('"', 'data-position="right"', ">"):
            out.append(line)
    return out


def analyse(leg: str, num: str, noms: list[str]) -> dict:
    url = f"https://www.assemblee-nationale.fr/dyn/{leg}/scrutins/{num}"
    L = page(url)
    res: dict = {"url": url}
    i = next(i for i, x in enumerate(L) if x.startswith("Scrutin public n°"))
    res["titre"] = L[i]
    res["seance"] = next((x for x in L[i - 6 : i] if "séance" in x.lower()), None)
    tot = {}
    j = i + 1
    while j < len(L) and not L[j].startswith("L'Assemblée") and not L[j].startswith("Le Congrès"):
        if L[j].endswith(":") and j + 1 < len(L) and L[j + 1].replace(" ", "").isdigit():
            tot[L[j].rstrip(" :")] = int(L[j + 1].replace(" ", ""))
        j += 1
    res["totaux"] = tot
    res["resultat"] = L[j] if j < len(L) else None
    k = next(k for k, x in enumerate(L) if x.startswith("Répartition des votes par groupe"))
    groupes = []
    trouve = {}
    g = None
    pos = None
    for x in L[k + 1 :]:
        m = re.fullmatch(r"\((\d+)(?: membres?)?\)", x)
        if m:
            g["membres"] = int(m.group(1))
            continue
        if x in POSITIONS and g is not None:
            pos = POSITIONS[x]
            continue
        m = re.fullmatch(r": (\d+)", x)
        if m and pos:
            g[pos] = int(m.group(1))
            continue
        if re.match(r"^(M\.|Mme) ", x):
            if g is not None and pos:
                nom = re.sub(r"\s*\(.*\)$", "", x)
                for n in noms:
                    if nom.endswith(n):
                        trouve[n] = {"position": pos, "groupe": g["nom"], "ligne": x}
            continue
        if x.startswith(("Mises au point", "Voir le compte rendu", "Haut de page")):
            break
        # A new group heading: a line followed by "(N membres)".
        g = {"nom": x}
        groupes.append(g)
        pos = None
    res["groupes"] = [g for g in groupes if "membres" in g]
    res["candidats"] = trouve
    return res


if __name__ == "__main__":
    leg, num, *noms = sys.argv[1:]
    print(json.dumps(analyse(leg, num, noms), ensure_ascii=False, indent=1))
