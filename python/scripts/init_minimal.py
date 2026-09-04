"""Initialisation minimale : les 3 agents utilisables en direct.

Crée (si absents) dans la base PostgreSQL :
  - les agents `main_agent`, `veille_insights`, `strategie_marketing`
    (table `agents`, avec rôle + prompt système réels) ;
  - leur ligne `agent_metrics` (tasks_target = 11 000) ;
  - la ligne unique `system_state` (id = 1) avec un `brand_profile` de test
    (secteur SaaS B2B, réseaux LinkedIn + X, objectifs notoriété + leads,
    brand voice « pro & friendly »).

Relançable sans effet de bord (upsert) : les lignes existantes ne sont pas
écrasées (sauf le `brand_profile`, réécrit à chaque lancement).

Usage :
    cd python
    python -m scripts.init_minimal                # DATABASE_URL ou défaut
    python -m scripts.init_minimal --url postgresql+psycopg://user:pass@host:5432/nexus
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from agents.main_agent import MainAgent  # noqa: E402
from agents.strategie_agent import StrategieAgent  # noqa: E402
from agents.veille_agent import VeilleAgent  # noqa: E402
from db.models import (  # noqa: E402
    Agent,
    AgentMetric,
    Base,
    get_system_state,
)

DEFAULT_DATABASE_URL = "postgresql+psycopg://localhost/nexus"

TASKS_TARGET = 11000

# Profil de marque de test — clés alignées sur MAIN_SYSTEM_PROMPT
# (`system.brand_profile`) et sur le prompt des agents spécialisés.
TEST_BRAND_PROFILE: Dict[str, Any] = {
    "sector": "SaaS B2B",
    "type": "B2B, éditeur de logiciels, PME en croissance",
    "positioning": "Productivité des équipes commerciales",
    "social_networks": ["LinkedIn", "X"],
    "business_objectives": ["notoriété", "leads"],
    "brand_voice": "pro & friendly",
    "crm_tools": "HubSpot",
}


class _DummyLLM:
    """Client LLM factice pour l'enregistrement (aucun appel réel)."""

    def generate(self, prompt: str, **kwargs: Any) -> str:
        return "Réponse simulée par init_minimal — aucun LLM appelé."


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


def ensure_agents(
    session: Session,
    llm_client: Any = None,
) -> Dict[str, Agent]:
    """Enregistre les 3 agents (lignes + agent_metrics), sans écraser l'existant.

    L'instanciation des classes enregistre chaque ligne avec son rôle et son
    prompt système réels (source de vérité = classe). `llm_client` peut être
    le vrai client : aucune génération n'a lieu ici.
    """
    client = llm_client if llm_client is not None else _DummyLLM()
    main = MainAgent(session, client)          # crée aussi system_state (id=1)
    veille = VeilleAgent(session, client)
    strategie = StrategieAgent(session, client)
    agents = {
        "main_agent": main.get_agent_model(),
        "veille_insights": veille.get_agent_model(),
        "strategie_marketing": strategie.get_agent_model(),
    }
    session.commit()
    for agent in agents.values():
        _ensure_metrics(session, agent)
    session.commit()
    return agents


def ensure_system_state(session: Session) -> None:
    """Écrit le `brand_profile` de test dans `system_state` (id = 1)."""
    state = get_system_state(session)
    state.brand_profile = dict(TEST_BRAND_PROFILE)
    state.last_updated_at = datetime.now(timezone.utc)
    session.commit()


def initialize(engine: Engine) -> Dict[str, Any]:
    """Crée les tables absentes puis enregistre agents + profil. Retourne un résumé."""
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = Session()
    try:
        agents = ensure_agents(session)
        ensure_system_state(session)
        rows = []
        for name, agent in agents.items():
            metric = (
                session.query(AgentMetric)
                .filter(AgentMetric.agent_id == agent.id)
                .first()
            )
            rows.append(
                {
                    "name": name,
                    "role": agent.role,
                    "agent_type": agent.agent_type,
                    "instructions_version": agent.instructions_version,
                    "status": metric.status if metric else None,
                    "tasks_generated": metric.tasks_generated if metric else 0,
                    "tasks_target": metric.tasks_target if metric else TASKS_TARGET,
                }
            )
        return {"agents": rows, "brand_profile": dict(TEST_BRAND_PROFILE)}
    finally:
        session.close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.init_minimal",
        description=(
            "Initialisation minimale : main_agent, veille_insights, "
            "strategie_marketing + agent_metrics + system_state (profil test)."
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
        summary = initialize(engine)
    except Exception as exc:
        print(
            f"Erreur d'initialisation : {exc}\n"
            "Vérifiez PostgreSQL, l'URL (DATABASE_URL) et l'installation : "
            "pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1

    print("\n== Initialisation minimale — agents prêts ==")
    for info in summary["agents"]:
        print(
            f"- {info['name']:<22} {info['role']:<42} "
            f"({info['agent_type']}, {info['instructions_version']}, "
            f"{info['tasks_generated']}/{info['tasks_target']} tâches)"
        )
    profile = summary["brand_profile"]
    print(
        "\nBrand profile : "
        f"{profile['sector']} — réseaux {', '.join(profile['social_networks'])} — "
        f"objectifs {', '.join(profile['business_objectives'])} — "
        f"voice « {profile['brand_voice']} »"
    )
    print("\nPrêt : scripts.test_live_agents pour un test de bout en bout.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())