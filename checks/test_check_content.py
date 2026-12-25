from pathlib import Path

import pytest
import yaml
from check_content import SECTIONS_DATEES, coverage, defaut_note, load, main, run_checks

REPO_CONTENT = Path(__file__).resolve().parent.parent / "content"


def write(base: Path, rel: str, data: dict) -> None:
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def minimal_content(base: Path) -> Path:
    write(base, "sources/presse-1.yaml", {"url": "https://example.com/a", "type": "presse"})
    write(base, "sources/exemple-fictive.yaml", {"url": "https://example.org/b", "type": "presse"})
    write(base, "themes/retraites.yaml", {"titre": "Retraites", "ordre": 1, "questions": [{"id": "age"}]})
    write(
        base,
        "candidats/dupont.yaml",
        {
            "nom": "Dupont",
            "fiche": "complete",
            "selection": "elus_2024",
            "candidature": {"sources": ["presse-1"], "depuis": "2026-06-01"},
            "bilan_verifie_le": "2026-12-22",
            "derniere_verification": "2026-12-22",
            "recherches": {s: "Presse." for s in SECTIONS_DATEES},
            "derniere_recherche": {s: {"date": "2026-12-22", "piste": "presse"} for s in SECTIONS_DATEES},
        },
    )
    write(
        base,
        "candidats/exemple.yaml",
        {
            "nom": "Exemple",
            "fiche": "complete",
            "demo": True,
            "candidature": {"sources": ["exemple-fictive"]},
            "bilan_verifie_le": "2026-10-19",
        },
    )
    return base


def errors_for(base: Path) -> list[str]:
    return run_checks(load(base)).errors


def test_minimal_content_is_valid(tmp_path):
    assert errors_for(minimal_content(tmp_path)) == []


def test_full_page_without_date_of_past_record_search_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    dupont = {"nom": "Dupont", "candidature": {"sources": ["presse-1"]}}
    write(base, "candidats/dupont.yaml", dupont | {"fiche": "complete"})
    assert any("bilan_verifie_le manquant" in e for e in errors_for(base))
    write(base, "candidats/dupont.yaml", dupont | {"fiche": "courte"})
    assert errors_for(base) == []


def test_check_date_older_than_a_noted_search_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    dupont = yaml.safe_load((base / "candidats/dupont.yaml").read_text("utf-8"))
    notes = dupont["recherches"] | {"verifications": "Recherche identique pour tous, close le 23 décembre 2026."}
    write(base, "candidats/dupont.yaml", dupont | {"recherches": notes, "derniere_verification": "2026-12-22"})
    assert any("antérieure à une recherche notée (2026-12-23)" in e for e in errors_for(base))
    write(base, "candidats/dupont.yaml", dupont | {"recherches": notes, "derniere_verification": "2026-12-23"})
    assert errors_for(base) == []
    theme = {"titre": "Retraites", "ordre": 1, "questions": [{"id": "age"}], "derniere_verification": "2026-11-01"}
    write(base, "themes/retraites.yaml", theme | {"recherches": {"avis": "Recherché le 1er décembre 2026 : rien."}})
    assert any("themes/retraites" in e and "2026-12-01" in e for e in errors_for(base))


def test_sensitive_sections_say_when_and_where_one_searched(tmp_path):
    base = minimal_content(tmp_path)
    sections = SECTIONS_DATEES
    dupont = {
        "nom": "Dupont",
        "fiche": "complete",
        "selection": "elus_2024",
        "candidature": {"sources": ["presse-1"]},
        "bilan_verifie_le": "2026-12-22",
        "derniere_verification": "2026-12-24",
        "recherches": {s: "Presse." for s in sections},
    }
    faites = {s: {"date": "2026-12-24", "piste": "presse"} for s in sections}
    write(base, "candidats/dupont.yaml", dupont | {"derniere_recherche": faites})
    assert not [e for e in errors_for(base) if "derniere_recherche" in e]
    write(base, "candidats/dupont.yaml", dupont | {"derniere_recherche": {k: faites[k] for k in sections[:2]}})
    assert any("derniere_recherche.declarations manquante" in e for e in errors_for(base))
    tard = faites | {"justice": {"date": "2026-12-25", "piste": "presse"}}
    write(base, "candidats/dupont.yaml", dupont | {"derniere_recherche": tard})
    assert any("derniere_recherche.justice postérieure" in e for e in errors_for(base))
    sans_note = faites | {"soutiens": {"date": "2026-12-24", "piste": "presse"}}
    write(base, "candidats/dupont.yaml", dupont | {"derniere_recherche": sans_note})
    assert any("derniere_recherche.soutiens sans note" in e for e in errors_for(base))
    pas_encore = dupont["recherches"] | {"justice": "Pas encore cherché."}
    write(base, "candidats/dupont.yaml", dupont | {"recherches": pas_encore, "derniere_recherche": faites})
    assert any("derniere_recherche.justice sans note" in e for e in errors_for(base))


