"""Each check must fail on a faulty case, not only pass on the current state."""

from pathlib import Path

import pytest
from check_dist import main

PARTAGE = """<link rel="canonical" href="https://x.fr/"><meta property="og:title" content="T">
<meta property="og:description" content="D"><meta property="og:url" content="https://x.fr/">
<meta property="og:image" content="https://x.fr/partage.png">"""
# Head common to every page: not indexed, with its sharing tags.
ROBOTS = f'<meta name="robots" content="noindex, nofollow" />{PARTAGE}'
ENTETES = """/*
  X-Robots-Tag: noindex
  X-Content-Type-Options: nosniff
  Referrer-Policy: same-origin
  Permissions-Policy: camera=()
  Content-Security-Policy: frame-ancestors 'none'
"""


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
    write(tmp_path, "dist/_headers", ENTETES)
    write(tmp_path, "dist/partage.png", "image")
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


def registre(*lignes: str, annonce: int | None = None) -> str:
    n = len(lignes) if annonce is None else annonce
    return f"{ROBOTS}<p>{n} sources, chacune citée.</p><ul>{''.join(lignes)}</ul>"


LIGNE = '<li class="s" data-themes="sante" data-candidats="dupont"><p>x</p></li>'


def sources(annonce: str, listees: int) -> str:
    return f'<section class="sources"><summary>{annonce}</summary><ul>{"<li>x</li>" * listees}</ul></section>'


@pytest.fixture
def avec_sources(site):
    write(site, "dist/sources/index.html", registre(LIGNE, LIGNE))
    write(site, "dist/candidats/dupont/index.html", ROBOTS + sources("Voir les 2 sources", 2))
    return site


def test_source_counts_agree(avec_sources, capsys):
    assert run(avec_sources, capsys)[0] == 0
    # A single source is announced without a number.
    write(avec_sources, "dist/sources/index.html", registre(LIGNE))
    write(avec_sources, "dist/candidats/dupont/index.html", ROBOTS + sources("Voir la source", 1))
    assert run(avec_sources, capsys)[0] == 0


@pytest.mark.parametrize(
    ("page", "contenu", "attendu"),
    [
        ("candidats/dupont", ROBOTS + sources("Voir les 3 sources", 2), "3 sources annoncées, 2 listées, 2 dans"),
        ("candidats/dupont", ROBOTS + sources("Voir la source", 1), "1 sources annoncées, 1 listées, 2 dans"),
        ("sources", registre(LIGNE), "2 sources annoncées, 2 listées, 1 dans"),
        ("sources", registre(LIGNE, LIGNE, annonce=5), "sources: 2 sources listées, 5 annoncées"),
    ],
)
def test_source_counts_disagree(avec_sources, capsys, page, contenu, attendu):
    write(avec_sources, f"dist/{page}/index.html", contenu)
    code, out = run(avec_sources, capsys)
    assert code == 1 and attendu in out


def survol(*etats: str, explication: str = '<a class="hors" href="#a">x</a>') -> str:
    lignes = (f'<tr data-ligne="{e}"><th>x{explication if e == "hors_questions" else ""}</th></tr>' for e in etats)
    return f'{ROBOTS}<h2 id="a">A</h2><table>{"".join(lignes)}</table>'


BADGE = f'{ROBOTS}<a href="/themes/sante/" class="pret">Santé<span class="badge" title="x">2 / 3</span></a>'


@pytest.mark.parametrize(
    ("tableau", "attendu"),
    [
        (survol("reponses", "hors_questions", "vide"), None),
        (survol("reponses", "sans_position_2027", "vide"), "themes/sante annonce 2"),
        (survol("reponses", "hors_questions", explication=""), "sans réponse ni explication"),
    ],
)
def test_coverage_matches_the_overview(site, capsys, tableau, attendu):
    write(site, "dist/index.html", BADGE)
    write(site, "dist/themes/sante/index.html", tableau)
    code, out = run(site, capsys)
    assert code == (1 if attendu else 0) and (attendu or "") in out


@pytest.mark.parametrize(
    "texte",
    [
        "<p>Piste non lue : un article.</p>",
        "<p>Voir donnees/votes/index.</p>",
        '<span title="voir a-verifier.md">x</span>',
        "<p>Chiffre à re-vérifier</p>",
        "<p>Article  de Batiactu, &laquo; ouvert &raquo; hier.</p>",
    ],
)
def test_internal_text_on_a_page(site, capsys, texte):
    write(site, "content/sources/s1.yaml", "note_interne: Article de Batiactu, « ouvert » hier.\n")
    assert run(site, capsys)[0] == 0
    write(site, "dist/candidats/dupont/index.html", ROBOTS + texte)
    code, out = run(site, capsys)
    assert code == 1 and "candidats/dupont/index.html: " in out and "interne" in out


@pytest.mark.parametrize(
    ("avant", "apres", "attendu"),
    [
        ('property="og:description" content="D"', 'property="og:description" content=""', "og:description manquante"),
        ('<link rel="canonical" href="https://x.fr/">', "", "adresse canonique absente"),
        ("partage.png", "absente.png", "image de partage absente"),
    ],
)
def test_sharing_tags(site, capsys, avant, apres, attendu):
    write(site, "dist/candidats/dupont/index.html", ROBOTS.replace(avant, apres))
    code, out = run(site, capsys)
    assert code == 1 and attendu in out


def test_security_headers(site, capsys):
    write(site, "dist/_headers", ENTETES.replace("nosniff", ""))
    code, out = run(site, capsys)
    assert code == 1 and "nosniff" in out


@pytest.mark.parametrize(("accueil", "tableau"), [(BADGE, ROBOTS), (ROBOTS, survol("reponses"))])
def test_coverage_check_is_not_silent_when_markup_changes(site, capsys, accueil, tableau):
    write(site, "dist/index.html", accueil)
    write(site, "dist/themes/sante/index.html", f'{tableau}<h2 id="a">A</h2>')
    code, out = run(site, capsys)
    assert code == 1 and "comparaison impossible" in out


def test_coverage_is_read_whatever_the_attribute_order(site, capsys):
    write(
        site,
        "dist/index.html",
        BADGE.replace('href="/themes/sante/" class="pret"', 'class="pret" href="/themes/sante/"'),
    )
    write(site, "dist/themes/sante/index.html", survol("reponses"))
    code, out = run(site, capsys)
    assert code == 1 and "themes/sante annonce 2" in out
