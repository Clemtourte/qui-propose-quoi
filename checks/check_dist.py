"""Checks on the built site (dist/), run after the build.

Errors (exit code 1):
- an internal link or resource points to a missing file, or an anchor to a missing id;
- a page without `noindex`, or the hosting files that forbid indexing are missing;
- fictional [EXEMPLE] content on a page (allowed only when PUBLIC_SHOW_DEMO=true);
- a real candidate or a theme without its page, or a page without its record;
- a fact-checked statement missing from its candidate page or its theme page, or shown twice;
- a past record or promise missing from its candidate page, its theme card or the comparator, or shown twice in one;
- a theme card or comparator column with neither a record entry nor the dated absence, or with both;
- an absence or a repeated promise left in the search index.

Usage: uv run python checks/check_dist.py [dist_dir] [content_dir]
"""

from __future__ import annotations

import html
import os
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

LINK = re.compile(r"""\s(?:href|src)=(?:"([^"]*)"|'([^']*)')""")
ID = re.compile(r"""\sid=(?:"([^"]*)"|'([^']*)')""")
VERIFICATION = re.compile(r'\sdata-verification="([^"]+)"')
BILAN = re.compile(r'\sdata-bilan="([^":]+):([^"]+)"')
BILAN_ABSENT = re.compile(r'\sdata-bilan-absent="([^":]+):([^"]+)"[^>]*>([^<]*)<')
HORS_INDEX = re.compile(r"<(\w+)\b([^>]*\sdata-bilan-(?:absent=\"carte:|rappel)[^>]*)>")
CARTE = re.compile(r'\sid="carte-([^"]+)"')
ROBOTS = re.compile(r"<meta\b(?=[^>]*\bname=[\"']robots[\"'])(?=[^>]*\bnoindex\b)[^>]*>", re.IGNORECASE)


def check_links(dist: Path, pages: dict[Path, str]) -> tuple[list[str], int]:
    ids = {p: {html.unescape(a or b) for a, b in ID.findall(t)} for p, t in pages.items()}
    errors, total = set(), 0
    for page, text in pages.items():
        for a, b in LINK.findall(text):
            link = html.unescape(a or b)
            url = urlsplit(link)
            if url.scheme or url.netloc:
                continue
            total += 1
            path = unquote(url.path)
            if not path:
                target = page
            else:
                target = dist / path.lstrip("/") if path.startswith("/") else page.parent / path
            target = target.resolve()
            if target.is_dir():
                target = target / "index.html"
            where = page.relative_to(dist).as_posix()
            if not target.is_file():
                errors.add(f"{where}: lien cassé « {link} »")
            elif url.fragment and target in ids and unquote(url.fragment) not in ids[target]:
                errors.add(f"{where}: ancre absente « {link} »")
    return sorted(errors), total


def check_noindex(dist: Path, pages: dict[Path, str]) -> list[str]:
    errors = [f"{p.relative_to(dist).as_posix()}: noindex manquant" for p, t in pages.items() if not ROBOTS.search(t)]
    for name, needle in (("_headers", r"X-Robots-Tag:.*\bnoindex\b"), ("robots.txt", r"^Disallow: /\s*$")):
        f = dist / name
        if not f.is_file() or not re.search(needle, f.read_text("utf-8"), re.MULTILINE):
            errors.append(f"{name}: absent, ou n'interdit plus l'indexation de tout le site")
    return errors


def check_demo(dist: Path, pages: dict[Path, str]) -> list[str]:
    return [f"{p.relative_to(dist).as_posix()}: contenu fictif [EXEMPLE]" for p, t in pages.items() if "[EXEMPLE]" in t]


def expected_pages(content: Path, demo: bool) -> set[str]:
    expected = {f"themes/{p.stem}" for p in (content / "themes").glob("*.yaml")}
    for p in (content / "candidats").glob("*.yaml"):
        c = yaml.safe_load(p.read_text("utf-8"))
        if demo or not c.get("demo"):
            expected.add(f"candidats/{p.stem}" if c.get("fiche") == "complete" else f"candidats/autres/{p.stem}")
    return expected


def check_pages(dist: Path, content: Path, demo: bool) -> list[str]:
    built = {
        p.parent.relative_to(dist).as_posix()
        for base in ("themes", "candidats", "candidats/autres")
        for p in (dist / base).glob("*/index.html")
    }
    expected = expected_pages(content, demo)
    errors = [f"{p}: page attendue, non construite" for p in sorted(expected - built)]
    # An index page of its own (candidats/autres/) is not a record.
    return errors + [f"{p}: page sans fiche dans content/" for p in sorted(built - expected - {"candidats/autres"})]


