"""Checks on the built site (dist/), run after the build.

Errors (exit code 1):
- an internal link or resource points to a missing file, or an anchor to a missing id;
- a page without `noindex`, or the hosting files that forbid indexing are missing;
- fictional [EXEMPLE] content on a page (allowed only when PUBLIC_SHOW_DEMO=true);
- a real candidate or a theme without its page, or a page without its record;
- a fact-checked statement missing from its candidate page or its theme page, or shown twice;
- a past record or promise missing from its candidate page, its theme card or the comparator, or shown twice in one;
- a theme card or comparator column with neither a record entry nor the dated absence, or with both;
- an unfolded vote citing a source other than the scrutin's page or the career period behind its label;
- a comparator whose record row does not say that votes are shown apart;
- a source count that is not the number of sources listed, or that the register does not confirm;
- a coverage count that the overview table neither shows nor explains;
- an internal note or path, or a source note marked internal, on a page;
- the legal notice missing, without its publisher, host or right of reply, or not linked from every page;
- a source the register says « À propos » cites, without a link there;
- an email address or phone number the author has not approved for publication;
- a page without its sharing tags, or security headers missing;
- an empty cell whose reason is only in a tooltip;
- a gap shown as not searched yet;
- a column's count of official 2027 positions, or a label on one of its answers, that the data do not confirm;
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


COMPTE = re.compile(r"Voir (?:les (\d+) sources|la source)")
SECTION_SOURCES = re.compile(r'<section class="sources".*?</section>', re.DOTALL)
LIGNE_REGISTRE = re.compile(r'<li\b[^>]*\sdata-themes(?:="([^"]*)")?[^>]*\sdata-candidats(?:="([^"]*)")?')


def check_compteurs(dist: Path, pages: dict[Path, str]) -> list[str]:
    """The count a page announces, the sources it lists and the register filtered on that page are the same number."""
    registre: Counter = Counter()
    lignes = []
    for p, t in pages.items():
        if p.parent.relative_to(dist).as_posix() == "sources":
            lignes = LIGNE_REGISTRE.findall(t)
            annonce = re.search(r"(\d+) sources?, chacune", t)
            if not annonce or int(annonce.group(1)) != len(lignes):
                return [f"sources: {len(lignes)} sources listées, {annonce and annonce.group(1)} annoncées"]
    for themes, candidats in lignes:
        registre.update(f"themes/{i}" for i in themes.split())
        registre.update(f"candidats/{i}" for i in candidats.split())
    errors = []
    for p, t in pages.items():
        page = p.parent.relative_to(dist).as_posix()
        section = SECTION_SOURCES.search(t)
        if not section:
            continue
        annonce = COMPTE.search(section.group(0))
        n = int(annonce.group(1) or 1) if annonce else 0
        listees = len(re.findall(r"<li\b", section.group(0)))
        attendues = registre[page.replace("candidats/autres/", "candidats/")]
        if not n == listees == attendues:
            errors.append(f"{page}: {n} sources annoncées, {listees} listées, {attendues} dans le registre")
    return errors


def check_couverture(dist: Path, pages: dict[Path, str]) -> list[str]:
    """« 4 / 8 » on the home page and the theme list: as many rows of the overview table show or explain a position."""
    lignes = {
        p.parent.relative_to(dist).as_posix(): Counter(re.findall(r'\sdata-ligne="(\w+)"', t))
        for p, t in pages.items()
        if "data-ligne=" in t
    }
    errors, compares = [], 0
    for p, t in pages.items():
        for attributs, contenu in re.findall(r"<a\b([^>]*)>(.*?)</a>", t, re.DOTALL):
            lien = re.search(r'\shref="/(themes/[\w-]+)/"', attributs)
            compte = re.search(r'class="badge"[^>]*>\s*(\d+)', contenu)
            if not lien or not compte:
                continue
            theme, badge = lien.group(1), compte.group(1)
            compares += 1
            vues = lignes.get(theme, Counter())
            if vues["reponses"] + vues["hors_questions"] != int(badge):
                errors.append(
                    f"{p.relative_to(dist).as_posix()}: {theme} annonce {badge}, le tableau montre {dict(vues)}"
                )
    # Markup changed: the comparison above would find nothing and pass.
    if bool(lignes) != bool(compares):
        errors.append("couverture: tableau ou badge introuvable, comparaison impossible")
    # A counted row without any answer must say why.
    for p, t in pages.items():
        for ligne in re.findall(r'<tr[^>]*\sdata-ligne="hors_questions"[^>]*>.*?</tr>', t, re.DOTALL):
            if 'class="hors"' not in ligne:
                errors.append(f"{p.relative_to(dist).as_posix()}: ligne comptée sans réponse ni explication")
    return errors


# Paths, files and working vocabulary of the project, never meant for readers.
INTERNE = re.compile(
    r"(?:donnees|content|checks|src)/\w|\.(?:ya?ml|astro|py)\b|\ba-verifier\b|note_interne|\bcontenu non lu\b|\bnon lue?s?\b"
    r"|\bpistes? (?:non|repérée)|\bnos entrées\b|\bà re-?vérifier\b|\bsous-agents?\b|\bmanifeste fermé\b|\bcheckpoint\b"
    r"|\bTODO\b|\bdes passes sur\b",
    re.IGNORECASE,
)


def texte_visible(page: str) -> str:
    page = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.DOTALL)
    attributs = " ".join(re.findall(r'\s(?:title|content|aria-label|alt)="([^"]*)"', page))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page) + " " + attributs))


def check_interne(dist: Path, content: Path, pages: dict[Path, str]) -> list[str]:
    """No working note reaches a page, whether by its wording or by its exact text."""
    notes = {}
    for p in (content / "sources").glob("*.yaml"):
        s = yaml.load(p.read_text("utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader)) or {}
        if s.get("note_interne"):
            notes[" ".join(str(s["note_interne"]).split())] = p.stem
    errors = []
    for p, t in pages.items():
        page, texte = p.relative_to(dist).as_posix(), texte_visible(t)
        errors += sorted({f"{page}: texte interne « {m.group(0)} »" for m in INTERNE.finditer(texte)})
        errors += [f"{page}: note interne de sources/{s}" for note, s in notes.items() if note in texte]
    return errors


PARTAGE = ("og:title", "og:description", "og:image", "og:url")
ENTETES = ("X-Content-Type-Options: nosniff", "Referrer-Policy:", "Permissions-Policy:", "frame-ancestors 'none'")


def check_partage(dist: Path, pages: dict[Path, str]) -> list[str]:
    errors = []
    for p, t in pages.items():
        page = p.relative_to(dist).as_posix()
        if page == "404.html":
            continue
        metas = dict(re.findall(r'<meta property="([^"]+)" content="([^"]*)"', t))
        errors += [f"{page}: balise {b} manquante" for b in PARTAGE if not metas.get(b)]
        canonique = re.search(r'<link rel="canonical" href="([^"]+)"', t)
        if not canonique or canonique.group(1) != metas.get("og:url"):
            errors.append(f"{page}: adresse canonique absente ou différente de og:url")
        image = urlsplit(metas.get("og:image", "")).path
        if image and not (dist / image.lstrip("/")).is_file():
            errors.append(f"{page}: image de partage absente ({image})")
    entetes = (dist / "_headers").read_text("utf-8") if (dist / "_headers").is_file() else ""
    return errors + [f"_headers: « {e} » manquant" for e in ENTETES if e not in entetes]


SOURCE_SEULE = re.compile(
    r'<li\b[^>]*\sdata-themes(?:="")?\s+data-candidats(?:="")?(?=[\s>])[^>]*>\s*<a\b[^>]*\shref="([^"]+)"'
)


def check_source_critere(dist: Path, pages: dict[Path, str]) -> list[str]:
    """A register line tied to no candidate and no theme says « À propos » cites it: the page must link to it."""
    registre = pages.get((dist / "sources" / "index.html").resolve(), "")
    a_propos = pages.get((dist / "a-propos" / "index.html").resolve(), "")
    return [
        f"sources: « {url} » donnée comme citée dans À propos, qui n'y renvoie pas"
        for url in SOURCE_SEULE.findall(registre)
        if f'href="{url}"' not in a_propos
    ]


# Contact details approved for publication by the author. Anything else on a page is an error.
CONTACTS_PUBLICS: frozenset[str] = frozenset()
CONTACT = re.compile(
    r"\btel:\+?\d(?:[\d.-]*\d)?|(?<![\w+])(?:(?:\+|00)33[\s.-]?(?:\(0\)\s?)?|0)[1-9](?:[\s.-]?\d{2}){4}(?!\d)"
    r"|[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}",
    re.IGNORECASE,
)
MENTIONS = (
    "rester anonyme",
    "Pas de contact, signalement par message pour l'instant.",
    "Cloudflare, Inc., 101 Townsend St",
    "insertion gratuite d'une réponse",
)


def check_mentions(dist: Path, pages: dict[Path, str]) -> list[str]:
    errors = []
    mentions = dist / "mentions-legales" / "index.html"
    texte = texte_visible(pages.get(mentions.resolve(), ""))
    errors += [f"mentions-legales: page absente, ou sans « {m} »" for m in MENTIONS if m not in texte]
    for p, t in pages.items():
        page = p.relative_to(dist).as_posix()
        if 'href="/mentions-legales/"' not in t:
            errors.append(f"{page}: lien vers les mentions légales manquant")
        liens = " ".join(
            unquote(html.unescape(a or b)) for a, b in LINK.findall(t) if (a or b).startswith(("mailto:", "tel:"))
        )
        contacts = set(CONTACT.findall(f"{texte_visible(t)} {liens}")) - CONTACTS_PUBLICS
        errors += [f"{page}: coordonnée non validée « {c} »" for c in sorted(contacts)]
    return errors


TABLE = re.compile(r"<table\b.*?</table>", re.DOTALL)


def check_tableaux(dist: Path, pages: dict[Path, str]) -> list[str]:
    """Screen readers need every cell tied to its headers: no dangling id, no column group that does not exist."""
    errors = []
    for p, t in pages.items():
        page = p.relative_to(dist).as_posix()
        for table in TABLE.findall(t):
            ids = set(re.findall(r'<th\b[^>]*?\sid="([^"]+)"', table))
            cites = {i for h in re.findall(r'<td\b[^>]*?\sheaders="([^"]*)"', table) for i in h.split()}
            errors += [f"{page}: cellule rattachée à un en-tête absent « {i} »" for i in sorted(cites - ids)]
            # A header without scope is only tied to its cells by their "headers" attribute.
            sans_scope = any("scope=" not in th for th in re.findall(r"<th\b[^>]*>", table))
            libres = sum(" headers=" not in td for td in re.findall(r"<td\b[^>]*>", table))
            if sans_scope and libres:
                errors.append(f"{page}: {libres} cellule(s) de tableau sans en-tête désigné")
            if 'scope="colgroup"' in table and "<colgroup" not in table:
                errors.append(f"{page}: en-tête de groupe de colonnes sans groupe (cellules non rattachées)")
    return errors


def check_infobulles(dist: Path, pages: dict[Path, str]) -> list[str]:
    """The reason of an empty cell is never only in a tooltip, which neither touch nor the keyboard can open."""
    vide = re.compile(r'<(?:td|p)\b(?=[^>]*\sclass="nd[\s"])(?=[^>]*\stitle=)[^>]*>')
    return [
        f"{p.relative_to(dist).as_posix()}: {n} case(s) vide(s) dont la raison n'est que dans une infobulle"
        for p, t in pages.items()
        if (n := len(vide.findall(t)))
    ]


def check_releves(dist: Path, content: Path, pages: dict[Path, str]) -> list[str]:
    """« 3 / 8 positions officielles 2027 » above a column: recounted from the data, in the table and the comparator."""
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    attendus: dict[tuple[str, str], Counter] = {}
    for p in (content / "syntheses").rglob("*.yaml"):
        s = yaml.load(p.read_text("utf-8"), Loader=loader) or {}
        page = dist / "themes" / str(s.get("theme")) / "index.html"
        # Candidates without a card on the page (short profile, demo) are not in the tables.
        if f'id="carte-{s.get("candidat")}"' not in pages.get(page.resolve(), ""):
            continue
        for q, r in (s.get("releves") or {}).items():
            attendus.setdefault((s["theme"], q), Counter())[r["etiquette"]] += 1
    errors = []
    for (theme, q), attendu in sorted(attendus.items()):
        t = pages[(dist / "themes" / theme / "index.html").resolve()]
        entete = re.search(rf'<th\b[^>]*\sdata-q="{re.escape(q)}"[^>]*>(.*?)</th>', t, re.DOTALL)
        compte = re.search(r'\sdata-compte="(\d+)"[^>]*>\s*(\d+) / (\d+)', entete.group(1)) if entete else None
        if (
            not compte
            or {compte[1], compte[2]} != {str(attendu["programme_2027"])}
            or int(compte[3]) != attendu.total()
        ):
            errors.append(f"themes/{theme}: compteur de « {q} » différent des données ({dict(attendu)})")
        for nom, motif in (
            ("tableau", rf'<td\b(?=[^>]*\sdata-q="{re.escape(q)}")[^>]*\sdata-releve="(\w+)"'),
            ("comparateur", rf'<td\b(?=[^>]*\sheaders="cmp-q-{re.escape(q)} )[^>]*\sdata-releve="(\w+)"'),
        ):
            if (vus := Counter(re.findall(motif, t))) != attendu:
                errors.append(f"themes/{theme}: {nom}, « {q} » montre {dict(vus)}, les données {dict(attendu)}")
    return errors


def check_vides_dates(dist: Path, pages: dict[Path, str]) -> list[str]:
    """An empty section of a candidate page never says « Rien trouvé » alone: it carries the date of the search."""
    errors = []
    for p, t in pages.items():
        page = p.parent.relative_to(dist).as_posix()
        if not page.startswith("candidats/") or page == "candidats/exemple":
            continue
        for resume in re.findall(r"<summary[^>]*>(.*?)</summary>", t, re.DOTALL):
            texte = " ".join(texte_visible(resume).split())
            if re.search(r"Rien trouvé(?! au \d)", texte):
                errors.append(f"{page}: « {texte} » sans date (champ derniere_recherche)")
    return errors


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


VOTE = re.compile(r'<details\b[^>]*\sdata-vote="([^":]+):([^":]+):([^"]+)"[^>]*>(.*?)</details>', re.DOTALL)


# Career periods that may back each label; the Senate's vote on the same text only backs a senator's own line.
PERIODES = {
    "personnel": (),
    "absent": (),
    "gouvernement": ("gouvernement",),
    "formation": ("direction",),
    "sans_groupe": ("direction", "appartenances"),
    "sans_role": ("mandats", "appartenances"),
}


def check_sources_votes(content: Path, dist: Path, pages: dict[Path, str]) -> list[str]:
    """An unfolded vote cites the scrutin's own page, then only the running career periods behind its label."""
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

    def lire(dossier: str) -> dict[str, dict]:
        return {
            p.stem: yaml.load(p.read_text("utf-8"), Loader=loader) or {} for p in (content / dossier).glob("*.yaml")
        }

    votes = [(p.relative_to(dist).as_posix(), *v) for p, t in pages.items() for v in VOTE.findall(t)]
    scrutins, parcours = lire("scrutins"), lire("parcours")
    if not votes:
        return ["aucun vote déplié sur le site"] if scrutins and parcours else []
    urls = {i: str(s.get("url")) for i, s in lire("sources").items()}
    errors = []
    for page, cid, sid, etiquette, corps in votes:
        s, p = scrutins.get(sid), parcours.get(cid)
        if not s or not p or etiquette not in PERIODES:
            errors.append(f"{page}: vote {cid}:{sid} sans scrutin, sans parcours ou sans étiquette connue")
            continue
        jour = str(s["date"])
        officielle = urls[s["sources"][0]]
        permises = {officielle}
        senateur = any(
            x.get("assemblee") == "senat" and str(x["debut"]) <= jour and (not x.get("fin") or jour <= str(x["fin"]))
            for x in p.get("mandats") or []
        )
        if s.get("equivalent_senat") and senateur and etiquette in ("personnel", "absent"):
            permises.add(urls[scrutins[s["equivalent_senat"]]["sources"][0]])
        justificatifs = {
            urls[i]
            for champ in PERIODES[etiquette]
            for x in p.get(champ) or []
            if str(x["debut"]) <= jour and (not x.get("fin") or jour <= str(x["fin"]))
            for i in x["sources"]
        }
        permises |= justificatifs
        cites = {html.unescape(a or b) for a, b in LINK.findall(corps)}
        errors += [f"{page}: vote {cid}:{sid}, source étrangère {u}" for u in sorted(cites - permises)]
        if officielle not in cites:
            errors.append(f"{page}: vote {cid}:{sid}, page du scrutin non citée")
        if (justificatifs or etiquette in ("gouvernement", "formation", "sans_groupe")) and not cites & justificatifs:
            errors.append(f"{page}: vote {cid}:{sid}, étiquette sans source de parcours")
    return errors


