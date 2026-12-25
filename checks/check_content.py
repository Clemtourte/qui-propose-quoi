"""Editorial checks on content/ that the Astro schemas cannot express.

Errors (exit code 1):
- a reference (source, candidate, theme, institution) points to a missing entry;
- a judgement ("jugement") has no author;
- an excluded source domain is cited (elyseescope.com);
- a fictional "exemple-*" source or record is used by real content;
- a synthesis answers a question its theme does not declare;
- a dated search (`releves`) misses a candidate, or its label or date differs from the card that details the answer;
- an item is backed only by aggregator sources;
- a public source note holds a workshop remark or a broken sentence (those go to `note_interne`);
- a function in a page header is not the one the dated career gives, or a check date is typed into a text;
- a full page does not say why its candidate is followed (`selection`), or a short one still does;
- a correction names an unknown candidate or theme;
- an `absences` entry of a candidate names an unknown theme or source, or contradicts an existing synthesis.

Warnings: unused sources.

Also prints a coverage matrix (candidate x theme) for complete, non-demo candidates.

Usage: uv run python checks/check_content.py [content_dir]
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

import yaml

# Same result as safe_load, about ten times faster; the pure Python loader is the fallback without libyaml.
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

EXCLUDED_DOMAINS = ("elyseescope.com",)
DEMO_PREFIX = "exemple"
# Cited by a page, not by a record: the selection criterion on « À propos » (SOURCE_CRITERE in src/lib/data.ts).
SOURCES_PAGES = {"interieur-2024-06-12-resultats-europeennes"}
COLLECTIONS = (
    "sources",
    "candidats",
    "themes",
    "institutions",
    "entrees",
    "syntheses",
    "avis",
    "verifications",
    "justice",
    "soutiens",
    "scrutins",
    "parcours",
    "formations",
    "corrections",
)


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, where: str, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")

    def warn(self, where: str, msg: str) -> None:
        self.warnings.append(f"{where}: {msg}")


def load(content_dir: Path) -> dict[str, dict[str, dict]]:
    """Load every YAML entry, keyed by collection then by id (path without extension, like Astro)."""
    data: dict[str, dict[str, dict]] = {}
    for name in COLLECTIONS:
        base = content_dir / name
        entries: dict[str, dict] = {}
        if base.is_dir():
            for path in sorted(base.rglob("*.yaml")):
                entry_id = path.relative_to(base).with_suffix("").as_posix().lower()
                entries[entry_id] = yaml.load(path.read_text(encoding="utf-8"), Loader=LOADER) or {}
        data[name] = entries
    return data


def is_demo_id(entry_id: str) -> bool:
    return entry_id.split("/")[-1].startswith(DEMO_PREFIX) or entry_id.startswith(f"{DEMO_PREFIX}/")


def demo_candidates(data: dict) -> set[str]:
    return {cid for cid, c in data["candidats"].items() if c.get("demo")}


def check_sourced(item: dict, where: str, data: dict, report: Report, used: set[str], demo: bool) -> None:
    """Check one block that carries `sources` (and maybe `nature` / `auteur`)."""
    if item.get("nature") == "jugement" and not item.get("auteur"):
        report.error(where, "jugement sans auteur")
    sources = item.get("sources") or []
    if not sources:
        report.error(where, "aucune source")
    for sid in sources:
        used.add(sid)
        src = data["sources"].get(sid)
        if src is None:
            report.error(where, f"source inexistante « {sid} »")
            continue
        if is_demo_id(sid) and not (demo or item.get("demo")):
            report.error(where, f"source fictive « {sid} » utilisée par du contenu réel")
    # Orders of magnitude carry their own sources (data used in the calculation).
    for i, repere in enumerate(item.get("reperes") or []):
        check_sourced(
            {"sources": repere.get("sources")},
            f"{where} (repère {i + 1})",
            data,
            report,
            used,
            demo or bool(item.get("demo")),
        )
    # What a proposal rests on, and the official figures set next to it, carry their own sources too.
    appui = item.get("appui")
    if appui:
        check_sourced({"sources": appui.get("sources")}, f"{where} (appui)", data, report, used, demo)
        for i, donnee in enumerate(appui.get("donnees") or []):
            check_sourced(
                {"sources": donnee.get("sources")}, f"{where} (appui, donnée {i + 1})", data, report, used, demo
            )
    # A statement checked by several fact-checkers: each verdict has its own sources.
    for i, autre in enumerate(item.get("autres_verdicts") or []):
        check_sourced({"sources": autre.get("sources")}, f"{where} (autre verdict {i + 1})", data, report, used, demo)
    known = [data["sources"][s] for s in sources if s in data["sources"]]
    if known and all(s.get("type") == "agregateur" for s in known):
        report.error(where, "uniquement des sources de type agrégateur (à confirmer)")


def fr_number(value: float) -> str:
    """A number as written in French text: 64, 14,1."""
    return str(int(value)) if float(value).is_integer() else str(value).replace(".", ",")


# Two statements of the same day that share this part of the shorter one are the same statement.
PART_COMMUNE = 0.5
BLOC_MIN = 10

# A full answer up to this length fits in a table cell: a short value would only repeat it.
LONGUEUR_SANS_COURTE = 70


def chiffres_absents(court: str, complet: str) -> list[str]:
    """Figures written in a condensed text (as typed, e.g. "250 000" or "2,5") that the full text does not contain."""
    return [
        nombre
        for nombre in re.findall(r"\d+(?:[  ]\d{3})*(?:,\d+)?", court)
        if not re.search(rf"(?<![\d,]){re.escape(nombre)}(?![\d]|,\d)", complet)
    ]


def mentions(text: str, value: float | None) -> bool:
    """True if `text` contains `value` as a whole number (60 does not match 160 or 60,5)."""
    if value is None:
        return False
    # "17,0" in the text matches the value 17.
    return re.search(rf"(?<![\d,]){re.escape(fr_number(value))}(?:,0+)?(?![\d]|,\d)", text) is not None


def check_ref(collection: str, ref: str | None, where: str, data: dict, report: Report) -> None:
    if ref is not None and ref not in data[collection]:
        report.error(where, f"{collection} inexistant « {ref} »")


def check_bilan(e: dict, where: str, data: dict, report: Report) -> None:
    """Past record and promises: a theme for reuse on theme pages, and no verdict on an untested promise."""
    rubrique = e.get("rubrique")
    if rubrique in ("bilan", "promesse") and not e.get("soutien") and not e.get("theme"):
        report.error(where, "bilan ou promesse sans thème")
    if rubrique == "bilan" and not e.get("soutien"):
        kind = e.get("type_bilan")
        if not kind:
            report.error(where, "bilan sans type_bilan (decision, gestion_locale ou hors_decision)")
        types = {data["sources"].get(s, {}).get("type") for s in e.get("sources") or []}
        if kind == "decision" and not types & {"primaire", "institution"}:
            report.error(where, "décision sans acte ni rapport d'institution en source")
    if rubrique != "promesse":
        return
    kind = e.get("type_promesse")
    if kind == "non_testee":
        if e.get("statut"):
            report.error(where, "promesse non testée : pas de statut de réalisation")
        if not e.get("sort_2027"):
            report.error(where, "promesse non testée sans sort en 2027 (sort_2027)")
    elif kind == "testee":
        if not e.get("statut"):
            report.error(where, "promesse testée sans statut")
        types = {data["sources"].get(s, {}).get("type") for s in e.get("sources") or []}
        if not types & {"primaire", "institution"}:
            report.error(where, "statut sans acte ni rapport d'institution en source")
    else:
        report.error(where, "type_promesse manquant (testee ou non_testee)")


# Leading supporters detailed per candidate, and dated absences, refusals or defections (ticket 6).
MAX_SOUTIENS = 5
MAX_MOUVEMENTS = 3


def check_plafonds(data: dict, report: Report) -> None:
    """Same ceilings for every candidate, so no page is padded."""
    plafonds = {("type_bilan", "decision"): (4, "décisions"), ("rubrique", "promesse"): (6, "promesses")}
    for (champ, valeur), (maximum, nom) in plafonds.items():
        comptes: dict[str, int] = {}
        for e in data["entrees"].values():
            if e.get(champ) == valeur and not e.get("soutien"):
                comptes[e.get("candidat")] = comptes.get(e.get("candidat"), 0) + 1
        for cid, n in comptes.items():
            if n > maximum:
                report.error(f"candidats/{cid}", f"{n} {nom} saisies, plafond {maximum}")


def check_propos_uniques(data: dict, report: Report) -> None:
    """One record per statement: a second checker goes in `autres_verdicts`, or the statement is counted twice."""
    vus: dict[tuple, list[tuple[str, str, str]]] = {}
    for vid, v in sorted(data["verifications"].items()):
        propos = v.get("declaration") or {}
        texte = "".join(re.findall(r"\w", str(propos.get("texte", "")).lower()))
        date = str(propos.get("date"))
        deja_vus = vus.setdefault((v.get("candidat"), v.get("soutien")), [])
        for autre, autre_date, autre_texte in deja_vus:
            # « 2026-11 » and « 2026-11-05 » can be the same day.
            if not (date.startswith(autre_date) or autre_date.startswith(date)):
                continue
            court = min(len(texte), len(autre_texte))
            blocs = SequenceMatcher(None, texte, autre_texte, autojunk=False).get_matching_blocks()
            # Short blocks are common letters, not common words; several long ones are a quote with cuts.
            commun = sum(b.size for b in blocs if b.size >= BLOC_MIN)
            if court and commun >= PART_COMMUNE * court:
                report.error(f"verifications/{vid}", f"même propos que verifications/{autre} (voir autres_verdicts)")
        deja_vus.append((vid, date, texte))


# Remarks about how a source was read: useful to us, not to a reader.
NOTE_ATELIER = re.compile(
    r"\b(re)?lue?s? (en entier|le \d|dans|par|directement|à la source)|\b(non|pas été|pu être|été) (re)?"
    r"(lu|ouvert|consulté|regardé|recoupé|repris|vérifié)e?s?\b|inaccessible|introuvable|seul(ement|e)? (le titre|l'intitulé)"
    r"|extraction|erreur \d{3}|recompté|relevée?s?\b|à (re-?)?(vérifier|ajouter|actualiser|recouper)|à ne pas|ne pas en tirer"
    r"|gratuite|tronqué|donnees/|content/|\.ya?ml|métadonnée|matricule|nom du fichier|fichiers? (CSV|daté|de 20)|\bdéduite?s? d",
    re.IGNORECASE,
)


def defaut_note(note: str) -> str | None:
    """Why a source note cannot be shown to readers, or None."""
    note = note.strip()
    if m := NOTE_ATELIER.search(note):
        return f"remarque de travail « {m.group(0)} »"
    if note.count("«") != note.count("»") or note.count("(") != note.count(")") or not re.match(r"[«\dA-ZÀ-Ý]", note):
        return "phrase coupée"
    return None


# Functions the dated career records: a header naming one must point to its period.
FONCTION_DATEE = re.compile(r"\b(ministre|sénat(eur|rice)|présidente? du groupe|députée?(?! europ))\b", re.IGNORECASE)
# A check date belongs to `verifie_le`: typed into the text, it would stay when the check is done again.
DATE_RECOPIEE = re.compile(r"vérifiée? le \d|\bau \d{1,2}(er)? \w+ 20\d\d", re.IGNORECASE)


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
RECHERCHE_DATEE = re.compile(
    rf"\b(?:recherchée?s?|close|prolongée?|reprise|complétée?|vérifiée?)(?: jusqu'au| le)? (\d{{1,2}})(?:er)? ({'|'.join(MOIS)}) (20\d\d)",
    re.IGNORECASE,
)


def derniere_recherche(notes: dict | None) -> str:
    """Latest search date written in the research notes of a page (ISO), or an empty string."""
    texte = " ".join(" ".join(str(n) for n in (notes or {}).values()).split())
    dates = [f"{a}-{MOIS.index(m.lower()) + 1:02d}-{int(j):02d}" for j, m, a in RECHERCHE_DATEE.findall(texte)]
    return max(dates, default="")


def check_dates(where: str, page: dict, report: Report) -> None:
    """The check date of a page is never older than the last search its own notes describe."""
    affichee = str(page.get("derniere_verification") or "")
    derniere = max(derniere_recherche(page.get("recherches")), str(page.get("bilan_verifie_le") or ""))
    if affichee and affichee < derniere:
        report.error(where, f"derniere_verification ({affichee}) antérieure à une recherche notée ({derniere})")


# A document left aside is read, or dropped with its reason and its date.
LU = r"(?:(?:re)?lu|r?ouvert|consulté|parcouru|regardé|(?:ré)?écouté)e?s?"
NON_LU = re.compile(
    rf"\bnon {LU}\b|\b(?:pas|sans) (?:(?:pu|pouvoir) être |(?:avoir )?été )?{LU}\b|n'ayant pas été {LU}\b"
    rf"|\bseule?s? (?:le|la|les|l') ?\w+ (?:a été|ont été|est|sont) {LU}\b"
    r"|\bpas encore (?:re)?cherch|réservée?s? aux abonnés|\bpartie gratuite\b",
    re.IGNORECASE,
)
ECARTE_DATE = re.compile(rf"\bécartée?s? le \d{{1,2}}(?:er)? (?:{'|'.join(MOIS)}) 20\d\d", re.IGNORECASE)
COLLECTIONS_LUES = ("sources", "candidats", "themes", "entrees", "syntheses", "verifications", "justice", "soutiens")


def textes(o: object) -> list[str]:
    """Every string of a record."""
    if isinstance(o, dict):
        return [s for v in o.values() for s in textes(v)]
    if isinstance(o, list):
        return [s for v in o for s in textes(v)]
    return [o] if isinstance(o, str) else []


def check_non_lu(data: dict, report: Report) -> None:
    """No unread document without a dated reason, in the same text (in the same record for a source)."""
    for name in COLLECTIONS_LUES:
        for eid, e in data[name].items():
            blocs = [" ".join(textes(e))] if name == "sources" else textes(e)
            for bloc in blocs:
                bloc = " ".join(bloc.split())
                # Elsewhere than in a source, a reason given far away belongs to another document.
                marge = len(bloc) if name == "sources" else 250
                for m in NON_LU.finditer(bloc):
                    if not ECARTE_DATE.search(bloc[max(0, m.start() - marge) : m.end() + marge]):
                        report.error(f"{name}/{eid}", f"« {m.group(0)} » sans « écarté le … » daté")


# Sections of a candidate page whose emptiness would read as a clean record.
SECTIONS_DATEES = ("justice", "discriminations", "declarations")


def check_derniere_recherche(where: str, page: dict, report: Report) -> None:
    """An empty sensitive section says when and where one searched, in line with the check date of the page."""
    faites = page.get("derniere_recherche") or {}
    if page.get("fiche") == "complete":
        for section in SECTIONS_DATEES:
            if section not in faites:
                report.error(where, f"derniere_recherche.{section} manquante (date et piste de la dernière recherche)")
    for section, r in faites.items():
        note = (page.get("recherches") or {}).get(section)
        if not note or note.startswith("Pas encore"):
            report.error(where, f"derniere_recherche.{section} sans note de recherche faite")
        if str(r.get("date")) > str(page.get("derniere_verification") or ""):
            report.error(where, f"derniere_recherche.{section} postérieure à derniere_verification")


# Days after which a current function absent from the dated career must be checked again.
FONCTION_A_REVOIR = 60


def age_jours(jour: str) -> int:
    try:
        return (date.today() - date.fromisoformat(jour)).days
    except ValueError:
        return 0


# How a source was read belongs to the search notes, not to the text of an entry.
PAS_LU = re.compile(r"\bpas (?:été|pu être) (?:lu|ouvert|consulté)e?s?\b|\bnon lue?s?\b", re.IGNORECASE)


def check_entete(cid: str, c: dict, data: dict, report: Report, used: set[str], demo: bool) -> None:
    """Header of a candidate page: functions follow the dated career, check dates come from their field."""
    parcours = next((p for p in data["parcours"].values() if p.get("candidat") == cid), {})
    for i, f in enumerate(c.get("fonctions") or []):
        where, intitule = f"candidats/{cid} (fonctions[{i}])", str(f.get("intitule", ""))
        check_sourced(f, where, data, report, used, demo)
        ancien = bool(re.match(r"ancien(ne)?\b", intitule, re.IGNORECASE))
        verifie = str(f.get("verifie_le") or "")
        consultees = [str(data["sources"].get(s, {}).get("date_consultation") or "") for s in f.get("sources") or []]
        if verifie > max(consultees, default="") and not demo:
            report.error(where, f"vérifiée le {verifie}, mais aucune source citée n'a été consultée depuis")
        # Nothing in the data can tell that such a function has ended: only a new look at the source can.
        if not f.get("periode") and not ancien and not demo and age_jours(verifie) > FONCTION_A_REVOIR:
            report.warn(where, f"« {intitule} », hors parcours, vérifiée le {verifie} : à revérifier")
        ref = f.get("periode")
        if not ref:
            if FONCTION_DATEE.search(intitule) and not demo:
                report.error(where, f"« {intitule} » doit renvoyer à une période du parcours")
            continue
        periodes = [p for p in parcours.get(ref.get("liste")) or [] if str(p.get("debut")) == str(ref.get("debut"))]
        if not periodes:
            report.error(where, f"période absente du parcours ({ref.get('liste')}, {ref.get('debut')})")
        elif any(p.get("fin") for p in periodes) != ancien:
            etat = "terminée, à présenter comme « ancien… »" if not ancien else "en cours, présentée comme ancienne"
            report.error(where, f"« {intitule} » : période {etat}")
    groupes = [p for p in parcours.get("direction") or [] if p.get("type") == "president_groupe"]
    texte = str((c.get("en_30_secondes") or {}).get("parcours", ""))
    if (
        groupes
        and all(p.get("fin") for p in groupes)
        and re.search(r"(?<!ancien )(?<!ancienne )\bprésidente? du groupe\b", texte, re.IGNORECASE)
    ):
        report.error(f"candidats/{cid} (en_30_secondes)", "présidence de groupe terminée, présentée comme actuelle")
    if DATE_RECOPIEE.search(str((c.get("programme_statut") or {}).get("libelle", ""))):
        report.error(f"candidats/{cid} (programme_statut)", "date de vérification recopiée dans le texte")


def run_checks(data: dict) -> Report:
    report = Report()
    used: set[str] = set()
    demos = demo_candidates(data)

    par_url: dict[str, list[str]] = {}
    for sid, src in data["sources"].items():
        url = str(src.get("url", ""))
        if any(d in url for d in EXCLUDED_DOMAINS):
            report.error(f"sources/{sid}", f"domaine exclu ({url})")
        par_url.setdefault(url_normalisee(url), []).append(sid)
        if src.get("note") and (defaut := defaut_note(str(src["note"]))):
            report.error(f"sources/{sid}", f"note affichée : {defaut} (à mettre dans note_interne)")
    # One page, one source file: a second file for the same page splits its citations and its reading notes.
    for ids in par_url.values():
        premier, *autres = sorted(ids)
        for sid in autres:
            report.error(f"sources/{sid}", f"même URL que sources/{premier}")

    for cid, c in data["candidats"].items():
        where, demo = f"candidats/{cid}", cid in demos
        check_sourced(c.get("candidature", {}), f"{where} (candidature)", data, report, used, demo)
        if c.get("en_30_secondes"):
            check_sourced(c["en_30_secondes"], f"{where} (en_30_secondes)", data, report, used, demo)
        for i, item in enumerate(c.get("vision") or []):
            check_sourced(item, f"{where} (vision[{i}])", data, report, used, demo)
        check_entete(cid, c, data, report, used, demo)
        if not demo:
            check_dates(where, c, report)
            check_derniere_recherche(where, c, report)
        # Theme cards date the absence of a past record with it.
        if c.get("fiche") == "complete" and not c.get("bilan_verifie_le"):
            report.error(where, "bilan_verifie_le manquant (date de la dernière vérification du bilan)")
        # « À propos » states the criterion and names the exceptions from this field.
        if not demo and (c.get("fiche") == "complete") != bool(c.get("selection")):
            report.error(where, "selection : obligatoire sur une fiche complète, absente d'une fiche courte")
        mouvements = c.get("mouvements_soutiens") or []
        for i, item in enumerate(mouvements):
            check_sourced(item, f"{where} (mouvements_soutiens[{i}])", data, report, used, demo)
        # Same ceilings for every candidate, so that no page is padded.
        if len(mouvements) > MAX_MOUVEMENTS:
            report.error(f"{where} (mouvements_soutiens)", f"plus de {MAX_MOUVEMENTS} mouvements")
        nb_soutiens = sum(s.get("candidat") == cid for s in data["soutiens"].values())
        if nb_soutiens > MAX_SOUTIENS:
            report.error(where, f"{nb_soutiens} soutiens détaillés, {MAX_SOUTIENS} au plus")
        # The quick-read lines only condense the main proposals: each figure they give must be written there.
        trente = c.get("en_30_secondes") or {}
        complet = " ".join(str(p) for p in trente.get("propose") or [])
        for ligne in trente.get("essentiel") or []:
            if not complet:
                report.error(f"{where} (essentiel)", "lignes courtes sans propositions principales")
                break
            for nombre in chiffres_absents(str(ligne), complet):
                report.error(f"{where} (essentiel)", f"chiffre « {nombre} » absent des propositions principales")

    for cid, c in data["candidats"].items():
        for tid, absence in (c.get("absences") or {}).items():
            where = f"candidats/{cid} (absences.{tid})"
            if tid not in data["themes"]:
                report.error(where, f"thème inexistant « {tid} »")
            elif any(s.get("candidat") == cid and s.get("theme") == tid for s in data["syntheses"].values()):
                report.error(where, "case déclarée vide alors qu'une synthèse existe")
            for sid in absence.get("sources") or []:
                used.add(sid)
                if sid not in data["sources"]:
                    report.error(where, f"source inexistante « {sid} »")

    for tid, t in data["themes"].items():
        for i, item in enumerate(t.get("etat_des_lieux") or []):
            check_sourced(item, f"themes/{tid} (etat_des_lieux[{i}])", data, report, used, False)
        for i, r in enumerate(t.get("raisonnements") or []):
            where = f"themes/{tid} (raisonnements[{i}])"
            for lecture in r.get("lectures") or []:
                check_sourced({"sources": lecture.get("sources")}, where, data, report, used, False)
            for camp in r.get("camps") or []:
                for cid in camp.get("candidats") or []:
                    check_ref("candidats", cid, where, data, report)

    check_plafonds(data, report)
    check_propos_uniques(data, report)
    check_non_lu(data, report)

    for name in ("entrees", "syntheses", "verifications", "justice"):
        for eid, e in data[name].items():
            where = f"{name}/{eid}"
            check_ref("candidats", e.get("candidat"), where, data, report)
            check_ref("themes", e.get("theme"), where, data, report)
            check_sourced(e, where, data, report, used, e.get("candidat") in demos)
            if name == "entrees":
                check_bilan(e, where, data, report)
                if m := PAS_LU.search(str(e.get("texte") or "")):
                    report.error(where, f"remarque de travail dans le texte affiché : « {m.group(0)} »")
            if name == "verifications" and not e.get("theme"):
                report.error(where, "affirmation vérifiée sans thème")
            # A supporter's record is shown on the page of the candidate they support, never on another's.
            if e.get("soutien"):
                check_ref("soutiens", e["soutien"], where, data, report)
                soutien = data["soutiens"].get(e["soutien"])
                if soutien and soutien.get("candidat") != e.get("candidat"):
                    report.error(where, f"soutien « {e['soutien']} » rattaché à un autre candidat")

    for sid, s in data["soutiens"].items():
        where, demo = f"soutiens/{sid}", s.get("candidat") in demos
        check_ref("candidats", s.get("candidat"), where, data, report)
        # The tag says how the support was given (official, rallying, favourable); without it the reader cannot tell.
        if not (s.get("ralliement") or {}).get("type"):
            report.error(f"{where} (ralliement)", "type de ralliement manquant (officiel, ralliement ou favorable)")
        check_sourced(s.get("ralliement") or {}, f"{where} (ralliement)", data, report, used, demo)
        for i, fonction in enumerate(s.get("fonctions") or []):
            check_sourced(fonction, f"{where} (fonctions[{i}])", data, report, used, demo)

    # One synthesis per candidate and theme: a second one would be shown twice and counted twice in the coverage.
    vues: dict[tuple, str] = {}
    for eid, s in sorted(data["syntheses"].items()):
        cle = (s.get("candidat"), s.get("theme"))
        if cle in vues:
            report.error(f"syntheses/{eid}", f"deuxième synthèse pour {cle[0]} × {cle[1]} (déjà syntheses/{vues[cle]})")
        else:
            vues[cle] = eid

    # One label per nature: « de campagne » since the candidacy, « ancienne » before it.
    for eid, e in data["entrees"].items():
        etiquette, depuis = e.get("etiquette"), None
        if etiquette:
            depuis = ((data["candidats"].get(e.get("candidat")) or {}).get("candidature") or {}).get("depuis")
            if not depuis:
                report.error(f"entrees/{eid}", "carte étiquetée : candidature.depuis manque sur la fiche du candidat")
        if depuis and (str(e.get("date")) >= str(depuis)) != (etiquette == "declaration_campagne"):
            report.error(
                f"entrees/{eid}", f"étiquette « {etiquette} » contraire à la date : candidature depuis le {depuis}"
            )

    # In a labelled column, a card known through the press alone is a campaign statement or an old position.
    colonnes = {(s.get("candidat"), s.get("theme")): set(s.get("releves") or {}) for s in data["syntheses"].values()}
    for eid, e in data["entrees"].items():
        colonne = colonnes.get((e.get("candidat"), e.get("theme")), set()) & set(e.get("questions") or [])
        types = {(data["sources"].get(i) or {}).get("type") for i in e.get("sources") or []}
        if colonne and not e.get("etiquette") and "primaire" not in types:
            report.error(f"entrees/{eid}", f"carte sans étiquette ni source primaire, reliée à {sorted(colonne)}")

    for eid, s in data["syntheses"].items():
        theme = data["themes"].get(s.get("theme"), {})
        questions = {q["id"] for q in theme.get("questions") or []}
        reponses = s.get("reponses") or {}
        for q in reponses:
            if q not in questions:
                report.error(f"syntheses/{eid}", f"question « {q} » absente du thème")
        for q, r in (s.get("releves") or {}).items():
            where = f"syntheses/{eid} (relevé « {q} »)"
            if q not in questions:
                report.error(where, "question absente du thème")
            if (r.get("etiquette") == "absence") == (q in reponses):
                report.error(where, "une absence n'a pas de réponse, toute autre étiquette en demande une")
            if str(r.get("date") or "") > str(r.get("recherche_le")):
                report.error(where, "position postérieure à la recherche")
            if r.get("etiquette") == "absence":
                continue
            # The card that details the answer carries the same label as the table.
            attendue = None if r.get("etiquette") == "programme_2027" else r.get("etiquette")
            cartes = [
                (e.get("etiquette"), str(e.get("date")))
                for e in data["entrees"].values()
                if (e.get("candidat"), e.get("theme")) == (s.get("candidat"), s.get("theme"))
                and e.get("rubrique") in ("mesure", "participation")
                and q in (e.get("questions") or [])
            ]
            if (attendue, str(r.get("date"))) not in cartes:
                report.error(
                    where,
                    f"aucune carte étiquetée « {attendue or 'position'} » et datée du {r.get('date')} pour cette réponse",
                )
        # The short layer only condenses a full answer: never a value without its text.
        for q, courte in (s.get("courtes") or {}).items():
            if q not in reponses:
                report.error(f"syntheses/{eid}", f"valeur courte « {q} » sans réponse complète")
                continue
            if len(str(reponses[q])) <= LONGUEUR_SANS_COURTE:
                report.error(
                    f"syntheses/{eid}",
                    f"valeur courte « {q} » inutile : la réponse complète fait au plus {LONGUEUR_SANS_COURTE} caractères",
                )
            for nombre in chiffres_absents(str(courte), str(reponses[q])):
                report.error(
                    f"syntheses/{eid}", f"chiffre « {nombre} » de la valeur courte « {q} » absent de la réponse"
                )

    # Same effort for all: a question searched for one candidate has a dated record for every candidate shown.
    suivis = {cid for cid, c in data["candidats"].items() if c.get("fiche") == "complete" and cid not in demos}
    releves: dict[tuple, set[str]] = {}
    for s in data["syntheses"].values():
        for q in s.get("releves") or {}:
            releves.setdefault((s.get("theme"), q), set()).add(s.get("candidat"))
    for (tid, q), faits in sorted(releves.items()):
        if manquants := sorted(suivis - faits):
            report.error(f"themes/{tid}", f"question « {q} » : relevé manquant pour {', '.join(manquants)}")

    for tid, t in data["themes"].items():
        where = f"themes/{tid}"
        check_dates(where, t, report)
        eg = t.get("etat_graphique")
        if eg:
            check_sourced(eg, f"{where} (etat_graphique)", data, report, used, False)
            # Every plotted value must already be written in the état des lieux, never entered only in the chart.
            textes = " ".join(str(i.get("texte", "")) for i in t.get("etat_des_lieux") or [])
            for serie in eg.get("series") or []:
                for p in serie.get("points") or []:
                    if not mentions(textes, p.get("valeur")):
                        report.error(
                            f"{where} (etat_graphique)",
                            f"{serie.get('libelle')} {p.get('annee')} : {p.get('valeur')} absent de l'état des lieux",
                        )

    for aid, a in data["avis"].items():
        where = f"avis/{aid}"
        check_ref("institutions", a.get("institution"), where, data, report)
        check_ref("themes", a.get("theme"), where, data, report)
        for cid in a.get("candidats") or []:
            check_ref("candidats", cid, where, data, report)
        all_demo = all(cid in demos for cid in a.get("candidats") or [])
        if is_demo_id(str(a.get("institution", ""))) and not all_demo:
            report.error(where, "institution fictive citée pour un candidat réel")
        check_sourced(a, where, data, report, used, all_demo)

    check_votes(data, report, used)

    for cid, c in data["corrections"].items():
        for name in ("candidats", "themes"):
            for ref in c.get(name) or []:
                check_ref(name, ref, f"corrections/{cid}", data, report)

    for sid in sorted(set(data["sources"]) - used - SOURCES_PAGES):
        report.warn(f"sources/{sid}", "source jamais citée")

    return report


def check_votes(data: dict, report: Report, used: set[str]) -> None:
    """Scrutins, careers and parties: references and sources (the labels themselves are tested in tests/)."""
    for sid, s in data["scrutins"].items():
        where = f"scrutins/{sid}"
        check_ref("themes", s.get("theme"), where, data, report)
        check_ref("scrutins", s.get("equivalent_senat"), where, data, report)
        for cid in s.get("candidats") or []:
            check_ref("candidats", cid, f"{where} (candidats)", data, report)
        check_sourced(s, where, data, report, used, False)
        check_arithmetique(s, where, report)
        for cid, v in (s.get("votes") or {}).items():
            check_ref("candidats", cid, f"{where} (votes.{cid})", data, report)
            if v.get("sources"):
                check_sourced(v, f"{where} (votes.{cid})", data, report, used, False)
    for pid, p in data["parcours"].items():
        where = f"parcours/{pid}"
        check_ref("candidats", p.get("candidat"), where, data, report)
        for champ in ("mandats", "gouvernement", "direction", "appartenances"):
            for i, periode in enumerate(p.get(champ) or []):
                check_sourced(periode, f"{where} ({champ}[{i}])", data, report, used, False)
                if champ in ("direction", "appartenances"):
                    check_ref("formations", periode.get("formation"), f"{where} ({champ}[{i}])", data, report)
    for fid, f in data["formations"].items():
        where = f"formations/{fid}"
        for i, g in enumerate(f.get("groupes") or []):
            check_sourced(g, f"{where} (groupes[{i}])", data, report, used, False)
        for src in f.get("sources") or []:
            used.add(src)
            check_ref("sources", src, where, data, report)


def url_normalisee(url: str) -> str:
    """Same page whatever the scheme, the www prefix, a trailing slash or an anchor."""
    u = re.sub(r"^https?://(www\.)?", "", url.strip())
    return u.split("#")[0].rstrip("/")


def check_arithmetique(s: dict, where: str, report: Report) -> None:
    """Totals of a scrutin: the groups add up to them, and votants = exprimés + abstentions, exprimés = pour + contre.

    An official page sometimes prints groups that do not add up: the scrutin then says so (`ecart_imprime: true`)
    and explains it in its note. A declared gap that does not exist is an error too.
    """
    t = s.get("totaux") or {}
    groupes = s.get("groupes") or []
    ecarts = [
        f"{k} : {sum(g.get(k, 0) for g in groupes)} par groupe, {t[k]} au total"
        for k in ("pour", "contre", "abstention")
        if k in t and sum(g.get(k, 0) for g in groupes) != t[k]
    ]
    if s.get("ecart_imprime"):
        if not ecarts:
            report.error(where, "ecart_imprime déclaré, mais les groupes donnent les totaux")
        if not s.get("note"):
            report.error(where, "ecart_imprime sans note qui l'explique")
    else:
        for e in ecarts:
            report.error(where, f"totaux ≠ somme des groupes ({e})")
    if {"exprimes", "pour", "contre"} <= t.keys() and t["exprimes"] != t["pour"] + t["contre"]:
        report.error(where, f"exprimés {t['exprimes']} ≠ pour {t['pour']} + contre {t['contre']}")
    if {"votants", "exprimes", "abstention"} <= t.keys() and t["votants"] != t["exprimes"] + t["abstention"]:
        report.error(where, f"votants {t['votants']} ≠ exprimés {t['exprimes']} + abstentions {t['abstention']}")


def coverage(data: dict) -> list[str]:
    """Markdown table: for each real complete candidate x theme, synthesis (S) and number of measures."""
    candidats = sorted(
        (cid for cid, c in data["candidats"].items() if c.get("fiche") == "complete" and not c.get("demo")),
        key=lambda cid: data["candidats"][cid].get("nom", cid),
    )
    themes = sorted(data["themes"], key=lambda tid: data["themes"][tid].get("ordre", 0))
    lines = ["| Thème | " + " | ".join(data["candidats"][c]["nom"] for c in candidats) + " |"]
    lines.append("|---" * (len(candidats) + 1) + "|")
    for tid in themes:
        cells = []
        for cid in candidats:
            has_synth = any(s.get("candidat") == cid and s.get("theme") == tid for s in data["syntheses"].values())
            n = sum(
                1
                for e in data["entrees"].values()
                if e.get("candidat") == cid
                and e.get("theme") == tid
                and e.get("rubrique") in ("mesure", "participation")
            )
            # ø = empty cell with a recorded reason (searched, programme awaited), · = nothing recorded.
            absent = tid in (data["candidats"][cid].get("absences") or {})
            cells.append(
                ("S " if has_synth else "") + (str(n) if n else ("" if has_synth else ("ø" if absent else "·")))
            )
        lines.append(f"| {data['themes'][tid].get('titre', tid)} | " + " | ".join(cells) + " |")
    return lines


def main(argv: list[str]) -> int:
    # Windows consoles default to a legacy code page; force UTF-8 for accents.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    content_dir = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent / "content"
    data = load(content_dir)
    report = run_checks(data)

    print("Couverture (S = synthèse, nombre = mesures, ø = vide avec raison notée, · = rien) :\n")
    print("\n".join(coverage(data)))
    print()
    for w in report.warnings:
        print(f"AVERTISSEMENT  {w}")
    for e in report.errors:
        print(f"ERREUR         {e}")
    print(f"\n{len(report.errors)} erreur(s), {len(report.warnings)} avertissement(s).")
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
