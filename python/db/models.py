"""Modèles SQLAlchemy du schéma multi-agents Nexus.

Miroir ORM de la migration `python/migrations/001_multi_agent_schema.sql`.
Style classique (declarative_base + Column) compatible SQLAlchemy 1.4+ et 2.0.

Utilisation :
    from db.models import Agent, Base, SessionFactory ...

    # ou, minimal :
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from db.models import Base, Agent

    engine = create_engine("postgresql+psycopg://user:pass@localhost/nexus")
    Base.metadata.create_all(engine)   # crée les tables (sans les triggers !)
    Session = sessionmaker(bind=engine)

Note : les triggers `updated_at` / `last_updated_at` et les cascades SQL sont
déclarés dans le fichier de migration, pas ici. Préférez la migration pour
créer les tables en production.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

# ---------------------------------------------------------------------------
# agents — registre des agents (orchestrateur + spécialistes)
# ---------------------------------------------------------------------------


class Agent(Base):
    __tablename__ = "agents"
    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="agents_name_not_empty"),
        CheckConstraint("btrim(role) <> ''", name="agents_role_not_empty"),
        CheckConstraint(
            "agent_type IN ('orchestrator', 'specialist')",
            name="agents_agent_type_check",
        ),
        CheckConstraint(
            "status IN ('training', 'active', 'paused', 'archived')",
            name="agents_status_check",
        ),
    )

    id = Column(BigInteger, Identity(), primary_key=True)
    name = Column(Text, nullable=False, unique=True)  # ex. "veille_insights"
    role = Column(Text, nullable=False)               # ex. "Senior Market & Social Intelligence Analyst"
    agent_type = Column(Text, nullable=False, default="specialist")
    system_prompt = Column(Text)                      # persona + format de sortie
    instructions_version = Column(Text, nullable=False, default="V1")
    status = Column(Text, nullable=False, default="training")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    # Relations (cascades gérées par la base : ON DELETE CASCADE / SET NULL)
    tasks = relationship(
        "Task", back_populates="agent", passive_deletes=True, order_by="Task.id"
    )
    responses = relationship(
        "Response", back_populates="agent", passive_deletes=True
    )
    metrics = relationship(
        "AgentMetric", back_populates="agent", uselist=False, passive_deletes=True
    )
    events = relationship("Event", back_populates="agent", passive_deletes=True)

    def __repr__(self) -> str:
        return f"<Agent {self.name!r} ({self.agent_type})>"


# ---------------------------------------------------------------------------
# tasks — tâches générées pour un agent (curriculum)
# ---------------------------------------------------------------------------


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("agent_id", "external_ref", name="tasks_agent_external_ref_unique"),
        CheckConstraint(
            "difficulty IN ('easy', 'medium', 'hard')",
            name="tasks_difficulty_check",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'skipped')",
            name="tasks_status_check",
        ),
        CheckConstraint("btrim(category) <> ''", name="tasks_category_not_empty"),
        Index("idx_tasks_agent_status_created", "agent_id", "status", "created_at"),
        Index("idx_tasks_agent_category", "agent_id", "category"),
        Index("idx_tasks_agent_difficulty", "agent_id", "difficulty"),
    )

    id = Column(BigInteger, Identity(), primary_key=True)
    agent_id = Column(
        BigInteger,
        ForeignKey("agents.id", ondelete="CASCADE"),
        nullable=False,
    )
    external_ref = Column(Text)  # id d'origine (ex. veille-cas_simple-medium-00042)
    category = Column(Text, nullable=False)
    difficulty = Column(Text, nullable=False)
    status = Column(Text, nullable=False, default="pending")
    context = Column(JSONB, nullable=False, default=dict)  # profil marque, brief, params
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))

    agent = relationship("Agent", back_populates="tasks")
    responses = relationship(
        "Response",
        back_populates="task",
        passive_deletes=True,
        order_by="Response.attempt_no",
    )

    def __repr__(self) -> str:
        return f"<Task {self.id} agent={self.agent_id} {self.category}/{self.difficulty}>"


# ---------------------------------------------------------------------------
# responses — réponse d'un agent à une tâche (une ligne par tentative)
# ---------------------------------------------------------------------------


class Response(Base):
    __tablename__ = "responses"
    __table_args__ = (
        UniqueConstraint("task_id", "attempt_no", name="responses_task_attempt_unique"),
        CheckConstraint("attempt_no >= 1", name="responses_attempt_no_check"),
        CheckConstraint("btrim(content) <> ''", name="responses_content_not_empty"),
        CheckConstraint("latency_ms IS NULL OR latency_ms >= 0", name="responses_latency_check"),
        Index("idx_responses_agent_created", "agent_id", "created_at"),
    )

    id = Column(BigInteger, Identity(), primary_key=True)
    task_id = Column(
        BigInteger,
        ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False,
    )
    agent_id = Column(
        BigInteger,
        ForeignKey("agents.id", ondelete="CASCADE"),
        nullable=False,
    )
    attempt_no = Column(Integer, nullable=False, default=1)
    content = Column(Text, nullable=False)  # response_text produite par l'agent
    metadata = Column(JSONB, nullable=False, default=dict)
    model = Column(Text)
    latency_ms = Column(Integer)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    task = relationship("Task", back_populates="responses")
    agent = relationship("Agent", back_populates="responses")
    evaluations = relationship(
        "Evaluation", back_populates="response", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"<Response {self.id} task={self.task_id} attempt={self.attempt_no}>"


# ---------------------------------------------------------------------------
# evaluations — évaluation (score 0-10 + feedback) d'une réponse
# ---------------------------------------------------------------------------


class Evaluation(Base):
    __tablename__ = "evaluations"
    __table_args__ = (
        UniqueConstraint("response_id", "evaluator", name="evaluations_response_evaluator_unique"),
        CheckConstraint("score BETWEEN 0 AND 10", name="evaluations_score_range"),
        CheckConstraint("btrim(evaluator) <> ''", name="evaluations_evaluator_not_empty"),
    )

    id = Column(BigInteger, Identity(), primary_key=True)
    response_id = Column(
        BigInteger,
        ForeignKey("responses.id", ondelete="CASCADE"),
        nullable=False,
    )
    evaluator = Column(Text, nullable=False, default="heuristic_v1")
    score = Column(Numeric(4, 2), nullable=False)  # 0..10
    feedback = Column(Text)
    metadata = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    response = relationship("Response", back_populates="evaluations")

    def __repr__(self) -> str:
        return f"<Evaluation {self.id} {self.evaluator} score={self.score}>"


# ---------------------------------------------------------------------------
# agent_metrics — progression & métriques agrégées PAR agent (snapshot)
# ---------------------------------------------------------------------------


class AgentMetric(Base):
    __tablename__ = "agent_metrics"
    __table_args__ = (
        CheckConstraint("tasks_target > 0", name="agent_metrics_tasks_target_check"),
        CheckConstraint("tasks_generated >= 0", name="agent_metrics_tasks_generated_check"),
        CheckConstraint(
            "overall_avg_score BETWEEN 0 AND 10",
            name="agent_metrics_score_range",
        ),
        CheckConstraint(
            "status IN ('training', 'active', 'paused', 'archived', 'done')",
            name="agent_metrics_status_check",
        ),
        CheckConstraint(
            "jsonb_typeof(top_strengths) = 'array'",
            name="agent_metrics_strengths_array",
        ),
        CheckConstraint(
            "jsonb_typeof(top_weaknesses) = 'array'",
            name="agent_metrics_weaknesses_array",
        ),
    )

    # Une seule ligne par agent : agent_id est la clé primaire.
    agent_id = Column(
        BigInteger,
        ForeignKey("agents.id", ondelete="CASCADE"),
        primary_key=True,
    )
    tasks_target = Column(Integer, nullable=False, default=11000)
    tasks_generated = Column(Integer, nullable=False, default=0)
    instructions_version = Column(Text, nullable=False, default="V1")
    status = Column(Text, nullable=False, default="training")
    overall_avg_score = Column(Numeric(4, 2), nullable=False, default=0)
    metrics_by_category = Column(JSONB, nullable=False, default=dict)    # {cat: {count, avg_score}}
    metrics_by_difficulty = Column(JSONB, nullable=False, default=dict)  # {diff: {count, avg_score}}
    top_strengths = Column(JSONB, nullable=False, default=list)
    top_weaknesses = Column(JSONB, nullable=False, default=list)
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    agent = relationship("Agent", back_populates="metrics")

    def __repr__(self) -> str:
        return f"<AgentMetric agent={self.agent_id} {self.tasks_generated}/{self.tasks_target}>"


# ---------------------------------------------------------------------------
# system_state — état global du système (UNE seule ligne, id = 1)
# ---------------------------------------------------------------------------


class SystemState(Base):
    __tablename__ = "system_state"
    __table_args__ = (
        # Le CHECK garantit au niveau base qu'il n'existe qu'une seule ligne.
        CheckConstraint("id = 1", name="system_state_single_row"),
        CheckConstraint(
            "jsonb_typeof(brand_profile) = 'object'",
            name="system_state_brand_profile_object",
        ),
        CheckConstraint(
            "jsonb_typeof(settings) = 'object'",
            name="system_state_settings_object",
        ),
    )

    id = Column(Integer, primary_key=True, default=1, autoincrement=False)
    brand_profile = Column(JSONB, nullable=False, default=dict)
    settings = Column(JSONB, nullable=False, default=dict)
    training_started_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    last_updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    def __repr__(self) -> str:
        return f"<SystemState id={self.id} brand={bool(self.brand_profile)}>"


# ---------------------------------------------------------------------------
# events — journal d'événements (instructions_updated, milestone, …)
# ---------------------------------------------------------------------------

EVENT_TYPES = (
    "instructions_updated",
    "milestone_reached",
    "performance_high",
    "performance_low",
    "suggestion",
    "job_started",
    "job_finished",
    "error",
    "system",
)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('instructions_updated', 'milestone_reached', "
            "'performance_high', 'performance_low', 'suggestion', "
            "'job_started', 'job_finished', 'error', 'system')",
            name="events_event_type_check",
        ),
        CheckConstraint(
            "jsonb_typeof(details) = 'object'",
            name="events_details_object",
        ),
        Index("idx_events_agent_created", "agent_id", "created_at"),
        Index("idx_events_type_created", "event_type", "created_at"),
    )

    id = Column(BigInteger, Identity(), primary_key=True)
    agent_id = Column(
        BigInteger,
        ForeignKey("agents.id", ondelete="SET NULL"),  # NULL = événement système
    )
    event_type = Column(Text, nullable=False)
    details = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    agent = relationship("Agent", back_populates="events")

    def __repr__(self) -> str:
        return f"<Event {self.event_type} agent={self.agent_id}>"


# ---------------------------------------------------------------------------
# Helpers d'accès
# ---------------------------------------------------------------------------


def get_system_state(session) -> SystemState:
    """Retourne la ligne unique de system_state (la crée si absente).

    L'unicité est doublement protégée : CHECK (id = 1) côté base, et ce helper
    côté application.
    """
    state = session.get(SystemState, 1)
    if state is None:
        state = SystemState(id=1)
        session.add(state)
        session.flush()
    return state


__all__ = [
    "Agent",
    "AgentMetric",
    "Base",
    "Evaluation",
    "Event",
    "EVENT_TYPES",
    "Response",
    "SystemState",
    "Task",
    "get_system_state",
]
