"""Initialise une base PostgreSQL « Nexus » prête pour tester le dashboard
et l'entraînement réel (track DB : `agents/`, `db/`, `training/`).

Ce script :
  1. crée les tables (si absentes) et enregistre les 7 agents spécialisés
     (`agents`) avec leur ligne de métriques (`agent_metrics`,
     tasks_target = 11 000) ;
  2. écrit un `brand_profile` de test dans `system_state` (ligne unique id = 1) ;
  3. génère 10 tâches de test variées pour `veille_insights` (curriculum) ;
  4. simule leur exécution sans LLM : réponses dummy, évaluations
     heuristiques, métriques mises à jour via `increment_metrics` ;
  5. journalise des événements de test (`milestone_reached`,
     `instructions_updated`, `system`, …).

Prérequis : PostgreSQL 13+ accessible, paquets installés
(`pip install -r requirements.txt`). L'URL se lit dans `DATABASE_URL`
(défaut : `postgresql+psycopg://localhost/nexus`).

Usage :
    cd python
    python -m scripts.init_agents                # init (relance = noop)
    python -m scripts.init_agents --reset        # drop_all + recréation complète
    python -m scripts.init_agents --tasks 25     # nombre de tâches de test

Note : `Base.metadata.create_all()` crée tables, CHECK et index des modèles,
mais pas les triggers `updated_at` de la migration SQL. Pour un schéma de
production, appliquez d'abord `python/migrations/001_multi_agent_schema.sql`.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# Permet aussi un lancement direct (`python scripts/init_agents.py`) ;
# avec `python -m scripts.init_agents` (depuis python/), c'est sans effet.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from agents.veille_agent import VeilleAgent  # noqa: E402  (déclenche le package agents/)
from db.models import (  # noqa: E402
    Agent,
    AgentMetric,
    Base,
    Event,
    Task,
    get_system_state,
)
from training.curriculum import generate_veille_tasks  # noqa: E402
from training.evaluate import evaluate_veille_response  # noqa: E402

DEFAULT_DATABASE_URL = "postgresql+psycopg://localhost/nexus"

# Les 7 agents spécialisés (rôles alignés sur MAIN_SYSTEM_PROMPT).
ROSTER: List[Dict[str, str]] = [
    {"name": "veille_insights", "role": "Senior Market & Social Intelligence Analyst"},
    {"name": "strategie_marketing", "role": "Stratège Marketing & Social"},
    {"name": "createur_contenu", "role": "Créateur de Contenu"},
    {"name": "publishing_scheduling", "role": "Publishing & Scheduling"},
    {"name": "engagement_support", "role": "Engagement & Support"},
    {"name": "sales_lead", "role": "Sales / Lead Qualification"},
    {"name": "analytics_optimization", "role": "Analytics & Optimisation"},
]

TASKS_TARGET = 11000

# Profil de marque de test — structure alignée sur MAIN_SYSTEM_PROMPT
# (clé `system.brand_profile` du state JSON et colonne `brand_profile`).
TEST_BRAND_PROFILE: Dict[str, Any] = {
    "sector": "SaaS B2B",
    "type": "B2B, éditeur de logiciels, PME en croissance",
    "positioning": "Productivité des équipes commerciales",
    "social_networks": ["LinkedIn", "X"],
    "business_objectives": ["notoriété", "leads"],
    "brand_voice": "Directe, experte, sans jargon ; ton confiant et concret.",
    "crm_tools": "HubSpot",
}


class _DummyLLM:
    """Client LLM factice : ne fait jamais d'appel réseau."""

    def generate(self, prompt: str, **kwargs: Any) -> str:
        return "Réponse simulée par init_agents — aucun LLM n'a été appelé."


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _display_url(url: str) -> str:
    """Masque d'éventuels identifiants dans l'URL affichée."""
    return url.split("@")[-1] if "@" in url else url


# ---------------------------------------------------------------------------
# Étape 1 — agents + agent_metrics
# ---------------------------------------------------------------------------

