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


FICHE = '<article data-verification="dupont-x"></article>'


@pytest.fixture
def verification(site):
    write(site, "content/verifications/dupont-x.yaml", "candidat: dupont\ntheme: sante\n")
    write(site, "content/verifications/exemple-x.yaml", "candidat: exemple\ntheme: sante\n")
    write(site, "dist/candidats/dupont/index.html", ROBOTS + FICHE)
    write(site, "dist/themes/sante/index.html", f'{ROBOTS}<h2 id="a">A</h2>{FICHE}')
    return site


def test_verification_on_both_pages(verification, capsys):
    assert run(verification, capsys)[0] == 0


@pytest.mark.parametrize("absentes", [["candidats/dupont"], ["themes/sante"], ["candidats/dupont", "themes/sante"]])
def test_verification_missing(verification, capsys, absentes):
    for page in absentes:
        write(verification, f"dist/{page}/index.html", f'{ROBOTS}<h2 id="a">A</h2>')
    code, out = run(verification, capsys)
    assert code == 1 and "verifications/dupont-x: affichée sur" in out
    assert "exemple-x" not in out


def test_verification_on_the_wrong_theme_or_without_record(verification, capsys):
    write(verification, "content/themes/logement.yaml", "titre: Logement\n")
    write(verification, "dist/themes/sante/index.html", f'{ROBOTS}<h2 id="a">A</h2>')
    write(verification, "dist/themes/logement/index.html", ROBOTS + FICHE + FICHE.replace("dupont-x", "inconnue"))
    code, out = run(verification, capsys)
    assert code == 1 and "verifications/dupont-x: affichée sur" in out and "verifications/inconnue" in out


def bilan(vue: str, entree: str = "dupont/sante-loi") -> str:
    return f'<article data-bilan="{vue}:{entree}"></article>'


@pytest.fixture
def avec_bilan(site):
    entree = "candidat: dupont\ntheme: sante\nrubrique: "
    write(site, "content/entrees/dupont/sante-loi.yaml", f"{entree}bilan\n")
    write(site, "content/entrees/dupont/sante-mesure.yaml", f"{entree}mesure\n")
    write(site, "content/entrees/dupont/soutien-loi.yaml", f"{entree}bilan\nsoutien: durand\n")
    write(site, "content/entrees/exemple/sante-loi.yaml", "candidat: exemple\ntheme: sante\nrubrique: bilan\n")
    write(site, "dist/candidats/dupont/index.html", ROBOTS + bilan("fiche"))
    write(site, "dist/themes/sante/index.html", f'{ROBOTS}<h2 id="a">A</h2>{bilan("carte")}{bilan("comparateur")}')
    return site


def test_bilan_on_every_view(avec_bilan, capsys):
    assert run(avec_bilan, capsys)[0] == 0


@pytest.mark.parametrize(
    ("page", "contenu"),
    [
        ("candidats/dupont", ""),
        ("themes/sante", bilan("carte")),
        ("themes/sante", bilan("comparateur")),
        ("themes/sante", bilan("carte") * 2 + bilan("comparateur")),
    ],
)
def test_bilan_missing_or_repeated(avec_bilan, capsys, page, contenu):
    write(avec_bilan, f"dist/{page}/index.html", f'{ROBOTS}<h2 id="a">A</h2>{contenu}')
    code, out = run(avec_bilan, capsys)
    assert code == 1 and "entrees/dupont/sante-loi: bilan affiché sur" in out


def test_bilan_without_record(avec_bilan, capsys):
    write(avec_bilan, "dist/index.html", f'{ROBOTS}<a href="/themes/sante/#a">x</a>{bilan("carte", "dupont/inconnue")}')
    code, out = run(avec_bilan, capsys)
    assert code == 1 and "entrees/dupont/inconnue: bilan affiché sur" in out


def absence(vue: str, texte: str = "Aucun bilan documenté sur ce thème au 1er mai 2026.") -> str:
    return f'<p class="nd" data-pagefind-ignore data-bilan-absent="{vue}:dupont">{texte}</p>'


CARTE = '<h2 id="a">A</h2><details id="carte-dupont"></details>'


def test_bilan_absent_on_both_views(site, capsys):
    write(site, "dist/themes/sante/index.html", ROBOTS + CARTE + absence("carte") + absence("comparateur"))
    assert run(site, capsys)[0] == 0


@pytest.mark.parametrize(
    ("contenu", "attendu"),
    [
        ("", "dupont (carte), ni bilan ni absence"),
        (absence("carte"), "dupont (comparateur), ni bilan ni absence"),
        (absence("carte") + absence("carte") + absence("comparateur"), "dupont (carte), ni bilan ni absence"),
        (
            absence("carte") + absence("comparateur") + bilan("carte"),
            "dupont (carte), ni bilan ni absence, ou les deux",
        ),
        (
            absence("carte") + absence("comparateur", "Aucun bilan documenté."),
            "(comparateur), absence de bilan sans date",
        ),
        (absence("carte").replace(" data-pagefind-ignore", ""), "dans l'index de recherche"),
        ("<div data-bilan-rappel>x</div>", "dans l'index de recherche"),
        ("<p>Aucun bilan saisi sur ce thème</p>", "« Aucun bilan saisi » encore affiché"),
    ],
)
def test_bilan_absent_faulty(site, capsys, contenu, attendu):
    write(site, "dist/themes/sante/index.html", ROBOTS + CARTE + contenu)
    code, out = run(site, capsys)
    assert code == 1 and attendu in out


def test_missing_page(site, capsys):
    (site / "dist/candidats/dupont/index.html").unlink()
    code, out = run(site, capsys)
    assert code == 1 and "candidats/dupont: page attendue" in out


def test_empty_dist(tmp_path, capsys):
    (tmp_path / "dist").mkdir()
    assert run(tmp_path, capsys)[0] == 1
