"""Repository checks that neither the schemas nor check_content.py cover.

Errors (exit code 1):
- a secret, or an environment file, among the files git tracks or would add;
- a delivery placeholder (TODO, FIXME, « à compléter »...) in site code or in real content;
- a generated file edited by hand, missing, or that no script writes (scrutins and 2017/2022 promises).

Usage: uv run python checks/check_depot.py [repository_root]
"""

from __future__ import annotations

import functools
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

SECRETS = {
    "clé AWS": r"\bAKIA[0-9A-Z]{16}\b",
    "jeton GitHub": r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})",
    "clé privée": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "clé d'API (sk-)": r"(?<![\w-])sk-[A-Za-z0-9_-]{20,}",
    "jeton Slack": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "clé Google": r"\bAIza[0-9A-Za-z_-]{35}",
    "valeur secrète": r"(?i)(?:api_?key|api_?token|secret|password)\b[\"']?\s*[:=]\s*[\"'][^\"'\s]{12,}[\"']",
}
# YAML and shell usually write the value without quotes: only a long value mixing letters and digits counts, so that
# `token = readToken(source)` in code does not.
SECRETS["valeur secrète sans guillemets"] = (
    r"(?i)(?:api_?key|token|secret|password)[ \t]*[:=][ \t]*(?=[\w+/-]*\d)(?=[\w+/-]*[a-z])[\w+/-]{16,}={0,2}(?=\s|$)"
)
ENV_FILE = re.compile(r"(^|/)(\.env|\.dev\.vars)(\.(?!example$)[^/]+)?$")
PLACEHOLDER = re.compile(r"\b(TODO|FIXME|XXX|TBD)\b|\blorem ipsum\b|\[?\bà compléter\b", re.IGNORECASE)
# Fictional demonstration records, hidden in production.
DEMO_IDS = ("exemple", "modele", "temoin")

GENERATORS = (
    "donnees/votes/outils/ecrire_noyau.py",
    "donnees/votes/outils/ecrire_censures.py",
    "donnees/bilan/outils/ecrire_promesses.py",
)

# The scripts download (with curl) a page missing from the cache: here it must be reported, not fetched again.
HORS_LIGNE = """
import os, runpy, subprocess, sys
def refuser(commande, *args, **kwargs):
    raise SystemExit(f"page absente du cache : {commande[-1]}")
subprocess.run = refuser
sys.path.insert(0, os.path.dirname(sys.argv[1]))
runpy.run_path(sys.argv[1], run_name="__main__")
"""