def _upsert_agent(session: Session, name: str, role: str) -> Agent:
    """Crée une ligne `agents` (placeholders pour les spécialistes non encore
    implémentés — leur persona réelle viendra avec leur classe)."""
    agent = session.query(Agent).filter(Agent.name == name).first()
    if agent is None:
        agent = Agent(
            name=name,
            role=role,
            agent_type="specialist",
            system_prompt=None,
            instructions_version="V1",
            status="training",
        )
        session.add(agent)
        session.flush()
    return agent


def _ensure_metrics(session: Session, agent: Agent) -> AgentMetric:
    """Crée la ligne `agent_metrics` (tasks_target = 11 000) si absente."""
    metric = (
        session.query(AgentMetric)
        .filter(AgentMetric.agent_id == agent.id)
        .first()
    )
    if metric is None:
        metric = AgentMetric(
            agent_id=agent.id,
            tasks_target=TASKS_TARGET,
            tasks_generated=0,
            instructions_version=agent.instructions_version,
            status="training",
            overall_avg_score=0,
            metrics_by_category={},
            metrics_by_difficulty={},
            top_strengths=[],
            top_weaknesses=[],
        )
        session.add(metric)
        session.flush()
    return metric


def _seed_agents(session: Session, veille: VeilleAgent) -> Dict[str, Agent]:
    """Enregistre les 7 agents (veille avec sa vraie persona) + métriques."""
    # L'instanciation de VeilleAgent enregistre la ligne avec le rôle et le
    # prompt système réels (source de vérité = classe).
    agents: Dict[str, Agent] = {"veille_insights": veille.get_agent_model()}
    for info in ROSTER[1:]:
        agents[info["name"]] = _upsert_agent(session, info["name"], info["role"])
    session.commit()
    for agent in agents.values():
        _ensure_metrics(session, agent)
    session.commit()
    return agents


# ---------------------------------------------------------------------------
# Étape 4 — simulation d'exécution (réponses dummy + évaluations)
# ---------------------------------------------------------------------------

def _dummy_report(task: Dict[str, Any], index: int) -> str:
    """Mini-rapport de veille crédible, sans marqueur « non rédigé ».

    Quelques sections sont omises selon `index` pour que l'évaluateur
    heuristique produise des scores réalistes et variés (~7 à 9/10).
    Les titres de sections reproduisent exactement VEILLE_SYSTEM_PROMPT.
    """
    context = task.get("context") or {}
    secteur = context.get("sector") or "SaaS B2B"
    plateformes = ", ".join(context.get("social_networks") or ["LinkedIn", "X"])
    mission = (task.get("task_text") or "Veille marché").splitlines()[0]

    omitted: List[str] = []
    if index % 3 == 1:
        omitted.append("Signaux faibles émergents")
    if index % 3 == 2:
        omitted.append("Sources & liens")
    if index % 5 == 4:
        omitted += ["Opportunités commerciales", "Sources & liens"]

    def section(title: str, bullets: List[str]) -> str:
        return f"## {title}\n" + "\n".join(f"- {b}" for b in bullets)

    parts: List[str] = [
        section(
            "Synthèse exécutive",
            [
                f"Mission analysée : {mission}",
                f"Sur {plateformes}, la conversation autour du secteur {secteur} "
                "reste soutenue et orientée achat.",
                "Trois enseignements se dégagent ci-dessous, avec leur implication "
                "directe pour la marque.",
            ],
        ),
        section(
            "Tendances de fond",
            [
                "Adoption croissante de l'automatisation commerciale chez les "
                f"équipes {secteur}.",
                "Preuves : hausse des mentions dans les groupes d'acheteurs et les "
                "pages carrières des concurrents.",
                "Implication : renforcer les contenus comparatifs et les "
                "démonstrations par l'exemple.",
            ],
        ),
    ]
    if "Signaux faibles émergents" not in omitted:
        parts.append(
            section(
                "Signaux faibles émergents",
                [
                    "Premiers retours positifs sur les essais gratuits auto-gérés.",
                    "Quelques acheteurs expérimentent des alternatives internes "
                    "(feuilles de calcul partagées).",
                ],
            )
        )
    parts.append(
        section(
            "Conversations & douleurs clients récurrentes",
            [
                "Le prix reste l'objection la plus citée dans les commentaires.",
                "Les équipes support évoquent un onboarding trop long.",
                f'Verbatim anonymisé : « on a perdu trois semaines à configurer » '
                f"(responsable avant-vente, secteur {secteur}).",
            ],
        )
    )
    parts.append(
        section(
            "Opportunités de contenu",
            [
                "Comparatif avant-après : un trimestre avec l'outil.",
                "Checklist d'adoption en 30 jours, format carrousel.",
                "Étude de cas chiffrée sur la réduction du cycle de vente.",
                "Série « erreurs à éviter » sur l'implémentation CRM.",
                "Témoignage client sous forme d'interview courte.",
            ],
        )
    )
    if "Opportunités commerciales" not in omitted:
        parts.append(
            section(
                "Opportunités commerciales",
                [
                    "Signes d'intention d'achat : questions sur les offres "
                    "enterprise et la sécurité des données.",
                    "Besoins non satisfaits autour du reporting automatique.",
                    "Pistes de leads : responsables avant-vente actifs sur "
                    f"{plateformes} cette semaine.",
                ],
            )
        )
    if "Sources & liens" not in omitted:
        parts.append(
            section(
                "Sources & liens",
                [
                    "(source fictive) Fil LinkedIn — groupe « Ventes B2B », semaine en cours.",
                    f"(source fictive) Compte X — veille concurrentielle {secteur}.",
                ],
            )
        )
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Étape 5 — événements de test
# ---------------------------------------------------------------------------