def check_pas_cherche(dist: Path, pages: dict[Path, str]) -> list[str]:
    """Every gap was searched: the « not searched yet » fallback never reaches a page."""
    return [
        f"{p.relative_to(dist).as_posix()}: mention « Pas encore cherché » affichée"
        for p, t in pages.items()
        if re.search(r"pas encore (?:re)?cherch", t, re.IGNORECASE)
    ]


def check_comparateur(dist: Path, pages: dict[Path, str]) -> list[str]:
    """The record row of the comparator leaves votes out: its heading must say so."""
    return [
        f"{p.relative_to(dist).as_posix()}: comparateur sans la mention « hors votes sur les grands textes »"
        for p, t in pages.items()
        if "data-comparateur" in t
        and "Bilan et promesses passées, hors votes sur les grands textes" not in html.unescape(t)
    ]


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
        + check_sources_votes(content, dist, pages)
        + check_comparateur(dist, pages)
        + check_pas_cherche(dist, pages)
        + check_compteurs(dist, pages)
        + check_couverture(dist, pages)
        + check_interne(dist, content, pages)
        + check_partage(dist, pages)
        + check_mentions(dist, pages)
        + check_tableaux(dist, pages)
        + check_infobulles(dist, pages)
        + check_releves(dist, content, pages)
        + check_vides_dates(dist, pages)
        + check_source_critere(dist, pages)
    )
    if not demo:
        errors += check_demo(dist, pages)
    for e in errors:
        print(f"ERREUR         {e}")
    print(f"{len(pages)} pages, {links} liens internes, {len(errors)} erreur(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