def test_selection_goes_with_the_full_page(tmp_path):
    base = minimal_content(tmp_path)
    dupont = {"nom": "Dupont", "candidature": {"sources": ["presse-1"]}, "bilan_verifie_le": "2026-12-22"}
    for fautif in ({"fiche": "complete"}, {"fiche": "courte", "selection": "elus_2024"}):
        write(base, "candidats/dupont.yaml", dupont | fautif)
        assert any("selection : obligatoire" in e for e in errors_for(base))


def test_missing_source_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(
        base,
        "entrees/dupont/m1.yaml",
        {
            "candidat": "dupont",
            "theme": "retraites",
            "rubrique": "mesure",
            "nature": "position",
            "sources": ["absente"],
        },
    )
    assert any("source inexistante « absente »" in e for e in errors_for(base))


def test_missing_source_in_autre_verdict_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(
        base,
        "verifications/dupont-x.yaml",
        {
            "candidat": "dupont",
            "theme": "retraites",
            "sources": ["presse-1"],
            "autres_verdicts": [{"sources": ["absente-1"]}],
        },
    )
    assert any("(autre verdict 1): source inexistante « absente-1 »" in e for e in errors_for(base))


def verification(texte: str, **champs) -> dict:
    propos = {"texte": texte, "date": "2026-11-08"}
    return {"candidat": "dupont", "theme": "retraites", "sources": ["presse-1"], "declaration": propos} | champs


def test_verification_without_theme_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(base, "verifications/dupont-x.yaml", verification("Un propos", theme=None))
    assert any("affirmation vérifiée sans thème" in e for e in errors_for(base))


def test_same_statement_twice_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(base, "verifications/dupont-a.yaml", verification("Non non (...) Non, il n'y a pas de fraude en France"))
    write(base, "verifications/dupont-b.yaml", verification("Non, il n'y a pas de fraude en France."))
    write(base, "verifications/dupont-c.yaml", verification("Les prix ont doublé depuis dix ans"))
    autre_jour = {"texte": "Non, il n'y a pas de fraude en France", "date": "2026-11-09"}
    write(base, "verifications/dupont-d.yaml", verification("", declaration=autre_jour))
    assert [e for e in errors_for(base) if "même propos" in e] == [
        "verifications/dupont-b: même propos que verifications/dupont-a (voir autres_verdicts)"
    ]


def test_same_statement_with_several_cuts_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    coupe = "Les prix montent [...] depuis vingt ans [...] partout en France"
    write(base, "verifications/dupont-a.yaml", verification(coupe))
    entier = "Les prix montent vite, depuis vingt ans au moins, partout en France"
    write(base, "verifications/dupont-b.yaml", verification(entier))
    assert any("dupont-b: même propos" in e for e in errors_for(base))


def test_same_statement_with_a_less_precise_date_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(base, "verifications/dupont-a.yaml", verification("Les prix ont doublé depuis dix ans"))
    au_mois = {"texte": "Les prix ont doublé depuis dix ans", "date": "2026-11"}
    write(base, "verifications/dupont-b.yaml", verification("", declaration=au_mois))
    assert any("dupont-b: même propos" in e for e in errors_for(base))


def test_missing_source_in_appui_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(
        base,
        "entrees/dupont/m1.yaml",
        {
            "candidat": "dupont",
            "theme": "retraites",
            "rubrique": "mesure",
            "nature": "position",
            "sources": ["presse-1"],
            "appui": {"sources": ["absente-1"], "donnees": [{"sources": ["absente-2"]}]},
        },
    )
    errors = errors_for(base)
    assert any("source inexistante « absente-1 »" in e for e in errors)
    assert any("source inexistante « absente-2 »" in e for e in errors)


def test_judgement_without_author_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(
        base,
        "entrees/dupont/j1.yaml",
        {"candidat": "dupont", "rubrique": "soutien_adversaire", "nature": "jugement", "sources": ["presse-1"]},
    )
    assert any("jugement sans auteur" in e for e in errors_for(base))