def repo_files(root: Path) -> list[str]:
    """Files git tracks or would add (ignored files are left out)."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    return sorted({f for f in out.split("\0") if f and (root / f).is_file()})


@functools.cache
def read_text(path: Path) -> str | None:
    """Text of the file, or None for a binary one."""
    raw = path.read_bytes()
    return None if b"\0" in raw else raw.decode("utf-8", errors="replace")


def check_secrets(root: Path, files: list[str]) -> list[str]:
    errors = [f"{f}: fichier d'environnement versionné" for f in files if ENV_FILE.search(f)]
    for f in files:
        text = read_text(root / f)
        for name, pattern in SECRETS.items():
            for m in re.finditer(pattern, text or ""):
                # The value itself is never printed.
                errors.append(f"{f}:{text.count(chr(10), 0, m.start()) + 1}: secret probable ({name})")
    return errors


def is_demo(path: str) -> bool:
    parts = Path(path).with_suffix("").parts
    return any(p == d or p.startswith(f"{d}-") for p in parts for d in DEMO_IDS)


def check_placeholders(root: Path, files: list[str]) -> list[str]:
    errors = []
    for f in files:
        in_scope = f.startswith("src/") or (f.startswith("content/") and f.endswith(".yaml") and not is_demo(f))
        if not in_scope:
            continue
        for n, line in enumerate((read_text(root / f) or "").splitlines(), 1):
            m = PLACEHOLDER.search(line)
            if m:
                errors.append(f"{f}:{n}: texte provisoire « {m.group(0)} »")
    return errors


def generated_files(content: Path) -> set[Path]:
    """Files under content/ that only the scripts may write (relative paths)."""
    found = {p.relative_to(content) for p in (content / "scrutins").glob("*.yaml")}
    for p in (content / "entrees").rglob("*.yaml"):
        rel = p.relative_to(content)
        if not is_demo(rel.as_posix()) and re.search(
            r"^type_promesse: *['\"]?non_testee", p.read_text("utf-8"), re.MULTILINE
        ):
            found.add(rel)
    return found | {p.relative_to(content) for p in (content / "sources").glob("declaration-20*.yaml")}


# Written once, then possibly refined by hand: the scripts keep an existing source file.
CHAMPS_LIBRES = {"date_consultation", "titre"}


def compare_sources(actual: Path, expected: Path) -> list[str]:
    """Sources the scripts create: every field but the free ones must still be what the official page gives."""
    errors = []
    for fresh in sorted((expected / "sources").glob("*.yaml")):
        real = actual / "sources" / fresh.name
        if not real.is_file():
            errors.append(f"content/sources/{fresh.name}: source générée absente")
            continue
        a, b = (yaml.safe_load(p.read_text("utf-8")) for p in (real, fresh))
        for champ in sorted((a.keys() | b.keys()) - CHAMPS_LIBRES):
            if str(a.get(champ)) != str(b.get(champ)):
                errors.append(
                    f"content/sources/{fresh.name}: champ « {champ} » différent de celui que le script génère"
                )
    return errors


def compare_generated(actual: Path, expected: Path) -> list[str]:
    """Differences between the committed content and a fresh generation (line endings ignored)."""
    here, fresh = generated_files(actual), generated_files(expected)
    errors = [f"content/{p.as_posix()}: aucun script ne génère ce fichier" for p in sorted(here - fresh)]
    errors += [f"content/{p.as_posix()}: fichier généré absent" for p in sorted(fresh - here)]
    errors += [
        f"content/{p.as_posix()}: fichier généré modifié à la main (corriger le script ou le manifeste, puis régénérer)"
        for p in sorted(here & fresh)
        if (actual / p).read_text("utf-8") != (expected / p).read_text("utf-8")
    ]
    return errors


def prepare_copy(root: Path, copy: Path) -> None:
    """What the writing scripts read, and nothing they write: any output found afterwards comes from them."""
    for name in ("votes", "bilan"):
        ignore = shutil.ignore_patterns("*.zip", "pdf", "__pycache__")
        shutil.copytree(root / "donnees" / name, copy / "donnees" / name, ignore=ignore)
    shutil.copytree(root / "content" / "parcours", copy / "content" / "parcours")
    for name in ("scrutins", "sources"):
        (copy / "content" / name).mkdir()
    for candidat in (root / "content" / "entrees").iterdir():
        (copy / "content" / "entrees" / candidat.name).mkdir(parents=True)
    # ecrire_promesses.py stops when a source it cites has no file: copy the hand-written ones it names.
    names = (root / GENERATORS[-1]).read_text("utf-8")
    for source in (root / "content" / "sources").glob("*.yaml"):
        if source.stem in names and not source.stem.startswith("declaration-20"):
            shutil.copy(source, copy / "content" / "sources")


def check_generated(root: Path) -> list[str]:
    """Run the writing scripts in a temporary copy that holds none of their outputs, then compare."""
    with tempfile.TemporaryDirectory(prefix="qpq-genere-") as tmp:
        copy = Path(tmp)
        prepare_copy(root, copy)
        runs = [
            subprocess.Popen(
                [sys.executable, "-X", "utf8", "-B", "-c", HORS_LIGNE, script],
                cwd=copy,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
            )
            for script in GENERATORS
        ]
        outputs = [run.communicate()[0] for run in runs]
        failed = [
            f"{script}: échec de la régénération\n{out.strip()[-1500:]}"
            for script, run, out in zip(GENERATORS, runs, outputs, strict=True)
            if run.returncode
        ]
        if failed:
            return failed
        return compare_generated(root / "content", copy / "content") + compare_sources(
            root / "content", copy / "content"
        )


def check_yaml(root: Path, files: list[str]) -> list[str]:
    """Every YAML file parses (the manifests of donnees/ are read by no schema)."""
    errors = []
    for f in files:
        if f.startswith("donnees/") and f.endswith((".yaml", ".yml")):
            try:
                yaml.safe_load((root / f).read_text("utf-8"))
            except yaml.YAMLError as e:
                errors.append(f"{f}: YAML illisible ({str(e).splitlines()[0]})")
    return errors


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parent.parent
    files = repo_files(root)
    errors = check_secrets(root, files) + check_placeholders(root, files) + check_yaml(root, files)
    errors += check_generated(root)
    for e in errors:
        print(f"ERREUR         {e}")
    print(f"{len(files)} fichiers lus, {len(generated_files(root / 'content'))} fichiers générés comparés.")
    print(f"{len(errors)} erreur(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
