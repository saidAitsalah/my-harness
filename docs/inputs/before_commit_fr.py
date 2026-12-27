"""Hook PreToolUse (matcher : Bash). Avant un `git commit`, montre ce qu'il fait aux projections.

Compare HEAD avec l'arbre de travail pour chaque projection de `.github/projections`.
Si une projection change, ou si la comparaison échoue, demande l'accord de la personne
(permissionDecision « ask ») avec le résumé des changements : elle les regarde dans le
visualiseur, puis accepte ou refuse le commit. Sinon le commit passe sans rien dire.
Bibliothèque standard seulement ; lancé par `uv run`.

Limite : la comparaison porte sur l'arbre de travail, pas sur l'index. Un commit partiel
montre aussi les changements non indexés.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

DELAI_COMPARAISON_S = 150
LIGNES_D_ERREUR_MONTREES = 5
COMMANDE_COMPARAISON = ["projections", "compare", "HEAD", "--all", "--trust", "--json"]
# Tout ce qui sépare `git` de `commit` dans une même commande : options, chemins entre guillemets.
# Un faux positif rare (`git log --grep commit`) coûte une demande de plus : le sens sûr.
GIT_COMMIT = re.compile(r"\bgit\b[^;&|\n]*?\scommit\b")
NOMS_DES_NATURES_DE_CHANGEMENT = {
    "added": ("ajout", "ajouts"),
    "removed": ("retrait", "retraits"),
    "modified": ("modification", "modifications"),
    "renamed": ("renommage", "renommages"),
}
LIBELLES_DES_STATUTS_DE_PROJECTION = {
    "head-only": "projection créée par ce commit",
    "base-only": "projection supprimée par ce commit",
}


class ComparaisonImpossible(Exception):
    """Projections n'a pas pu comparer HEAD avec l'arbre de travail."""


def main() -> int:
    if not GIT_COMMIT.search(commande_bash()):
        return 0
    try:
        constats = comparer_projections(dossier_du_projet())
    except ComparaisonImpossible as erreur:
        constats = [f"la comparaison a échoué : {erreur}"]
    if constats:
        demander_accord(constats)
    return 0


def commande_bash() -> str:
    try:
        evenement = json.load(sys.stdin)
        return str((evenement.get("tool_input") or {}).get("command", ""))
    except (ValueError, AttributeError):
        return ""


def dossier_du_projet() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def comparer_projections(projet: Path) -> list[str]:
    return constats_du_document(lire_document(lancer_comparaison(projet)))


def lancer_comparaison(projet: Path) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            COMMANDE_COMPARAISON,
            check=False,
            cwd=projet,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=DELAI_COMPARAISON_S,
        )
    except FileNotFoundError as erreur:
        raise ComparaisonImpossible("la commande `projections` est introuvable") from erreur
    except subprocess.TimeoutExpired as erreur:
        raise ComparaisonImpossible(f"délai de {DELAI_COMPARAISON_S} s dépassé") from erreur


def lire_document(execution: subprocess.CompletedProcess) -> dict:
    try:
        return json.loads(execution.stdout)
    except ValueError as erreur:
        lignes_d_erreur = execution.stderr.strip().splitlines()[-LIGNES_D_ERREUR_MONTREES:]
        raise ComparaisonImpossible(
            "\n".join(lignes_d_erreur) or f"code de sortie {execution.returncode}"
        ) from erreur


def constats_du_document(document: dict) -> list[str]:
    """Un constat par projection que le commit change ; aucun si rien ne change."""
    try:
        resultats = [r for r in document["results"] if r["status"] != "unchanged"]
        return [constat_de_resultat(resultat) for resultat in resultats]
    except (KeyError, TypeError, AttributeError) as erreur:
        raise ComparaisonImpossible(f"sortie de `projections` inattendue ({erreur!r})") from erreur


def constat_de_resultat(resultat: dict) -> str:
    statut = resultat["status"]
    if statut == "changed":
        return f"{resultat['id']} : {compter_changements(changements_du_resultat(resultat))}"
    libelle = LIBELLES_DES_STATUTS_DE_PROJECTION.get(statut, f"statut « {statut} »")
    return f"{resultat['id']} : {libelle}"


def changements_du_resultat(resultat: dict) -> list[dict]:
    return resultat["comparison"]["comparison"]["changes"]


def compter_changements(changements: list[dict]) -> str:
    comptes = Counter(changement["status"] for changement in changements)
    return ", ".join(nommer_compte(nature, nombre) for nature, nombre in sorted(comptes.items()))


def nommer_compte(nature: str, nombre: int) -> str:
    singulier, pluriel = NOMS_DES_NATURES_DE_CHANGEMENT.get(nature, (nature, nature))
    return f"{nombre} {singulier if nombre == 1 else pluriel}"


def demander_accord(constats: list[str]) -> None:
    lignes = "\n".join(f"  - {constat}" for constat in constats)
    raison = (
        f"Ce commit change des projections :\n{lignes}\n"
        "Regarde-les avant d'accepter : "
        "projections view show --choice uncommitted --trust"
    )
    sortie = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": raison,
        }
    }
    print(json.dumps(sortie, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