def check_verifications(dist: Path, content: Path, demo: bool, pages: dict[Path, str]) -> list[str]:
    """Each fact-checked statement is shown once on its candidate page and once on its theme page, and nowhere else."""
    vues: dict[str, Counter] = {}
    for p, t in pages.items():
        page = p.parent.relative_to(dist).as_posix()
        for i in VERIFICATION.findall(t):
            vues.setdefault(i, Counter())[page] += 1
    # Expected from content/, not from the pages: a statement missing everywhere must fail too.
    completes = expected_pages(content, demo)
    attendues = {}
    for p in (content / "verifications").glob("*.yaml"):
        v = yaml.safe_load(p.read_text("utf-8"))
        if f"candidats/{v.get('candidat')}" in completes:
            attendues[p.stem] = Counter([f"candidats/{v['candidat']}", f"themes/{v.get('theme')}"])
    return [
        f"verifications/{i}: affichée sur {dict(vues.get(i, {})) or 'aucune page'}, attendue sur {dict(attendues.get(i, {}))}"
        for i in sorted(attendues.keys() | vues.keys())
        if attendues.get(i) != vues.get(i)
    ]


def check_bilan(dist: Path, content: Path, demo: bool, pages: dict[Path, str]) -> list[str]:
    """Each past record or promise is shown once per view: candidate page, theme card and comparator."""
    vues: dict[str, Counter] = {}
    for p, t in pages.items():
        page = p.parent.relative_to(dist).as_posix()
        for vue, i in BILAN.findall(t):
            vues.setdefault(i, Counter())[f"{page} ({vue})"] += 1
    completes = expected_pages(content, demo)
    attendues = {}
    for p in (content / "entrees").rglob("*.yaml"):
        e = yaml.safe_load(p.read_text("utf-8"))
        if e.get("rubrique") not in ("bilan", "promesse") or e.get("soutien"):
            continue
        if f"candidats/{e.get('candidat')}" in completes:
            theme = f"themes/{e.get('theme')}"
            attendues[p.relative_to(content / "entrees").with_suffix("").as_posix()] = Counter(
                [f"candidats/{e['candidat']} (fiche)", f"{theme} (carte)", f"{theme} (comparateur)"]
            )
    return [
        f"entrees/{i}: bilan affiché sur {dict(vues.get(i, {})) or 'aucune page'}, attendu sur {dict(attendues.get(i, {}))}"
        for i in sorted(attendues.keys() | vues.keys())
        if attendues.get(i) != vues.get(i)
    ]


def check_bilan_absent(dist: Path, pages: dict[Path, str]) -> list[str]:
    """On a theme page, each candidate has record entries or one dated absence, on the card as in the comparator."""
    errors = []
    for p, t in pages.items():
        page = p.parent.relative_to(dist).as_posix()
        if "Aucun bilan saisi" in t:
            errors.append(f"{page}: « Aucun bilan saisi » encore affiché")
        presents = {(vue, i.split("/")[0]) for vue, i in BILAN.findall(t)}
        absents = Counter((vue, cid) for vue, cid, _ in BILAN_ABSENT.findall(t))
        for cid in CARTE.findall(t):
            for vue in ("carte", "comparateur"):
                if absents[(vue, cid)] + ((vue, cid) in presents) != 1:
                    errors.append(f"{page}: {cid} ({vue}), ni bilan ni absence, ou les deux")
        errors += [
            f"{page}: {cid} ({vue}), absence de bilan sans date"
            for vue, cid, texte in BILAN_ABSENT.findall(t)
            if not re.search(r" au (\d+(er)? )?(\w+ )?\d{4}\b", html.unescape(texte))
        ]
        # The comparator is out of the index as a whole.
        if any("data-pagefind-ignore" not in attributs for _, attributs in HORS_INDEX.findall(t)):
            errors.append(f"{page}: absence de bilan ou rappel de promesse dans l'index de recherche")
    return errors


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(__file__).resolve().parent.parent
    dist = (Path(argv[1]) if len(argv) > 1 else root / "dist").resolve()
    content = Path(argv[2]) if len(argv) > 2 else root / "content"
    demo = os.environ.get("PUBLIC_SHOW_DEMO") == "true"
    pages = {p.resolve(): p.read_text("utf-8") for p in sorted(dist.rglob("*.html"))}
    if not pages:
        print(f"ERREUR         aucune page dans {dist}")
        return 1
    errors, links = check_links(dist, pages)
    errors += (
        check_noindex(dist, pages)
        + check_pages(dist, content, demo)
        + check_verifications(dist, content, demo, pages)
        + check_bilan(dist, content, demo, pages)
        + check_bilan_absent(dist, pages)
    )
    if not demo:
        errors += check_demo(dist, pages)
    for e in errors:
        print(f"ERREUR         {e}")
    print(f"{len(pages)} pages, {links} liens internes, {len(errors)} erreur(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