def test_fictional_source_in_real_content_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(
        base,
        "entrees/dupont/m2.yaml",
        {"candidat": "dupont", "rubrique": "mesure", "nature": "fait", "sources": ["exemple-fictive"]},
    )
    assert any("source fictive" in e for e in errors_for(base))


def test_excluded_domain_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(base, "sources/mauvaise.yaml", {"url": "https://www.elyseescope.com/x", "type": "presse"})
    assert any("domaine exclu" in e for e in errors_for(base))


def test_unknown_question_in_synthesis_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(
        base,
        "syntheses/dupont/retraites.yaml",
        {"candidat": "dupont", "theme": "retraites", "reponses": {"inconnue": "x"}, "sources": ["presse-1"]},
    )
    assert any("question « inconnue »" in e for e in errors_for(base))


def test_coverage_excludes_demo_candidates(tmp_path):
    table = "\n".join(coverage(load(minimal_content(tmp_path))))
    assert "Dupont" in table
    assert "Exemple" not in table


def test_repository_content_passes():
    assert main(["check_content.py", str(REPO_CONTENT)]) == 0


def test_absence_with_unknown_theme_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(
        base,
        "candidats/dupont.yaml",
        {
            "nom": "Dupont",
            "fiche": "complete",
            "candidature": {"sources": ["presse-1"]},
            "absences": {"inconnu": {"statut": "non_trouve"}},
        },
    )
    assert any("thème inexistant « inconnu »" in e for e in errors_for(base))


def test_absence_contradicting_a_synthesis_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(
        base,
        "candidats/dupont.yaml",
        {
            "nom": "Dupont",
            "fiche": "complete",
            "candidature": {"sources": ["presse-1"]},
            "absences": {"retraites": {"statut": "non_trouve", "sources": ["presse-1"]}},
        },
    )
    write(
        base,
        "syntheses/dupont/retraites.yaml",
        {"candidat": "dupont", "theme": "retraites", "phrase": "x", "sources": ["presse-1"]},
    )
    assert any("case déclarée vide alors qu'une synthèse existe" in e for e in errors_for(base))


def synthesis(base: Path, **extra) -> None:
    data = {
        "candidat": "dupont",
        "theme": "retraites",
        "reponses": {"age": "60 ans, puis 62 ans"},
        "sources": ["presse-1"],
    }
    data.update(extra)
    write(base, "syntheses/dupont/retraites.yaml", data)


LONG_ANSWER = "60 ans dans un premier temps, puis 62 ans pour les carrières commencées après 25 ans"


def test_short_value_figures_must_come_from_full_answer(tmp_path):
    base = minimal_content(tmp_path)
    synthesis(base, reponses={"age": LONG_ANSWER}, courtes={"age": "60 puis 62 ans"})
    assert errors_for(base) == []
    synthesis(base, reponses={"age": LONG_ANSWER}, courtes={"age": "61 ans"})
    assert any("chiffre « 61 » de la valeur courte « age » absent" in e for e in errors_for(base))


def test_short_value_of_a_short_answer_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    synthesis(base, courtes={"age": "60 puis 62 ans"})
    assert any("valeur courte « age » inutile" in e for e in errors_for(base))


def test_short_value_without_full_answer_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    synthesis(base, reponses={}, courtes={"age": "60 ans"})
    assert any("valeur courte « age » sans réponse complète" in e for e in errors_for(base))


def test_number_is_matched_whole():
    from check_content import mentions

    assert mentions("de 160 à 168 trimestres", 160)
    assert not mentions("de 160 à 168 trimestres", 60)
    assert mentions("déficit de 0,9 point", 0.9)
    assert not mentions("14,2 %", 14)


def test_etat_chart_value_must_be_written_in_etat_des_lieux(tmp_path):
    base = minimal_content(tmp_path)
    theme = {
        "titre": "Retraites",
        "ordre": 1,
        "questions": [{"id": "age"}],
        "etat_des_lieux": [{"nature": "fait", "texte": "Dépenses : 14,1 % du PIB.", "sources": ["presse-1"]}],
        "etat_graphique": {
            "sources": ["presse-1"],
            "series": [
                {"libelle": "Dépenses", "points": [{"annee": 2025, "valeur": 14.1}, {"annee": 2070, "valeur": 15.3}]}
            ],
        },
    }
    write(base, "themes/retraites.yaml", theme)
    errors = errors_for(base)
    assert any("Dépenses 2070 : 15.3 absent" in e for e in errors)
    assert not any("2025" in e for e in errors)