def _seed_events(
    session: Session,
    veille: VeilleAgent,
    n_tasks: int,
    avg_score: float,
) -> None:
    """Journalise des événements de test cohérents avec l'état créé."""
    veille.add_event(
        "milestone_reached",
        f"Init : {n_tasks} tâches de test générées pour veille_insights "
        f"(objectif {TASKS_TARGET}).",
    )
    veille.add_event(
        "performance_high" if avg_score >= 8.0 else "performance_low",
        f"Batch d'init simulé : {n_tasks} réponses évaluées, "
        f"avg={avg_score:.2f}/10.",
    )
    # Démo du vrai pipeline « instructions_updated » (V1 → V2) : la version
    # est synchronisée sur `agents` + `agent_metrics`, puis journalisée.
    veille.update_instructions_version("V2")
    session.add(
        Event(
            agent_id=None,  # NULL = événement système
            event_type="system",
            details={
                "message": (
                    f"Base initialisée : {len(ROSTER)} agents, profil de test "
                    f"« {TEST_BRAND_PROFILE['sector']} », {n_tasks} tâches de "
                    "test pour veille_insights."
                )
            },
        )
    )
    session.commit()


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def initialize(
    engine: Engine,
    *,
    reset: bool = False,
    task_count: int = 10,
) -> Dict[str, Any]:
    """Exécute l'initialisation complète. Retourne un résumé JSON-serializable."""
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        # Déjà initialisé ? (sans --reset, on ne réécrit rien : les tâches de
        # test ont des external_ref déterministes qui entreraient en collision.)
        veille_row = (
            session.query(Agent).filter(Agent.name == "veille_insights").first()
        )
        existing_tasks = 0
        if veille_row is not None:
            existing_tasks = (
                session.query(Task).filter(Task.agent_id == veille_row.id).count()
            )
        if existing_tasks and not reset:
            return {
                "status": "noop",
                "message": (
                    f"Base déjà initialisée ({existing_tasks} tâches de test pour "
                    "veille_insights). Utilisez --reset pour repartir de zéro."
                ),
            }

        # 1. Les 7 agents + leurs lignes agent_metrics.
        veille = VeilleAgent(session, _DummyLLM())
        agents = _seed_agents(session, veille)

        # 2. Brand profile de test dans system_state (ligne unique id = 1).
        state = get_system_state(session)
        state.brand_profile = dict(TEST_BRAND_PROFILE)
        state.last_updated_at = _utcnow()
        session.commit()

        # 3. Génération de `task_count` tâches variées (curriculum, sans LLM).
        generated = generate_veille_tasks(
            task_count,
            state={"system": {"brand_profile": TEST_BRAND_PROFILE}},
        )
        created_tasks = []
        for item in generated:
            task = veille.create_task(
                category=item["category"],
                difficulty=item["difficulty"],
                task_text=item["task_text"],
                context=item["context"],
                external_id=item["id"],
            )
            created_tasks.append(task)

        # 4. Simulation : réponses dummy → évaluations → métriques.
        scores: List[float] = []
        for i, task in enumerate(created_tasks):
            text = _dummy_report(
                {
                    "category": task.category,
                    "difficulty": task.difficulty,
                    "task_text": (task.context or {}).get("task_text", ""),
                    "context": task.context,
                },
                i,
            )
            response = veille.save_response(
                task, text, metadata={"model": "dummy", "init_agents": True}
            )
            veille.mark_task_executed(task)
            score, feedback = evaluate_veille_response(
                text,
                {"category": task.category, "difficulty": task.difficulty},
            )
            veille.save_evaluation(
                response, score, feedback, task.category, task.difficulty
            )
            veille.increment_metrics(1, task.category, task.difficulty, score)
            scores.append(float(score))
        avg_score = sum(scores) / len(scores) if scores else 0.0

        # 5. Événements de test.
        _seed_events(session, veille, len(created_tasks), avg_score)

        # Résumé (relu depuis la base).
        summary_agents = []
        for name, agent in agents.items():
            metric = (
                session.query(AgentMetric)
                .filter(AgentMetric.agent_id == agent.id)
                .first()
            )
            summary_agents.append(
                {
                    "name": name,
                    "role": agent.role,
                    "instructions_version": agent.instructions_version,
                    "status": metric.status if metric else None,
                    "tasks_generated": metric.tasks_generated if metric else 0,
                    "tasks_target": metric.tasks_target if metric else TASKS_TARGET,
                    "overall_avg_score": float(metric.overall_avg_score or 0)
                    if metric
                    else 0.0,
                }
            )
        n_events = session.query(Event).count()
        return {
            "status": "ok",
            "agents": summary_agents,
            "brand_profile": dict(TEST_BRAND_PROFILE),
            "tasks_created": len(created_tasks),
            "tasks_evaluated": len(scores),
            "avg_score": round(avg_score, 2),
            "events_total": n_events,
        }
    finally:
        session.close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.init_agents",
        description=(
            "Initialise une base Nexus de test : 7 agents, profil de marque, "
            "10 tâches simulées pour veille_insights et événements."
        ),
    )
    parser.add_argument(
        "--url",
        default=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        help=f"URL SQLAlchemy PostgreSQL (défaut : {DEFAULT_DATABASE_URL})",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Supprime puis recrée toutes les tables (perte de données !)",
    )
    parser.add_argument(
        "--tasks",
        type=int,
        default=10,
        help="Nombre de tâches de test pour veille_insights (défaut : 10)",
    )
    args = parser.parse_args(argv)

    print(f"Base cible : {_display_url(args.url)}")
    try:
        engine = create_engine(args.url)
        summary = initialize(engine, reset=args.reset, task_count=args.tasks)
    except Exception as exc:  # ImportError, OperationalError, IntegrityError…
        print(
            f"Erreur d'initialisation : {exc}\n"
            "Vérifiez PostgreSQL, l'URL (DATABASE_URL) et l'installation : "
            "pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1

    if summary["status"] == "noop":
        print(summary["message"])
        return 0

    print("\n== Initialisation Nexus — base de test prête ==")
    for info in summary["agents"]:
        metric = (
            f"{info['tasks_generated']}/{info['tasks_target']} tâches, "
            f"avg={info['overall_avg_score']}, instructions {info['instructions_version']}"
        )
        print(f"- {info['name']:<24} {info['role']:<42} {metric}")
    profile = summary["brand_profile"]
    print(
        "\nBrand profile : "
        f"{profile['sector']} — réseaux {', '.join(profile['social_networks'])} — "
        f"objectifs {', '.join(profile['business_objectives'])}"
    )
    print(
        f"veille_insights : {summary['tasks_created']} tâches créées et exécutées, "
        f"{summary['tasks_evaluated']} évaluations, avg={summary['avg_score']}/10 "
        f"(scores simulés, aucun LLM appelé)"
    )
    print(f"Événements journalisés au total : {summary['events_total']}")
    print("\nPrêt pour le dashboard et l'entraînement réel.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
