"""Évaluateur de réponses de l'agent veille (heuristique, sans LLM).

Retourne un couple `(score, feedback)` avec score sur 10.
Un évaluateur « LLM » plus fin (grille + critique) pourra remplacer la
heuristique sans changer la signature de `run_training_batch`.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Tuple

# Sections attendues par VEILLE_SYSTEM_PROMPT, avec leur poids.
REQUIRED_SECTIONS = [
    ("## Synthèse exécutive", 2.0),
    ("## Tendances de fond", 2.0),
    ("## Signaux faibles émergents", 1.5),
    ("## Conversations & douleurs clients récurrentes", 1.5),
    ("## Opportunités de contenu", 1.5),
    ("## Opportunités commerciales", 1.5),
    ("## Sources & liens", 1.0),
]

MIN_CHARS = 300  # en dessous, la réponse est considérée trop courte.


def _section_score(text: str) -> Tuple[float, list]:
    """Note 0-10 sur la structure (présence des sections obligatoires)."""
    total_weight = sum(w for _, w in REQUIRED_SECTIONS)
    found_weight = 0.0
    missing: list = []
    for title, weight in REQUIRED_SECTIONS:
        if title.lower() in text.lower():
            found_weight += weight
        else:
            missing.append(title)
    score = 10.0 * found_weight / total_weight
    return score, missing


def _text_quality(text: str) -> Tuple[float, list]:
    """Bonus/pénalités simples sur la qualité du texte."""
    issues: list = []
    score = 0.0
    if len(text.strip()) >= MIN_CHARS:
        score += 1.0
    else:
        issues.append("réponse trop courte pour un rapport de veille")

    # Marqueurs de texte « vide » ou halluciné grossièrement.
    if re.search(r"(à compléter|todo|placeholder|lorem)", text, re.IGNORECASE):
        issues.append("marqueurs de contenu non rédigé détectés")
        score -= 1.5
    if text.count("…") > 20 or text.count("###") > 8:
        issues.append("structure incohérente (ellipses ou sous-titres en excès)")
        score -= 1.0
    return max(score, 0.0), issues


def evaluate_veille_response(
    response_text: str,
    task: Dict[str, Any],
) -> Tuple[float, str]:
    """Évalue une réponse de veille.

    Args:
        response_text: contenu produit par l'agent (resultat de run_task).
        task: tâche d'origine (utile pour un futur évaluateur LLM : on
            compare la réponse à la consigne).

    Returns:
        (score 0-10, feedback texte en français)
    """
    if not response_text or not response_text.strip():
        return 0.0, "Réponse vide : score 0/10."

    struct_score, missing = _section_score(response_text)
    quality_score, issues = _text_quality(response_text)

    # Note globale : structure majoritaire + qualité.
    score = min(struct_score * 0.8 + quality_score, 10.0)
    score = max(round(score, 2), 0.0)

    feedback_parts: list = []
    if missing:
        feedback_parts.append(
            f"Sections manquantes : {', '.join(missing[:3])}"
            + ("…" if len(missing) > 3 else "")
        )
    else:
        feedback_parts.append("Structure complète : toutes les sections attendues sont présentes.")
    if issues:
        feedback_parts.append("; ".join(issues))
    else:
        feedback_parts.append("Texte correctement développé.")

    difficulty = task.get("difficulty", "medium")
    if difficulty == "hard" and struct_score >= 8.0:
        feedback_parts.append("Cas difficile bien traité.")
    if task.get("category") == "auto_evaluation" and missing:
        feedback_parts.append("Mission d'auto-évaluation : relis la consigne (corriger le rapport fourni).")

    feedback = " • ".join(feedback_parts)
    return score, feedback