def test_quick_read_figures_must_come_from_main_proposals(tmp_path):
    base = minimal_content(tmp_path)
    candidat = {
        "nom": "Dupont",
        "fiche": "complete",
        "selection": "elus_2024",
        "bilan_verifie_le": "2026-12-22",
        "derniere_verification": "2026-12-22",
        "recherches": {s: "Presse." for s in SECTIONS_DATEES},
        "derniere_recherche": {s: {"date": "2026-12-22", "piste": "presse"} for s in SECTIONS_DATEES},
        "candidature": {"sources": ["presse-1"]},
        "en_30_secondes": {
            "sources": ["presse-1"],
            "propose": ["Retraite à 65 ans et 250 000 postes en moins."],
            "essentiel": ["Retraite à 65 ans", "250 000 postes en moins"],
        },
    }
    write(base, "candidats/dupont.yaml", candidat)
    assert errors_for(base) == []
    candidat["en_30_secondes"]["essentiel"] = ["Retraite à 64 ans"]
    write(base, "candidats/dupont.yaml", candidat)
    assert any("chiffre « 64 » absent" in e for e in errors_for(base))


def test_supporter_of_another_candidate_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(
        base, "candidats/martin.yaml", {"nom": "Martin", "fiche": "complete", "candidature": {"sources": ["presse-1"]}}
    )
    write(
        base,
        "soutiens/durand.yaml",
        {"nom": "Durand", "candidat": "martin", "ralliement": {"sources": ["presse-1"]}},
    )
    write(
        base,
        "entrees/dupont/soutien.yaml",
        {"candidat": "dupont", "soutien": "durand", "nature": "fait", "sources": ["presse-1"]},
    )
    assert any("rattaché à un autre candidat" in e for e in errors_for(base))


def test_supporter_without_source_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(base, "soutiens/durand.yaml", {"nom": "Durand", "candidat": "dupont", "ralliement": {"sources": []}})
    assert any("soutiens/durand (ralliement)" in e for e in errors_for(base))


def test_scrutin_with_unknown_source_or_candidate_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(
        base,
        "scrutins/an-17-1.yaml",
        {
            "assemblee": "an",
            "titre": "t",
            "theme": "retraites",
            "votes": {"inconnu": {"position": "pour"}},
            "sources": ["absente"],
        },
    )
    errors = errors_for(base)
    assert any("source inexistante « absente »" in e for e in errors)
    assert any("candidats inexistant « inconnu »" in e for e in errors)


def test_scrutin_kept_for_unknown_candidate_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(base, "scrutins/an-17-2.yaml", {"assemblee": "an", "titre": "t", "candidats": ["personne"], "sources": []})
    assert any("an-17-2 (candidats)" in e and "« personne »" in e for e in errors_for(base))


def test_two_sources_with_the_same_url_are_an_error(tmp_path):
    base = minimal_content(tmp_path)
    # Same page: other scheme, www prefix, trailing slash and anchor.
    write(base, "sources/presse-2.yaml", {"url": "http://www.example.com/a/#titre", "type": "presse"})
    errors = errors_for(base)
    assert any("sources/presse-2" in e and "même URL que sources/presse-1" in e for e in errors)
    assert not any(e.startswith("sources/presse-1") for e in errors)


def test_supporter_without_rally_type_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    ralliement = {"texte": "t", "date": "2026-12-01", "sources": ["presse-1"]}
    write(base, "soutiens/durand.yaml", {"nom": "Durand", "candidat": "dupont", "ralliement": ralliement})
    assert any("soutiens/durand (ralliement): type de ralliement manquant" in e for e in errors_for(base))
    write(
        base,
        "soutiens/durand.yaml",
        {"nom": "Durand", "candidat": "dupont", "ralliement": {**ralliement, "type": "officiel"}},
    )
    assert not any("type de ralliement" in e for e in errors_for(base))


def test_supporters_and_movements_are_capped_and_sourced(tmp_path):
    base = minimal_content(tmp_path)
    ralliement = {"texte": "t", "date": "2026-12-01", "sources": ["presse-1"], "type": "officiel"}
    for i in range(5):
        write(base, f"soutiens/s{i}.yaml", {"nom": f"S{i}", "candidat": "dupont", "ralliement": ralliement})
    assert not any("soutiens détaillés" in e for e in errors_for(base))
    write(base, "soutiens/s5.yaml", {"nom": "S5", "candidat": "dupont", "ralliement": ralliement})
    assert any("6 soutiens détaillés, 5 au plus" in e for e in errors_for(base))

    path = base / "candidats/dupont.yaml"
    candidat = yaml.safe_load(path.read_text(encoding="utf-8"))
    mouvement = {"date": "2026-12-01", "texte": "t", "sources": ["presse-1"]}
    write(base, "candidats/dupont.yaml", {**candidat, "mouvements_soutiens": [mouvement] * 3})
    assert not any("mouvements_soutiens" in e for e in errors_for(base))
    write(base, "candidats/dupont.yaml", {**candidat, "mouvements_soutiens": [mouvement] * 4})
    assert any("plus de 3 mouvements" in e for e in errors_for(base))
    write(base, "candidats/dupont.yaml", {**candidat, "mouvements_soutiens": [{**mouvement, "sources": []}]})
    assert any("mouvements_soutiens[0]" in e and "aucune source" in e for e in errors_for(base))


