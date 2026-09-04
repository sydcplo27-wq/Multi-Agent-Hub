"""Endpoints du dashboard Nexus Agents (track DB, SQLAlchemy).

Chaque endpoint est une **fonction pure** `*_payload(session)` qui renvoie
des données JSON-serialisables (dict/list), sans dépendre du framework HTTP.
Les routes FastAPI ne font qu'appeler ces fonctions — le même code peut donc
être branché sur Flask, Django ou un simple cron sans rien réécrire.

Endpoints :
    GET /api/system_state
    GET /api/agents/metrics
    GET /api/events?limit=100
    GET /api/agents/{agent_name}/metrics_by_category
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from db.models import Agent, AgentMetric, Event, Task, get_system_state

router = APIRouter(prefix="/api", tags=["dashboard"])

MAX_EVENTS = 100


def _iso(value: Optional[datetime]) -> Optional[str]:
    """Datetime → chaîne ISO (None conservé)."""
    return value.isoformat() if value is not None else None


def _details_text(details: Optional[Dict[str, Any]]) -> str:
    """Texte lisible d'un événement (clé `message`, sinon JSON compact)."""
    if not details:
        return ""
    if isinstance(details.get("message"), str):
        return details["message"]
    return json.dumps(details, ensure_ascii=False)


# ---------------------------------------------------------------------------
# 1. État système
# ---------------------------------------------------------------------------

def system_state_payload(session: Session) -> Dict[str, Any]:
    """Renvoie `brand_profile`, `training_started_at`, `last_updated_at`."""
    state = get_system_state(session)
    return {
        "brand_profile": state.brand_profile or {},
        "training_started_at": _iso(state.training_started_at),
        "last_updated_at": _iso(state.last_updated_at),
    }


@router.get("/system_state")
def get_system_state_endpoint(request: Request) -> Dict[str, Any]:
    session: Session = request.state.session
    return system_state_payload(session)


# ---------------------------------------------------------------------------
# 2. Métriques par agent
# ---------------------------------------------------------------------------

def agent_metrics_payload(session: Session) -> List[Dict[str, Any]]:
    """Métriques agrégées par agent.

    `last_task_at` n'est pas une colonne d'`agent_metrics` : il est dérivé de
    la table `tasks` (dernière date d'achèvement, sinon de création).
    """
    last_task = (
        session.query(
            Task.agent_id,
            func.max(
                func.coalesce(Task.completed_at, Task.created_at)
            ).label("last_task_at"),
        )
        .group_by(Task.agent_id)
        .subquery()
    )
    rows = (
        session.query(Agent, AgentMetric, last_task.c.last_task_at)
        .join(AgentMetric, AgentMetric.agent_id == Agent.id)
        .outerjoin(last_task, last_task.c.agent_id == Agent.id)
        .order_by(Agent.name)
        .all()
    )
    return [
        {
            "agent_name": agent.name,
            "role": agent.role,
            "status": metric.status,
            "instructions_version": metric.instructions_version,
            "tasks_generated": metric.tasks_generated,
            "tasks_target": metric.tasks_target,
            "overall_avg_score": float(metric.overall_avg_score or 0),
            "metrics_by_category": metric.metrics_by_category or {},
            "metrics_by_difficulty": metric.metrics_by_difficulty or {},
            "top_strengths": metric.top_strengths or [],
            "top_weaknesses": metric.top_weaknesses or [],
            "last_task_at": _iso(last_task_at),
        }
        for agent, metric, last_task_at in rows
    ]


@router.get("/agents/metrics")
def get_agent_metrics_endpoint(request: Request) -> List[Dict[str, Any]]:
    session: Session = request.state.session
    return agent_metrics_payload(session)


# ---------------------------------------------------------------------------
# 3. Derniers événements (100 max)
# ---------------------------------------------------------------------------

def recent_events_payload(
    session: Session,
    limit: int = MAX_EVENTS,
) -> List[Dict[str, Any]]:
    """100 derniers événements, du plus récent au plus ancien."""
    limit = max(1, min(int(limit), MAX_EVENTS))
    rows = (
        session.query(Event, Agent.name)
        .outerjoin(Agent, Event.agent_id == Agent.id)
        .order_by(Event.created_at.desc(), Event.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": event.id,
            "agent_name": agent_name,  # None = événement système
            "event_type": event.event_type,
            "details_text": _details_text(event.details),
            "details": event.details or {},
            "timestamp": _iso(event.created_at),
        }
        for event, agent_name in rows
    ]


@router.get("/events")
def get_events_endpoint(
    request: Request,
    limit: int = Query(MAX_EVENTS, ge=1, le=MAX_EVENTS),
) -> List[Dict[str, Any]]:
    session: Session = request.state.session
    return recent_events_payload(session, limit)


# ---------------------------------------------------------------------------
# 4. Progression par catégorie pour un agent
# ---------------------------------------------------------------------------

def metrics_by_category_payload(
    session: Session,
    agent_name: str,
) -> List[Dict[str, Any]]:
    """Progression par catégorie : catégorie, nombre de tâches, score moyen."""
    agent = session.query(Agent).filter(Agent.name == agent_name).first()
    if agent is None:
        raise KeyError(agent_name)  # converti en 404 par la route
    metric = (
        session.query(AgentMetric)
        .filter(AgentMetric.agent_id == agent.id)
        .first()
    )
    buckets = (metric.metrics_by_category or {}) if metric is not None else {}
    # Tri : nombre de tâches décroissant, puis nom de catégorie.
    ordered = sorted(
        buckets.items(),
        key=lambda kv: (-int(kv[1].get("count", 0)), kv[0]),
    )
    return [
        {
            "category": category,
            "tasks_count": int(bucket.get("count", 0)),
            "avg_score": float(bucket.get("avg_score", 0.0)),
        }
        for category, bucket in ordered
    ]


@router.get("/agents/{agent_name}/metrics_by_category")
def get_metrics_by_category_endpoint(
    request: Request,
    agent_name: str,
) -> List[Dict[str, Any]]:
    session: Session = request.state.session
    try:
        return metrics_by_category_payload(session, agent_name)
    except KeyError:
        raise HTTPException(
            status_code=404,
            detail=f"Agent inconnu : {agent_name!r}.",
        )


__all__ = [
    "agent_metrics_payload",
    "metrics_by_category_payload",
    "recent_events_payload",
    "router",
    "system_state_payload",
]