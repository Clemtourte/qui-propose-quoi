"""Each check must fail on a faulty case, not only pass on the current state."""

from pathlib import Path

import check_dist
import pytest
from check_dist import main

PARTAGE = """<link rel="canonical" href="https://x.fr/"><meta property="og:title" content="T">
<meta property="og:description" content="D"><meta property="og:url" content="https://x.fr/">
<meta property="og:image" content="https://x.fr/partage.png">"""
# Head common to every page: not indexed, with its sharing tags.
LEGAL = (
    "<p>a choisi de rester anonyme</p><p>Pas de contact, signalement par message pour l'instant.</p>"
    "<p>Cloudflare, Inc., 101 Townsend St</p><p>l'insertion gratuite d'une réponse</p>"
)
MENTIONS = '<a href="/mentions-legales/">Mentions légales</a>'
ROBOTS = f'<meta name="robots" content="noindex, nofollow" />{PARTAGE}{MENTIONS}'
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
    write(tmp_path, "dist/mentions-legales/index.html", ROBOTS + LEGAL)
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
        ("index.html", f"{ROBOTS}<p>Pas encore cherché</p>", "« Pas encore cherché » affichée"),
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


@pytest.mark.parametrize(
    ("fichier", "texte", "attendu"),
    [
        (
            "mentions-legales/index.html",
            ROBOTS + LEGAL.replace("Cloudflare", ""),
            "sans « Cloudflare, Inc., 101 Townsend St »",
        ),
        ("mentions-legales/index.html", ROBOTS + LEGAL.replace("anonyme", ""), "sans « rester anonyme »"),
        ("mentions-legales/index.html", ROBOTS + LEGAL.replace("Pas de contact", ""), "sans « Pas de contact"),
        ("mentions-legales/index.html", ROBOTS + LEGAL.replace("gratuite", ""), "sans « insertion gratuite"),
        ("index.html", f"{ROBOTS}<p>Appeler le 01 23 45 67 89</p>", "coordonnée non validée « 01 23 45 67 89 »"),
        ("index.html", f"{ROBOTS}<p>+33 1 23 45 67 89</p>", "coordonnée non validée « +33 1 23 45 67 89 »"),
        ("index.html", ROBOTS.replace(MENTIONS, ""), "index.html: lien vers les mentions légales manquant"),
        ("index.html", f"{ROBOTS}<p>Écrire à a.b@x.fr</p>", "coordonnée non validée « a.b@x.fr »"),
        ("index.html", f'{ROBOTS}<a href="mailto:a.b@x.fr">Écrire</a>', "coordonnée non validée « a.b@x.fr »"),
        (
            "index.html",
            f'{ROBOTS}<a href="tel:+33100000000">Appeler</a>',
            "coordonnée non validée « tel:+33100000000 »",
        ),
    ],
)
def test_legal_notice_and_contacts(site, capsys, fichier, texte, attendu):
    write(site, f"dist/{fichier}", texte)
    code, out = run(site, capsys)
    assert code == 1 and attendu in out


def test_approved_contacts_are_accepted(site, capsys, monkeypatch):
    monkeypatch.setattr(check_dist, "CONTACTS_PUBLICS", frozenset({"tel:+33100000000", "a.b@x.fr"}))
    write(site, "dist/index.html", f'{ROBOTS}<a href="tel:+33100000000">T</a><a href="mailto:a.b@x.fr">E</a>')
    assert run(site, capsys)[0] == 0


def test_source_of_the_criterion_is_linked_from_the_about_page(site, capsys):
    ligne = '<li data-themes data-candidats data-texte="x"><a href="https://x.fr/r">R</a></li>'
    write(site, "dist/sources/index.html", f"{ROBOTS}<p>1 source, chacune</p>{ligne}")
    write(site, "dist/a-propos/index.html", f'{ROBOTS}<a href="https://x.fr/r">R</a>')
    assert run(site, capsys)[0] == 0
    write(site, "dist/a-propos/index.html", ROBOTS)
    code, out = run(site, capsys)
    assert code == 1 and "donnée comme citée dans À propos" in out