def test_second_synthesis_for_the_same_candidate_and_theme_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    synthese = {"candidat": "dupont", "theme": "retraites", "phrase": "p", "sources": ["presse-1"]}
    write(base, "syntheses/dupont/retraites.yaml", synthese)
    write(base, "syntheses/dupont/retraites-bis.yaml", synthese)
    errors = errors_for(base)
    assert any(
        "syntheses/dupont/retraites-bis" in e and "deuxième synthèse pour dupont × retraites" in e for e in errors
    )


def scrutin(**champs) -> dict:
    base = {
        "assemblee": "an",
        "titre": "t",
        "sources": ["presse-1"],
        "totaux": {"votants": 10, "exprimes": 9, "pour": 6, "contre": 3, "abstention": 1},
        "groupes": [{"nom": "A", "pour": 6, "contre": 1, "abstention": 1}, {"nom": "B", "contre": 2}],
    }
    return {**base, **champs}


def test_scrutin_totals_must_match_the_groups(tmp_path):
    base = minimal_content(tmp_path)
    write(base, "scrutins/an-17-1.yaml", scrutin())
    assert errors_for(base) == []
    write(base, "scrutins/an-17-1.yaml", scrutin(groupes=[{"nom": "A", "pour": 5, "contre": 3, "abstention": 1}]))
    assert any("totaux ≠ somme des groupes (pour : 5 par groupe, 6 au total)" in e for e in errors_for(base))


def test_scrutin_vote_counts_must_add_up(tmp_path):
    base = minimal_content(tmp_path)
    totaux = {"votants": 11, "exprimes": 8, "pour": 6, "contre": 3, "abstention": 1}
    write(base, "scrutins/an-17-1.yaml", scrutin(totaux=totaux))
    errors = errors_for(base)
    assert any("exprimés 8 ≠ pour 6 + contre 3" in e for e in errors)
    assert any("votants 11 ≠ exprimés 8 + abstentions 1" in e for e in errors)


def test_printed_gap_must_be_declared_explained_and_real(tmp_path):
    base = minimal_content(tmp_path)
    faux = [{"nom": "A", "pour": 5, "contre": 3, "abstention": 1}]
    write(base, "scrutins/an-17-1.yaml", scrutin(groupes=faux, ecart_imprime=True, note="Écart imprimé."))
    assert errors_for(base) == []
    write(base, "scrutins/an-17-1.yaml", scrutin(groupes=faux, ecart_imprime=True))
    assert any("ecart_imprime sans note" in e for e in errors_for(base))
    write(base, "scrutins/an-17-1.yaml", scrutin(ecart_imprime=True, note="n"))
    assert any("ecart_imprime déclaré, mais les groupes donnent les totaux" in e for e in errors_for(base))


def promesse(base: Path, **champs) -> list[str]:
    entree = {
        "candidat": "dupont",
        "theme": "retraites",
        "rubrique": "promesse",
        "nature": "position",
        "type_promesse": "non_testee",
        "sort_2027": "reprise",
        "sources": ["presse-1"],
    } | champs
    write(base, "entrees/dupont/p1.yaml", {k: v for k, v in entree.items() if v is not None})
    return errors_for(base)


def test_untested_promise_with_its_fate_is_valid(tmp_path):
    assert promesse(minimal_content(tmp_path)) == []


def test_untested_promise_takes_no_status_and_needs_its_fate(tmp_path):
    errors = promesse(minimal_content(tmp_path), statut="non_tenue", sort_2027=None)
    assert any("pas de statut de réalisation" in e for e in errors)
    assert any("sans sort en 2027" in e for e in errors)


def test_tested_promise_needs_a_status_from_an_act_or_a_report(tmp_path):
    errors = promesse(minimal_content(tmp_path), type_promesse="testee", sort_2027=None)
    assert any("sans statut" in e for e in errors)
    assert any("ni rapport d'institution" in e for e in errors)


