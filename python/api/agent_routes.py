"""Endpoints d'exécution des agents en direct (track DB).

Chaque appel : crée une `Task` (pending) → exécute `run_task` via le LLM
client partagé → sauvegarde la `Response` → passe la tâche en `completed`
(`failed` avec le message d'erreur si l'exécution a échoué).

Endpoints :
    POST /api/agents/main/run        {"task_text": "...", "context": {...}}
    POST /api/agents/veille/run      {"task_text": "...", "context": {...},
                                       "category": "cas_simple", "difficulty": "medium"}
    POST /api/agents/strategie/run   {"task_text": "...", "context": {...},
                                       "category": "strategie", "difficulty": "medium"}
    POST /api/agents/publishing/run  {"task_text": "...", "context": {...},
                                       "category": "planification", "difficulty": "medium"}
    POST /api/agents/engagement/run   {"task_text": "...", "context": {...},
                                       "category": "engagement", "difficulty": "medium"}
    POST /api/agents/sales/run        {"task_text": "...", "context": {...},
                                       "category": "sales", "difficulty": "medium"}
    POST /api/agents/analytics/run    {"task_text": "...", "context": {...},
                                       "category": "analytics", "difficulty": "medium"}

Les 7 agents (Main + 6 spécialistes) sont exposés ; Veille, Stratège,
Créateur, Publishing, Engagement, Sales et Analytics partagent la même
logique `_run_agent`.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from agents.analytics_agent import AnalyticsAgent
from agents.engagement_agent import EngagementAgent
from agents.main_agent import MainAgent
from agents.publishing_agent import PublishingAgent
from agents.sales_agent import SalesAgent
from agents.strategie_agent import StrategieAgent
from agents.veille_agent import VeilleAgent

router = APIRouter(prefix="/api/agents", tags=["agents"])

AGENT_CLASSES: Dict[str, Any] = {
    "main": MainAgent,
    "veille": VeilleAgent,
    "strategie": StrategieAgent,
    "publishing": PublishingAgent,
    "engagement": EngagementAgent,
    "sales": SalesAgent,
    "analytics": AnalyticsAgent,
}

# Catégories par défaut quand le payload n'en précise pas.
DEFAULT_CATEGORY = {
    "main": "commande",
    "veille": "cas_simple",
    "strategie": "strategie",
    "publishing": "planification",
    "engagement": "engagement",
    "sales": "sales",
    "analytics": "analytics",
}

DIFFICULTIES = {"easy", "medium", "hard"}


class RunRequest(BaseModel):
    task_text: str
    context: Optional[Dict[str, Any]] = None
    category: Optional[str] = None
    difficulty: Optional[str] = None


def _run_agent(request: Request, agent_key: str, body: RunRequest) -> Dict[str, Any]:
    session: Session = request.state.session
    llm_client = request.app.state.llm_client

    task_text = (body.task_text or "").strip()
    if not task_text:
        raise HTTPException(status_code=422, detail="`task_text` est requis.")
    difficulty = (body.difficulty or "medium").strip().lower()
    if difficulty not in DIFFICULTIES:
        raise HTTPException(
            status_code=422,
            detail=f"`difficulty` invalide : {difficulty!r} "
                   f"(easy, medium ou hard).",
        )
    category = (body.category or "").strip() or DEFAULT_CATEGORY[agent_key]

    agent = AGENT_CLASSES[agent_key](session, llm_client)
    task = agent.create_task(
        category=category,
        difficulty=difficulty,
        task_text=task_text,
        context=dict(body.context or {}),
    )

    try:
        response_text = agent.run_task(task)
    except Exception as exc:
        agent.mark_task_executed(task, error_message=str(exc))
        raise HTTPException(
            status_code=500,
            detail=f"Échec de l'exécution de {agent.name} : {exc}",
        ) from exc

    response = agent.save_response(
        task,
        response_text,
        metadata={"model": getattr(llm_client, "model", "unknown"), "via": "api"},
    )
    agent.mark_task_executed(task)
    return {
        "agent": agent_key,
        "agent_name": agent.name,
        "task_id": task.id,
        "response_id": response.id,
        "status": task.status,
        "category": task.category,
        "difficulty": task.difficulty,
        "response_text": response_text,
    }


@router.post("/main/run")
def run_main_agent(request: Request, body: RunRequest) -> Dict[str, Any]:
    """Interprète une commande de haut niveau (ou une demande libre)."""
    return _run_agent(request, "main", body)


@router.post("/veille/run")
def run_veille_agent(request: Request, body: RunRequest) -> Dict[str, Any]:
    """Exécute une mission de veille (rapport Markdown)."""
    return _run_agent(request, "veille", body)


@router.post("/strategie/run")
def run_strategie_agent(request: Request, body: RunRequest) -> Dict[str, Any]:
    """Exécute une mission de stratégie (plan Markdown)."""
    return _run_agent(request, "strategie", body)


@router.post("/publishing/run")
def run_publishing_agent(request: Request, body: RunRequest) -> Dict[str, Any]:
    """Exécute une mission de planification (plan de publication Markdown)."""
    return _run_agent(request, "publishing", body)


@router.post("/engagement/run")
def run_engagement_agent(request: Request, body: RunRequest) -> Dict[str, Any]:
    """Exécute une mission d'engagement (réponses proposées Markdown)."""
    return _run_agent(request, "engagement", body)


@router.post("/sales/run")
def run_sales_agent(request: Request, body: RunRequest) -> Dict[str, Any]:
    """Exécute une mission de qualification (note Markdown)."""
    return _run_agent(request, "sales", body)


@router.post("/analytics/run")
def run_analytics_agent(request: Request, body: RunRequest) -> Dict[str, Any]:
    """Exécute une mission d'analyse (rapport Markdown)."""
    return _run_agent(request, "analytics", body)


__all__ = ["RunRequest", "router"]