@pytest.fixture
def avec_votes(site):
    write(site, "content/sources/page.yaml", "url: https://an.fr/scrutins/1\n")
    write(site, "content/sources/article.yaml", "url: https://presse.fr/a\n")
    write(site, "content/sources/mandat.yaml", "url: https://an.fr/depute\n")
    write(site, "content/sources/poste.yaml", "url: https://elysee.fr/poste\n")
    write(site, "content/sources/futur.yaml", "url: https://elysee.fr/futur\n")
    write(site, "content/scrutins/an-1.yaml", "date: 2023-03-20\nsources: [page, article]\n")
    write(
        site,
        "content/parcours/dupont.yaml",
        "mandats: [{debut: 2022-06-22, sources: [mandat]}]\n"
        "gouvernement: [{debut: 2022-07-04, sources: [poste]}, {debut: 2024-01-09, sources: [futur]}]\n",
    )
    return site


def vote(*urls: str, etiquette: str = "gouvernement") -> str:
    liens = "".join(f'<a href="{u}">s</a>' for u in urls)
    return f'{ROBOTS}<details class="detail" data-vote="dupont:an-1:{etiquette}"><summary>x</summary>{liens}</details>'


def test_vote_sources(avec_votes, capsys):
    write(avec_votes, "dist/candidats/dupont/index.html", vote("https://an.fr/scrutins/1", "https://elysee.fr/poste"))
    code, out = run(avec_votes, capsys)
    assert code == 0, out


@pytest.mark.parametrize(
    ("page", "attendu"),
    [
        (vote("https://an.fr/scrutins/1", "https://presse.fr/a"), "source étrangère https://presse.fr/a"),
        # A career period not running on the day of the vote does not back the label.
        (vote("https://an.fr/scrutins/1", "https://elysee.fr/futur"), "source étrangère https://elysee.fr/futur"),
        # A running period that is not the one behind the label is stray too, and the right one must be there.
        (vote("https://an.fr/scrutins/1", "https://an.fr/depute"), "source étrangère https://an.fr/depute"),
        (
            vote("https://an.fr/scrutins/1", "https://elysee.fr/poste", etiquette="personnel"),
            "source étrangère https://elysee.fr/poste",
        ),
        (vote("https://an.fr/scrutins/1"), "étiquette sans source de parcours"),
        (vote("https://an.fr/depute"), "page du scrutin non citée"),
        (ROBOTS, "aucun vote déplié"),
    ],
)
def test_vote_with_a_stray_or_missing_source(avec_votes, capsys, page, attendu):
    write(avec_votes, "dist/candidats/dupont/index.html", page)
    code, out = run(avec_votes, capsys)
    assert code == 1 and attendu in out


@pytest.mark.parametrize(("assemblee", "code"), [("senat", 0), ("an", 1)])
def test_senate_page_only_backs_a_senator(avec_votes, capsys, assemblee, code):
    write(avec_votes, "content/sources/senat.yaml", "url: https://senat.fr/s/2\n")
    write(avec_votes, "content/scrutins/senat-2.yaml", "date: 2023-03-20\nsources: [senat]\n")
    scrutin = "date: 2023-03-20\nsources: [page]\nequivalent_senat: senat-2\n"
    write(avec_votes, "content/scrutins/an-1.yaml", scrutin)
    mandat = f"mandats: [{{assemblee: {assemblee}, debut: 2022-06-22, sources: [mandat]}}]\n"
    write(avec_votes, "content/parcours/dupont.yaml", mandat)
    page = vote("https://an.fr/scrutins/1", "https://senat.fr/s/2", etiquette="personnel")
    write(avec_votes, "dist/candidats/dupont/index.html", page)
    obtenu, out = run(avec_votes, capsys)
    assert obtenu == code, out
    assert ("source étrangère https://senat.fr/s/2" in out) == bool(code)