def test_promise_without_type_or_theme_is_an_error(tmp_path):
    errors = promesse(minimal_content(tmp_path), type_promesse=None, theme=None)
    assert any("type_promesse manquant" in e for e in errors)
    assert any("sans thème" in e for e in errors)


def bilan(base: Path, nom: str = "b1", **champs) -> list[str]:
    entree = {
        "candidat": "dupont",
        "theme": "retraites",
        "rubrique": "bilan",
        "type_bilan": "decision",
        "nature": "fait",
        "sources": ["acte"],
    } | champs
    write(base, "sources/acte.yaml", {"url": "https://example.com/acte", "type": "primaire"})
    write(base, f"entrees/dupont/{nom}.yaml", {k: v for k, v in entree.items() if v is not None})
    return errors_for(base)


def test_decision_sourced_by_an_act_is_valid(tmp_path):
    assert bilan(minimal_content(tmp_path)) == []


def test_record_needs_a_type_and_a_decision_needs_an_act(tmp_path):
    base = minimal_content(tmp_path)
    assert any("sans type_bilan" in e for e in bilan(base, type_bilan=None))
    assert any("ni rapport d'institution" in e for e in bilan(base, sources=["presse-1"]))


def test_more_than_four_decisions_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    for n in range(4):
        assert bilan(base, nom=f"b{n}") == []
    assert any("5 décisions saisies, plafond 4" in e for e in bilan(base, nom="b4"))


def test_aggregator_alone_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(base, "sources/agregateur-1.yaml", {"url": "https://example.net/a", "type": "agregateur"})
    entree = {"candidat": "dupont", "theme": "retraites", "rubrique": "mesure", "nature": "position"}
    write(base, "entrees/dupont/m1.yaml", {**entree, "sources": ["agregateur-1"]})
    assert any("uniquement des sources de type agrégateur" in e for e in errors_for(base))
    write(base, "entrees/dupont/m1.yaml", {**entree, "sources": ["agregateur-1", "presse-1"]})
    assert errors_for(base) == []


@pytest.mark.parametrize(
    "note",
    [
        "Article lu en entier.",
        "Page non lue.",
        "PDF, pages 12 à 14, relu le 3 novembre.",
        "Site inaccessible (403).",
        "Vu dans donnees/bilan/pages.",
        "Le candidat dit « oui.",
        "» repris par l'AFP.",
        "Chiffre à vérifier.",
        "Date tirée du nom du fichier.",
        "Page publiée le 21 mai 2026, selon ses métadonnées.",
        "Fichier CSV officiel (matricule 04033B).",
    ],
)
def test_workshop_note_is_an_error(tmp_path, note):
    base = minimal_content(tmp_path)
    source = {"url": "https://example.com/a", "type": "presse"}
    write(base, "sources/presse-1.yaml", source | {"note": note})
    assert any("sources/presse-1: note affichée" in e for e in errors_for(base))
    write(base, "sources/presse-1.yaml", source | {"note_interne": f"{note} Écarté le 26 décembre 2026 : sans objet."})
    assert errors_for(base) == []


def test_reader_note_is_valid():
    assert defaut_note("Article en anglais (« The Guardian »), en partie réservé aux abonnés.") is None
    assert defaut_note("Jour de publication non affiché.") is None


GROUPE = {"liste": "direction", "debut": "2022-06"}


@pytest.mark.parametrize(
    ("fonction", "fin", "attendu"),
    [
        ({"intitule": "présidente du groupe X", "periode": GROUPE}, None, None),
        ({"intitule": "présidente du groupe X", "periode": GROUPE}, "2026-10-27", "période terminée"),
        ({"intitule": "ancienne présidente du groupe X", "periode": GROUPE}, "2026-10-27", None),
        ({"intitule": "ancienne présidente du groupe X", "periode": GROUPE}, None, "présentée comme ancienne"),
        ({"intitule": "présidente du groupe X"}, None, "doit renvoyer à une période"),
        ({"intitule": "Députée du Nord"}, None, "doit renvoyer à une période"),
        ({"intitule": "députée européenne"}, None, None),
        ({"intitule": "Maire de Lille"}, None, None),
        ({"intitule": "sénatrice", "periode": GROUPE | {"debut": "2020"}}, None, "période absente du parcours"),
        ({"intitule": "Maire de Lille", "sources": ["absente"]}, None, "source inexistante"),
    ],
)
def test_header_function_follows_the_career(tmp_path, fonction, fin, attendu):
    base = minimal_content(tmp_path)
    data = load(base)
    periode = {"debut": "2022-06", "type": "president_groupe", "sources": ["presse-1"]} | ({"fin": fin} if fin else {})
    data["parcours"]["dupont"] = {"candidat": "dupont", "direction": [periode]}
    data["candidats"]["dupont"]["fonctions"] = [{"sources": ["presse-1"]} | fonction]
    erreurs = [e for e in run_checks(data).errors if "fonctions" in e]
    assert any(attendu in e for e in erreurs) if attendu else erreurs == []


