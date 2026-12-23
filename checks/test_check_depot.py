"""Each check must fail on a faulty case, not only pass on the current state."""

import shutil
from pathlib import Path

import check_depot
import pytest
from check_depot import (
    check_generated,
    check_placeholders,
    check_secrets,
    check_yaml,
    compare_generated,
    compare_sources,
)

REPO = Path(__file__).resolve().parent.parent


def write(base: Path, rel: str, text: str) -> str:
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return rel


# Built in two pieces, so that this file does not trip the check it tests.
@pytest.mark.parametrize(
    "secret",
    [
        "AKIA" + "ABCDEFGHIJKLMNOP",
        "ghp_" + "a1B2" * 9,
        "-----BEGIN RSA " + "PRIVATE KEY-----",
        "sk-" + "ant-api03-abcdefghijklmnop",
        "CLOUDFLARE_API_TOKEN = " + '"abcdefghijklmnop"',
        "CLOUDFLARE_API_TOKEN: " + "abcdefghijklmnop1234",
        "export API_KEY=" + "abcdefghijklmnop1234",
    ],
)
def test_secret_is_an_error_and_is_not_printed(tmp_path, secret):
    f = write(tmp_path, "src/a.ts", f"// ligne 1\n{secret}\n")
    errors = check_secrets(tmp_path, [f])
    assert len(errors) == 1 and errors[0].startswith("src/a.ts:2:")
    assert secret not in errors[0]


def test_env_file_is_an_error_but_not_its_example(tmp_path):
    files = [write(tmp_path, f, "A=1\n") for f in (".env", "x/.env.local", ".dev.vars", ".env.example")]
    assert len(check_secrets(tmp_path, files)) == 3


def test_ordinary_url_is_not_a_secret(tmp_path):
    f = write(tmp_path, "content/sources/a.yaml", "url: https://x.fr/kasbarian-a-elon-musk-pour-sa-nomination-aux\n")
    assert check_secrets(tmp_path, [f]) == []


def test_code_reading_a_token_is_not_a_secret(tmp_path):
    f = write(tmp_path, "src/a.ts", "const token = readTokenFromHeaders2(request);\ntoken: string;\n")
    assert check_secrets(tmp_path, [f]) == []


def test_placeholders(tmp_path):
    bad = [
        write(tmp_path, "src/pages/a.astro", "<p>ok</p>\n<!-- TODO -->\n"),
        write(tmp_path, "content/entrees/le-pen/x.yaml", "texte: À compléter\n"),
    ]
    good = [
        write(tmp_path, "src/pages/b.astro", '<input placeholder="Un mot" />\n'),
        write(tmp_path, "content/entrees/exemple/x.yaml", "texte: TODO\n"),
        write(tmp_path, "content/a-verifier.md", "à compléter\n"),
    ]
    errors = check_placeholders(tmp_path, bad + good)
    assert [e.split(": ")[0] for e in errors] == ["src/pages/a.astro:2", "content/entrees/le-pen/x.yaml:1"]


def test_unreadable_manifest(tmp_path):
    f = write(tmp_path, "donnees/votes/manifeste.yaml", "a: [1\n")
    assert len(check_yaml(tmp_path, [f])) == 1


def test_generated_files(tmp_path):
    promesse = "type_promesse: non_testee\n"
    for base in ("reel", "attendu"):
        write(tmp_path, f"{base}/scrutins/an-1.yaml", "pour: 10\n")
        write(tmp_path, f"{base}/entrees/zemmour/p.yaml", promesse)
    # Fictional records are written by hand.
    write(tmp_path, "reel/entrees/modele/p.yaml", promesse)
    reel, attendu = tmp_path / "reel", tmp_path / "attendu"
    assert compare_generated(reel, attendu) == []

    write(tmp_path, "reel/scrutins/an-1.yaml", "pour: 11\n")
    write(tmp_path, "reel/scrutins/an-2.yaml", "pour: 1\n")
    (reel / "entrees/zemmour/p.yaml").unlink()
    errors = compare_generated(reel, attendu)
    assert len(errors) == 3
    assert "an-2.yaml: aucun script" in errors[0]
    assert "zemmour/p.yaml: fichier généré absent" in errors[1]
    assert "an-1.yaml: fichier généré modifié à la main" in errors[2]


def test_generated_sources(tmp_path):
    for base in ("reel", "attendu"):
        write(tmp_path, f"{base}/sources/an-1.yaml", "url: https://a.fr/1\ntitre: A\ndate_consultation: 2026-12-20\n")
    reel, attendu = tmp_path / "reel", tmp_path / "attendu"
    write(tmp_path, "reel/sources/an-1.yaml", "url: https://a.fr/1\ntitre: B\ndate_consultation: 2026-12-21\n")
    assert compare_sources(reel, attendu) == []
    write(tmp_path, "reel/sources/an-1.yaml", "url: https://a.fr/2\ntitre: A\n")
    assert ["« url »" in e for e in compare_sources(reel, attendu)] == [True]
    (reel / "sources/an-1.yaml").unlink()
    assert "absente" in compare_sources(reel, attendu)[0]


def test_missing_cached_page_is_an_error_even_online(tmp_path):
    """The scripts really run, on a copy whose list of censure motions was lost."""
    ignore = shutil.ignore_patterns("*.zip", "pdf", "__pycache__", "*motions_de_censure_depuis_1958*")
    shutil.copytree(REPO / "donnees", tmp_path / "donnees", ignore=ignore)
    shutil.copytree(REPO / "content" / "parcours", tmp_path / "content" / "parcours")
    for name in ("sources", "entrees"):
        (tmp_path / "content" / name).mkdir()
    errors = check_generated(tmp_path)
    assert any("page absente du cache : https://www.assemblee-nationale.fr/" in e for e in errors)


def test_exit_code(tmp_path, monkeypatch, capsys):
    f = write(tmp_path, "src/a.ts", "const a = 1;\n")
    monkeypatch.setattr(check_depot, "repo_files", lambda root: [f])
    monkeypatch.setattr(check_depot, "check_generated", lambda root: [])
    assert check_depot.main(["check_depot.py", str(tmp_path)]) == 0
    monkeypatch.setattr(check_depot, "check_generated", lambda root: ["content/scrutins/an-1.yaml: absent"])
    assert check_depot.main(["check_depot.py", str(tmp_path)]) == 1
    assert "an-1.yaml: absent" in capsys.readouterr().out