def test_comparator_says_votes_are_apart(site, capsys):
    page = f'{ROBOTS}<h2 id="a">A</h2><section data-comparateur><th>Bilan et promesses passées</th></section>'
    write(site, "dist/themes/sante/index.html", page)
    code, out = run(site, capsys)
    assert code == 1 and "comparateur sans la mention" in out
    write(site, "dist/themes/sante/index.html", page.replace("passées", "passées, hors votes sur les grands textes"))
    assert run(site, capsys)[0] == 0


def test_empty_section_without_a_search_date_is_an_error(tmp_path):
    page = tmp_path / "candidats" / "dupont" / "index.html"
    vide = "<details><summary><h2>Justice</h2> <span>Rien trouvé</span></summary></details>"
    assert "sans date" in check_dist.check_vides_dates(tmp_path, {page: vide})[0]
    datee = vide.replace("trouvé", "trouvé au 24 décembre 2026")
    assert check_dist.check_vides_dates(tmp_path, {page: datee}) == []


@pytest.mark.parametrize("balise", ["td", "p"])
def test_reason_of_an_empty_cell_only_in_a_tooltip_is_an_error(tmp_path, balise):
    page = tmp_path / "themes" / "sante" / "index.html"
    vide = f'<{balise} class="nd" title="Recherché le 19 décembre">Rien</{balise}>'
    assert "infobulle" in check_dist.check_infobulles(tmp_path, {page: vide})[0]
    lien = f'<{balise} class="nd">Rien <a href="#carte-dupont">Pourquoi ?</a></{balise}>'
    assert check_dist.check_infobulles(tmp_path, {page: lien}) == []


TABLEAU = '<table><tr><th scope="col" id="c-a">A</th></tr><tr><th id="q-1">Q</th></tr><tr><td headers="q-1 c-a">x</td></tr></table>'


@pytest.mark.parametrize(
    ("avant", "apres", "attendu"),
    [
        ("", "", None),
        ('id="q-1"', "", "en-tête absent « q-1 »"),
        (' headers="q-1 c-a"', "", "1 cellule(s) de tableau sans en-tête désigné"),
        ('id="q-1"', 'scope="colgroup" id="q-1"', "en-tête de groupe de colonnes sans groupe"),
    ],
)
def test_table_cells_are_tied_to_their_headers(site, capsys, avant, apres, attendu):
    write(site, "dist/index.html", ROBOTS + TABLEAU.replace(avant, apres, 1))
    code, out = run(site, capsys)
    assert code == (1 if attendu else 0), out
    assert attendu is None or attendu in out


COLONNE = (
    '<details id="carte-a"></details><details id="carte-b"></details>'
    '<th scope="col" data-q="age">Âge <span class="compte" data-compte="1">1 / 2 position officielle 2027</span></th>'
    '<td data-q="age" data-releve="programme_2027">x</td><td class="nd" data-q="age" data-releve="absence">y</td>'
    '<td headers="cmp-q-age cmp-c-a" data-col="a" data-releve="programme_2027">x</td>'
    '<td headers="cmp-q-age cmp-c-b" data-col="b" data-releve="absence">y</td>'
)


@pytest.mark.parametrize(
    ("avant", "apres", "attendu"),
    [
        ("", "", None),
        ('data-compte="1">1 /', 'data-compte="2">2 /', "compteur de « age »"),
        ("1 / 2", "1 / 8", "compteur de « age »"),
        ('data-q="age" data-releve="absence"', 'data-q="age"', "tableau, « age »"),
        ('data-col="b" data-releve="absence"', 'data-col="b"', "comparateur, « age »"),
    ],
)
def test_column_count_must_match_the_data(tmp_path, avant, apres, attendu):
    for cid, etiquette in (("a", "programme_2027"), ("b", "absence"), ("sans-carte", "programme_2027")):
        fiche = f"candidat: {cid}\ntheme: sante\nreleves: {{age: {{etiquette: {etiquette}}}}}\n"
        write(tmp_path, f"content/syntheses/{cid}/sante.yaml", fiche)
    page = (tmp_path / "dist/themes/sante/index.html").resolve()
    errors = check_dist.check_releves(tmp_path / "dist", tmp_path / "content", {page: COLONNE.replace(avant, apres)})
    assert errors == [] if attendu is None else any(attendu in e for e in errors)