def test_ended_group_presidency_and_typed_check_date_are_errors(tmp_path):
    data = load(minimal_content(tmp_path))
    dupont = data["candidats"]["dupont"]
    dupont["en_30_secondes"] = {"parcours": "Présidente du groupe X.", "sources": ["presse-1"]}
    dupont["programme_statut"] = {"libelle": "Programme partiel, vérifié le 20 octobre 2026", "sources": ["presse-1"]}
    data["parcours"]["dupont"] = {
        "candidat": "dupont",
        "direction": [{"debut": "2022-06", "fin": "2026-10-27", "type": "president_groupe", "sources": ["presse-1"]}],
    }
    erreurs = run_checks(data).errors
    assert any("présidence de groupe terminée" in e for e in erreurs)
    assert any("date de vérification recopiée" in e for e in erreurs)


def test_correction_of_an_unknown_page_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(base, "corrections/a.yaml", {"date": "2026-12-23", "candidats": ["dupont"], "themes": ["absent"]})
    assert [e for e in errors_for(base) if "corrections/a" in e and "absent" in e]


def test_function_check_date_needs_a_source_consulted_since(tmp_path):
    data = load(minimal_content(tmp_path))
    fonction = {"intitule": "Maire de Lille", "verifie_le": "2026-12-23", "sources": ["presse-1"]}
    data["candidats"]["dupont"]["fonctions"] = [fonction]
    data["sources"]["presse-1"]["date_consultation"] = "2026-10-20"
    assert any("aucune source citée n'a été consultée depuis" in e for e in run_checks(data).errors)
    data["sources"]["presse-1"]["date_consultation"] = "2026-12-23"
    assert run_checks(data).errors == []


def test_old_function_outside_the_career_is_a_warning(tmp_path):
    data = load(minimal_content(tmp_path))
    data["sources"]["presse-1"]["date_consultation"] = "2020-01-01"
    fonction = {"intitule": "Président du parti X", "verifie_le": "2020-01-01", "sources": ["presse-1"]}
    data["candidats"]["dupont"]["fonctions"] = [fonction]
    assert any("à revérifier" in w for w in run_checks(data).warnings)
    fonction["intitule"] = "ancien président du parti X"
    assert not any("à revérifier" in w for w in run_checks(data).warnings)


def test_former_group_president_in_the_career_text_is_valid(tmp_path):
    data = load(minimal_content(tmp_path))
    data["candidats"]["dupont"]["en_30_secondes"] = {
        "parcours": "Ancienne présidente du groupe X.",
        "sources": ["presse-1"],
    }
    periode = {"debut": "2022-06", "fin": "2026-10-27", "type": "president_groupe", "sources": ["presse-1"]}
    data["parcours"]["dupont"] = {"candidat": "dupont", "direction": [periode]}
    assert run_checks(data).errors == []


def test_reading_remark_in_an_entry_is_an_error(tmp_path):
    data = load(minimal_content(tmp_path))
    entree = {"candidat": "dupont", "theme": "retraites", "rubrique": "mesure", "nature": "position"}
    data["entrees"]["dupont/m1"] = entree | {"texte": "L'entretien n'a pas été lu.", "sources": ["presse-1"]}
    assert any("remarque de travail dans le texte" in e for e in run_checks(data).errors)


@pytest.mark.parametrize(
    "note",
    [
        "Le rapport n'a pas été ouvert.",
        "Le PDF n'a pas pu être rouvert.",
        "Chiffres cités sans avoir été consultés directement.",
        "Article repéré sans pouvoir être lu.",
        "Seul le début a été lu.",
        "Note non lue.",
        "Article réservé aux abonnés.",
    ],
)
def test_unread_document_needs_a_dated_reason(tmp_path, note):
    data = load(minimal_content(tmp_path))
    data["sources"]["presse-1"]["note_interne"] = note
    assert any("écarté le" in e for e in run_checks(data).errors)
    data["sources"]["presse-1"]["note_interne"] = f"{note} Écarté le 26 décembre 2026 : seul l'article sert."
    assert not any("écarté le" in e for e in run_checks(data).errors)


