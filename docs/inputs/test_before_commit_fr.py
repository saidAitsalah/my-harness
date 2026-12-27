"""Tests du hook avant commit.

Hors `testpaths`, donc hors du Stop gate : `uv run --no-project --with pytest pytest .claude/hooks`.
"""

import subprocess

import pytest
from projections_avant_commit import (
    GIT_COMMIT,
    ComparaisonImpossible,
    constats_du_document,
    lire_document,
)


def resultat_change(identifiant: str, natures: list[str]) -> dict:
    """Un résultat `changed` à la forme de `projections compare --all --json` (0.4.0)."""
    changements = [{"id": f"x{rang}", "status": nature} for rang, nature in enumerate(natures)]
    return {
        "id": identifiant,
        "status": "changed",
        "comparison": {"comparison": {"changes": changements}},
    }


def execution(sortie: str, erreurs: str = "", code: int = 0) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=sortie, stderr=erreurs)


@pytest.mark.parametrize(
    "commande",
    [
        "git commit -m x",
        'git -C "C:/Users/José Doe/demo project" commit -m x',
        "git -c user.name=x commit",
        "git --no-pager commit --amend",
        'cd "/c/Users/José Doe/demo project" && git add -A && git commit -q -F -',
    ],
)
def test_reconnait_une_commande_de_commit(commande):
    assert GIT_COMMIT.search(commande)


@pytest.mark.parametrize("commande", ["git status", "git log --oneline", "uv run pytest -q"])
def test_ignore_les_autres_commandes(commande):
    assert not GIT_COMMIT.search(commande)


def test_aucun_constat_quand_rien_ne_change():
    document = {"results": [{"id": "sous-systemes", "status": "unchanged"}]}

    assert constats_du_document(document) == []


def test_compte_les_natures_au_singulier_et_au_pluriel():
    document = {"results": [resultat_change("cascade", ["added", "removed", "removed"])]}

    assert constats_du_document(document) == ["cascade : 1 ajout, 2 retraits"]


def test_nomme_une_projection_creee_par_le_commit():
    document = {"results": [{"id": "nouvelle", "status": "head-only"}]}

    assert constats_du_document(document) == ["nouvelle : projection créée par ce commit"]


def test_montre_un_statut_inconnu_tel_quel():
    document = {"results": [{"id": "p", "status": "failed"}]}

    assert constats_du_document(document) == ["p : statut « failed »"]


@pytest.mark.parametrize(
    "document",
    [
        [],
        {"results": [{"id": "p", "status": "changed"}]},
        {"results": [{"status": "changed", "comparison": {"comparison": {"changes": []}}}]},
    ],
)
def test_une_sortie_de_forme_inattendue_est_une_comparaison_impossible(document):
    with pytest.raises(ComparaisonImpossible):
        constats_du_document(document)


def test_une_sortie_illisible_est_une_comparaison_impossible_avec_la_fin_du_message():
    with pytest.raises(ComparaisonImpossible, match="extracteur en échec"):
        lire_document(execution("pas du JSON", erreurs="trace\nextracteur en échec", code=1))
