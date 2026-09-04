"""Boucle d'entraînement d'un agent spécialisé.

Implémentation concrète du pseudo-code `training_loop.py` :

    1. Enregistrer l'agent dans l'état système.
    2. Générer un batch de tâches (curriculum, sans LLM).
    3. Exécuter les tâches via l'agent (run_task).
    4. Évaluer chaque réponse (heuristique, sans LLM pour l'instant).
    5. Mettre à jour les métriques dans state/system_state.json.
    6. Journaliser des événements de performance.
    7. Signaler les ajustements suggérés (durcissement / renforcement / V2).
"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional, Tuple

from nexus_agents.main_agent import MainAgent, STATE_FILE

from .curriculum import DIFFICULTIES, VEILLE_CATEGORIES, generate_veille_tasks
from .evaluate import evaluate_veille_response


def _read_system_state() -> Dict[str, Any]:
    """Lit l'état système (vide s'il n'existe pas encore)."""
    if STATE_FILE.exists():
        with STATE_FILE.open("r", encoding="utf-8") as f:
            return json.load(f)
    return {}


# Nom de l'attribut exposant chaque agent spécialisé sur le MainAgent.
SPECIALIST_ATTRS: Dict[str, str] = {
    "veille_insights": "veille_agent",
    # "strategie_marketing": "strategie_agent",  # à décommenter quand le spec arrive
}


def _specialist(main: MainAgent, agent_name: str):
    attr = SPECIALIST_ATTRS.get(agent_name)
    if attr is None:
        raise KeyError(
            f"Pas de boucle d'entraînement pour {agent_name!r}. "
            f"Spécialistes pris en charge : {', '.join(SPECIALIST_ATTRS)}"
        )
    specialist = getattr(main, attr, None)
    if specialist is None:
        raise RuntimeError(f"L'agent {agent_name!r} n'est pas instancié sur le MainAgent.")
    return specialist


def _log(message: str, verbose: bool) -> None:
    if verbose:
        print(message, file=sys.stderr)


def _execute_batch(
    main: MainAgent,
    agent_name: str,
    batch_size: int,
    category: Optional[str],
    difficulty: Optional[str],
    verbose: bool,
) -> List[Tuple[Dict[str, Any], str, float]]:
    """Génère, exécute et évalue : renvoie [(task, response_text, score)]."""
    tasks = generate_veille_tasks(
        batch_size,
        category=category,
        difficulty=difficulty,
        state=_read_system_state(),
    )
    specialist = _specialist(main, agent_name)
    results: List[Tuple[Dict[str, Any], str, float]] = []
    for index, task in enumerate(tasks, start=1):
        response = specialist.run_task(task)
        score, feedback = evaluate_veille_response(response["response_text"], task)
        results.append((task, response["response_text"], score))
        if verbose and (index % 25 == 0 or index == batch_size):
            _log(f"[training:{agent_name}] {index}/{batch_size} tâches traitées", verbose)
    return results


def _aggregate(
    main: MainAgent,
    agent_name: str,
    results: List[Tuple[Dict[str, Any], str, float]],
    verbose: bool,
) -> Dict[str, Any]:
    """Met à jour system_state.json par combinaison (catégorie, difficulté)."""
    groups: Dict[Tuple[str, str], List[float]] = {}
    for task, _text, score in results:
        key = (task["category"], task["difficulty"])
        groups.setdefault(key, []).append(score)

    for (category, difficulty), scores in sorted(groups.items()):
        avg = sum(scores) / len(scores)
        main.register_agent_info(agent_name, status="training", version_instructions="V1")
        main.increment_tasks_generated(
            agent_name=agent_name,
            count=len(scores),
            category=category,
            difficulty=difficulty,
            avg_score_for_batch=avg,
        )
        _log(
            f"[state:{agent_name}] {category}/{difficulty} : "
            f"{len(scores)} tâches, avg={avg:.2f}",
            verbose,
        )
        if avg >= 8.0:
            main.add_event(
                agent_name,
                "performance_high",
                f"Batch {category}/{difficulty} : avg={avg:.2f}, on peut durcir.",
            )
        elif avg <= 6.0:
            main.add_event(
                agent_name,
                "performance_low",
                f"Batch {category}/{difficulty} : avg={avg:.2f}, renforcer les bases.",
            )

    overall = (
        sum(score for _, _t, score in results) / len(results) if results else 0.0
    )
    if overall >= 7.5:
        main.add_event(
            agent_name,
            "suggestion",
            "Score global élevé : proposer une mise à jour des instructions (V2) "
            "et durcir la distribution du curriculum.",
        )
    elif overall < 6.0 and results:
        main.add_event(
            agent_name,
            "suggestion",
            "Score global faible : renforcer les fondamentaux avant d'augmenter la difficulté.",
        )
    return {"overall_avg_score": round(overall, 2), "groups": len(groups)}


def run_training_batch(
    main: MainAgent,
    *,
    agent_name: str = "veille_insights",
    batch_size: int = 100,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Exécute un batch d'entraînement complet pour un agent spécialisé.

    Args:
        main: instance du MainAgent (il porte l'état système et les agents).
        agent_name: agent spécialisé à entraîner (ex. "veille_insights").
        batch_size: nombre de tâches du batch.
        category: catégorie unique (sinon distribution sur tout le curriculum).
        difficulty: difficulté unique (sinon distribution sur easy/medium/hard).
        verbose: affiche la progression sur stderr.
    """
    if category is not None and category not in VEILLE_CATEGORIES:
        raise ValueError(
            f"Catégorie inconnue : {category!r}. "
            f"Catégories : {', '.join(VEILLE_CATEGORIES)}"
        )
    if difficulty is not None and difficulty not in DIFFICULTIES:
        raise ValueError(
            f"Difficulté inconnue : {difficulty!r}. "
            f"Difficultés : {', '.join(DIFFICULTIES)}"
        )
    if batch_size < 1:
        raise ValueError("batch_size doit être >= 1")

    # 1. Enregistrement dans l'état (no-op si déjà présent).
    main.register_agent_info(agent_name, status="training", version_instructions="V1")

    # 2-4. Génération → exécution → évaluation.
    results = _execute_batch(main, agent_name, batch_size, category, difficulty, verbose)

    # 5-7. Mise à jour de l'état + événements + suggestions.
    summary = _aggregate(main, agent_name, results, verbose)

    summary.update(
        {
            "agent": agent_name,
            "batch_size": batch_size,
            "state_file": str(STATE_FILE),
            "status": "done",
        }
    )
    return summary