def test_a_reason_given_far_away_does_not_cover_an_unread_document(tmp_path):
    data = load(minimal_content(tmp_path))
    raison = "Écarté le 26 décembre 2026 : un autre article."
    data["themes"]["retraites"]["recherches"] = {"avis": f"Rapport non lu. {'Autre recherche. ' * 30}{raison}"}
    assert any("« non lu »" in e for e in run_checks(data).errors)
    data["themes"]["retraites"]["recherches"] = {"avis": f"Rapport non lu. {raison}"}
    assert not any("« non lu »" in e for e in run_checks(data).errors)


def releve(base: Path, etiquette: str, **extra) -> None:
    fiche = {"etiquette": etiquette, "recherche_le": "2026-12-25", "piste": "Programme."}
    if etiquette != "absence":
        fiche["date"] = "2026-10-10"
    synthesis(base, releves={"age": fiche | extra})


def carte(base: Path, **extra) -> None:
    data = {
        "candidat": "dupont",
        "theme": "retraites",
        "rubrique": "mesure",
        "nature": "position",
        "date": "2026-10-10",
        "questions": ["age"],
        "sources": ["presse-1"],
    }
    write(base, "entrees/dupont/age.yaml", data | extra)


def test_press_card_of_a_labelled_column_needs_a_label(tmp_path):
    base = minimal_content(tmp_path)
    releve(base, "programme_2027")
    carte(base)
    assert any("carte sans étiquette" in e for e in errors_for(base))
    carte(base, etiquette="declaration_campagne")
    assert not any("carte sans étiquette" in e for e in errors_for(base))


def test_labelled_answer_with_its_card_is_valid(tmp_path):
    base = minimal_content(tmp_path)
    releve(base, "declaration_campagne")
    carte(base, etiquette="declaration_campagne")
    assert errors_for(base) == []


def test_dated_absence_is_valid_without_answer(tmp_path):
    base = minimal_content(tmp_path)
    fiche = {"etiquette": "absence", "recherche_le": "2026-12-25", "piste": "Programme."}
    synthesis(base, reponses={}, releves={"age": fiche})
    assert errors_for(base) == []


@pytest.mark.parametrize(
    ("etiquette", "extra", "attendu"),
    [
        ("absence", {}, "une absence n'a pas de réponse"),
        ("programme_2027", {}, "aucune carte étiquetée « position »"),
        ("position_ancienne", {}, "aucune carte étiquetée « position_ancienne »"),
        ("declaration_campagne", {"date": "2026-12-26"}, "position postérieure à la recherche"),
        ("declaration_campagne", {"date": "2020-01-01"}, "et datée du 2020-01-01"),
    ],
)
def test_wrong_search_record_is_an_error(tmp_path, etiquette, extra, attendu):
    base = minimal_content(tmp_path)
    releve(base, etiquette, **extra)
    carte(base, etiquette="declaration_campagne")
    assert any(attendu in e for e in errors_for(base))


@pytest.mark.parametrize(
    ("etiquette", "date", "valide"),
    [
        ("declaration_campagne", "2026-06-01", True),
        ("declaration_campagne", "2026-05-28", False),
        ("position_ancienne", "2025", True),
        ("position_ancienne", "2026-10-10", False),
    ],
)
def test_label_must_agree_with_the_start_of_the_candidacy(tmp_path, etiquette, date, valide):
    base = minimal_content(tmp_path)
    carte(base, etiquette=etiquette, date=date)
    assert any("contraire à la date" in e for e in errors_for(base)) is not valide


def test_labelled_card_needs_the_start_of_the_candidacy(tmp_path):
    base = minimal_content(tmp_path)
    write(base, "candidats/durand.yaml", {"nom": "Durand", "fiche": "courte", "candidature": {"sources": ["presse-1"]}})
    carte(base, etiquette="position_ancienne", candidat="durand")
    assert any("candidature.depuis manque" in e for e in errors_for(base))


def test_question_searched_for_some_candidates_only_is_an_error(tmp_path):
    base = minimal_content(tmp_path)
    write(
        base, "candidats/durand.yaml", {"nom": "Durand", "fiche": "complete", "candidature": {"sources": ["presse-1"]}}
    )
    releve(base, "declaration_campagne")
    carte(base, etiquette="declaration_campagne")
    assert any("relevé manquant pour durand" in e for e in errors_for(base))
