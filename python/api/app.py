"""Serveur API dashboard Nexus Agents (track DB).

Lancement :
    cd python
    pip install -r requirements.txt
    uvicorn api.app:app --reload --port 8000

L'URL de la base se lit dans `DATABASE_URL` (défaut :
`postgresql+psycopg://localhost/nexus`). Un middleware ouvre une session
SQLAlchemy par requête (disponible via `request.state.session`) et la
ferme dans tous les cas.
"""

from __future__ import annotations

import os
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.agent_routes import router as agent_router
from api.routes import router
from nexus_agents.llm_client import create_client

DEFAULT_DATABASE_URL = "postgresql+psycopg://localhost/nexus"


def create_app(database_url: Optional[str] = None) -> FastAPI:
    url = database_url or os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    engine = create_engine(url)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    app = FastAPI(title="Nexus Agents API", version="1.0.0")
    app.state.engine = engine
    app.state.SessionLocal = SessionLocal
    # Client LLM partagé par les endpoints d'exécution : OpenAI si
    # OPENAI_API_KEY est définie, sinon mock hors-ligne (NEXUS_LLM=mock).
    app.state.llm_client = create_client()

    # CORS ouvert par défaut (le dashboard peut tourner sur un autre port /
    # une autre origine) — à restreindre en production.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def db_session_middleware(request, call_next):
        session = SessionLocal()
        request.state.session = session
        try:
            return await call_next(request)
        finally:
            session.close()

    app.include_router(router)
    app.include_router(agent_router)
    return app


app = create_app()