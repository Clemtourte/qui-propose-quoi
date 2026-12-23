"""Each check must fail on a faulty case, not only pass on the current state."""

from pathlib import Path

import pytest
from check_dist import main

ROBOTS = '<meta name="robots" content="noindex, nofollow" />'


def write(base: Path, rel: str, text: str) -> None:
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.delenv("PUBLIC_SHOW_DEMO", raising=False)
    write(tmp_path, "content/themes/sante.yaml", "titre: Santé\n")
    write(tmp_path, "content/candidats/dupont.yaml", "fiche: complete\n")
    write(tmp_path, "content/candidats/exemple.yaml", "fiche: complete\ndemo: true\n")
    write(tmp_path, "dist/_headers", "/*\n  X-Robots-Tag: noindex\n")
    write(tmp_path, "dist/robots.txt", "User-agent: *\nDisallow: /\n")
    write(tmp_path, "dist/index.html", f'{ROBOTS}<a href="/themes/sante/#a">x</a><a href="https://x.fr/n">y</a>')
    write(tmp_path, "dist/themes/sante/index.html", f'{ROBOTS}<h2 id="a">A</h2><a href="#a">x</a>')
    write(tmp_path, "dist/candidats/dupont/index.html", ROBOTS)
    return tmp_path


def run(site: Path, capsys) -> tuple[int, str]:
    code = main(["check_dist.py", str(site / "dist"), str(site / "content")])
    return code, capsys.readouterr().out


def test_valid_site(site, capsys):
    assert run(site, capsys)[0] == 0


@pytest.mark.parametrize(
    ("fichier", "texte", "attendu"),
    [
        ("index.html", f'{ROBOTS}<a href="/themes/absent/">x</a>', "lien cassé « /themes/absent/ »"),
        ("index.html", f'{ROBOTS}<a href="/themes/sante/#b">x</a>', "ancre absente « /themes/sante/#b »"),
        ("index.html", f'{ROBOTS}<img src="/absent.png">', "lien cassé « /absent.png »"),
        ("index.html", "<p>noindex</p>", "index.html: noindex manquant"),
        ("index.html", f"{ROBOTS}<p>[EXEMPLE] x</p>", "contenu fictif [EXEMPLE]"),
        ("_headers", "/*\n", "_headers: absent, ou"),
        ("robots.txt", "User-agent: *\nDisallow: /recherche/\n", "robots.txt: absent, ou"),
        ("themes/fantome/index.html", ROBOTS, "themes/fantome: page sans fiche"),
    ],
)
def test_faulty_site(site, capsys, fichier, texte, attendu):
    write(site, f"dist/{fichier}", texte)
    code, out = run(site, capsys)
    assert code == 1 and attendu in out


def test_missing_page(site, capsys):
    (site / "dist/candidats/dupont/index.html").unlink()
    code, out = run(site, capsys)
    assert code == 1 and "candidats/dupont: page attendue" in out


def test_empty_dist(tmp_path, capsys):
    (tmp_path / "dist").mkdir()
    assert run(tmp_path, capsys)[0] == 1
