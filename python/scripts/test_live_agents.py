"""Test de bout en bout des 3 agents en direct (track DB).

Déroulé :
  1. enregistre les 3 agents (idempotent) + met à jour le `brand_profile`
     via le Main Agent (`update_brand_profile`) ;
  2. crée 3 missions pour `veille_insights` et 2 pour `strategie_marketing` ;
  3. les exécute via `run_task` (client LLM réel si OPENAI_API_KEY, sinon
     mock hors-ligne) ;
  4. sauvegarde réponses + évaluations (veille : évaluateur heuristique du
     curriculum ; stratégie : score fictif déterministe) ;
  5. met à jour les métriques (`increment_metrics`) ;
  6. affiche un résumé relu depuis la base.

Usage :
    cd python
    python -m scripts.test_live_agents            # DATABASE_URL ou défaut
    python -m scripts.test_live_agents --url postgresql+psycopg://user:pass@host:5432/nexus
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from agents.main_agent import MainAgent  # noqa: E402
from agents.strategie_agent import StrategieAgent  # noqa: E402
from agents.veille_agent import VeilleAgent  # noqa: E402
from db.models import AgentMetric, Base, Event  # noqa: E402
from nexus_agents.llm_client import create_client  # noqa: E402
from scripts.init_minimal import TEST_BRAND_PROFILE, ensure_agents  # noqa: E402
from training.evaluate import evaluate_veille_response  # noqa: E402

DEFAULT_DATABASE_URL = "postgresql+psycopg://localhost/nexus"

# Missions de test (texte libre, exécutées par les agents eux-mêmes).
VEILLE_MISSIONS: List[Dict[str, str]] = [
    {
        "category": "cas_simple",
        "difficulty": "medium",
        "task_text": (
            "Surveille cette semaine les conversations autour de la "
            "productivité commerciale sur LinkedIn et remonte 3 tendances "
            "exploitables pour notre marque."
        ),
    },
    {
        "category": "cas_complexes",
        "difficulty": "hard",
        "task_text": (
            "Deux signaux contradictoires émergent : forte adoption d'un "
            "nouveau format d'un côté, méfiance croissante de l'autre. "
            "Analyse les deux et recommande une lecture prudente."
        ),
    },
    {
        "category": "fondamentaux",
        "difficulty": "easy",
        "task_text": (
            "Explique la différence entre une tendance de fond et un effet "
            "de mode, avec un exemple concret pour un éditeur SaaS B2B."
        ),
    },
]

STRATEGIE_MISSIONS: List[Dict[str, str]] = [
    {
        "category": "strategie",
        "difficulty": "medium",
        "task_text": (
            "Propose la stratégie de contenu LinkedIn du mois : piliers, "
            "angles et calendrier sur 7 jours, alignés sur la génération de "
            "leads."
        ),
    },
    {
        "category": "strategie",
        "difficulty": "hard",
        "task_text": (
            "Prépare le plan de lancement d'une nouvelle offre : messages "
            "clés, objections à anticiper, séquence de contenus et KPIs."
        ),
    },
]


def _brand_context() -> Dict[str, Any]:
    """Sous-ensemble du profil lisible par les agents (clés attendues par
    leurs `run_task`)."""
    return {key: TEST_BRAND_PROFILE[key] for key in (
        "sector",
        "type",
        "positioning",
        "social_networks",
        "business_objectives",
        "brand_voice",
    )}


def _score_response(agent_name: str, text: str) -> Tuple[float, str]:
    """Note d'une réponse : veille → évaluateur heuristique réel du
    curriculum ; stratégie → score fictif déterministe (aucun évaluateur
    dédié pour l'instant, la spec officielle en apportera un)."""
    if agent_name == "veille_insights":
        return evaluate_veille_response(text, {})
    if not text.strip():
        return 0.0, "Réponse vide."
    base = 7.0
    for title in (
        "## Synthèse exécutive",
        "## Recommandations stratégiques",
        "## Piliers & angles de contenu",
        "## Calendrier proposé",
        "## Indicateurs de succès",
    ):
        if title in text:
            base += 0.4
    if len(text) < 300:
        base -= 2.0
    return min(round(base, 2), 10.0), (
        "Évaluation fictive (test_live_agents) — remplacez par un "
        "évaluateur dédié au Stratège."
    )


def _run_missions(
    session: Session,
    agent: Any,
    missions: List[Dict[str, str]],
) -> Dict[str, Any]:
    """Crée les tâches, les exécute, sauvegarde réponses/évaluations,
    incrémente les métriques. Retourne {executed, failed, scores, avg}."""
    context = _brand_context()
    scores: List[float] = []
    executed = 0
    failed = 0
    for mission in missions:
        task = agent.create_task(
            category=mission["category"],
            difficulty=mission["difficulty"],
            task_text=mission["task_text"],
            context=dict(context),
        )
        try:
            text = agent.run_task(task)
        except Exception as exc:
            agent.mark_task_executed(task, error_message=str(exc))
            print(f"  [échec] {mission['category']}/{mission['difficulty']} : {exc}")
            failed += 1
            continue
        response = agent.save_response(
            task,
            text,
            metadata={"model": getattr(agent.llm, "model", "unknown"), "source": "test_live"},
        )
        agent.mark_task_executed(task)
        score, feedback = _score_response(agent.name, text)
        agent.save_evaluation(
            response, score, feedback, task.category, task.difficulty
        )
        agent.increment_metrics(1, task.category, task.difficulty, score)
        scores.append(float(score))
        executed += 1
    return {
        "executed": executed,
        "failed": failed,
        "scores": scores,
        "avg": round(sum(scores) / len(scores), 2) if scores else 0.0,
    }


def run_live_test(engine: Engine) -> Dict[str, Any]:
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = Session()
    try:
        llm_client = create_client()
        main_agent = MainAgent(session, llm_client)

        # 1. Agents enregistrés + brand_profile via le Main Agent.
        ensure_agents(session, llm_client)
        main_agent.update_brand_profile(dict(TEST_BRAND_PROFILE))
        print(
            f"brand_profile mis à jour : {TEST_BRAND_PROFILE['sector']} — "
            f"réseaux {', '.join(TEST_BRAND_PROFILE['social_networks'])} — "
            f"objectifs {', '.join(TEST_BRAND_PROFILE['business_objectives'])}"
        )

        # 2-5. Exécution des missions.
        veille = VeilleAgent(session, llm_client)
        strategie = StrategieAgent(session, llm_client)
        veille_result = _run_missions(session, veille, VEILLE_MISSIONS)
        strategie_result = _run_missions(session, strategie, STRATEGIE_MISSIONS)

        # 6. Résumé relu depuis la base.
        rows = []
        for agent in (main_agent.get_agent_model(),
                      veille.get_agent_model(),
                      strategie.get_agent_model()):
            metric = (
                session.query(AgentMetric)
                .filter(AgentMetric.agent_id == agent.id)
                .first()
            )
            rows.append(
                {
                    "name": agent.name,
                    "tasks_generated": metric.tasks_generated if metric else 0,
                    "tasks_target": metric.tasks_target if metric else 11000,
                    "overall_avg_score": float(metric.overall_avg_score or 0)
                    if metric
                    else 0.0,
                }
            )
        n_events = session.query(Event).count()
        return {
            "agents": rows,
            "veille": veille_result,
            "strategie": strategie_result,
            "events_total": n_events,
        }
    finally:
        session.close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.test_live_agents",
        description=(
            "Test de bout en bout des 3 agents : brand_profile, missions "
            "veille + stratégie, réponses, évaluations, métriques."
        ),
    )
    parser.add_argument(
        "--url",
        default=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        help=f"URL SQLAlchemy PostgreSQL (défaut : {DEFAULT_DATABASE_URL})",
    )
    args = parser.parse_args(argv)

    try:
        engine = create_engine(args.url)
        Base.metadata.create_all(engine)
        summary = run_live_test(engine)
    except Exception as exc:
        print(
            f"Erreur : {exc}\n"
            "Vérifiez PostgreSQL, l'URL (DATABASE_URL) et l'installation : "
            "pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1

    print("\n== Test bout en bout — résumé ==")
    for info in summary["agents"]:
        print(
            f"- {info['name']:<24} {info['tasks_generated']}/{info['tasks_target']} "
            f"tâches, avg={info['overall_avg_score']}"
        )
    v = summary["veille"]
    print(
        f"\nveille_insights : {v['executed']} exécutées, {v['failed']} échecs, "
        f"scores {v['scores']} → avg={v['avg']}/10"
    )
    s = summary["strategie"]
    print(
        f"strategie_marketing : {s['executed']} exécutées, {s['failed']} échecs, "
        f"scores {s['scores']} → avg={s['avg']}/10"
    )
    print(f"\nÉvénements en base : {summary['events_total']}")
    print("OK — les agents sont utilisables en direct (endpoints ou fonctions).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())