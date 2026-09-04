# agents/base_agent.py
"""BaseAgent abstrait, adossé à SQLAlchemy (`db/models.py`).

Chaque agent métier (Veille, Stratège, Créateur, …, Main Agent) hérite de
cette classe et implémente `run_task(task) -> str`.

Toutes les opérations DB passent par la session injectée, avec un commit par
méthode publique (transaction courte, prête à l'emploi). La version JSON
(légère) de `nexus_agents/base_agent.py` reste disponible pour la boucle de
développement hors DB.

Note de mapping : la table `tasks` ne possède pas de colonne `task_text` ;
le texte de la mission est stocké dans `tasks.context` sous la clé
`"task_text"` (le contexte JSONB complémentaire est fusionné dessous).
"""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from db.models import (
    EVENT_TYPES,
    Agent,
    AgentMetric,
    Evaluation,
    Event,
    Response,
    Task,
)

DIFFICULTIES = {"easy", "medium", "hard"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BaseAgent(ABC):
    """Classe de base DB des agents.

    Attributs à redéfinir dans chaque sous-classe :
      - name          : identifiant court (ex. "veille_insights")
      - role          : rôle affiché
      - system_prompt : prompt système complet
      - agent_type    : "specialist" (défaut) ou "orchestrator" (Main Agent)
      - evaluator     : nom de l'évaluateur par défaut ("heuristic_v1")
    """

    name: str = "agent"
    role: str = "Agent"
    system_prompt: str = ""
    agent_type: str = "specialist"
    evaluator: str = "heuristic_v1"

    def __init__(
        self,
        db_session: Session,
        llm_client: Any,
        *,
        auto_register: bool = True,
    ) -> None:
        self.db_session = db_session
        self.llm = llm_client
        self._agent: Optional[Agent] = None
        if auto_register:
            self._ensure_agent_row()

    # ------------------------------------------------------------------
    # Registre & helpers privés
    # ------------------------------------------------------------------

    def _commit(self) -> None:
        """Commit propre de la transaction courante."""
        self.db_session.commit()

    def _ensure_agent_row(self) -> Agent:
        """Crée la ligne `agents` si absente, sinon la récupère (et resynchronise la persona)."""
        if self._agent is not None:
            return self._agent
        agent = (
            self.db_session.query(Agent)
            .filter(Agent.name == self.name)
            .first()
        )
        if agent is None:
            agent = Agent(
                name=self.name,
                role=self.role,
                agent_type=self.agent_type,
                system_prompt=self.system_prompt or None,
                instructions_version="V1",
                status="training",
            )
            self.db_session.add(agent)
            self._commit()  # l'id est disponible après flush+commit
        else:
            # La classe reste la source de vérité de la persona : on
            # resynchronise le rôle / prompt / type (jamais l'état
            # d'entraînement : instructions_version, status, métriques).
            changed = False
            if agent.role != self.role:
                agent.role = self.role
                changed = True
            if agent.agent_type != self.agent_type:
                agent.agent_type = self.agent_type
                changed = True
            if self.system_prompt and agent.system_prompt != self.system_prompt:
                agent.system_prompt = self.system_prompt
                changed = True
            if changed:
                self._commit()
        self._agent = agent
        return agent

    def get_agent_model(self) -> Agent:
        """Retourne la ligne SQLAlchemy `Agent` (créée si absente)."""
        return self._ensure_agent_row()

    # ------------------------------------------------------------------
    # Version des instructions
    # ------------------------------------------------------------------

    def update_instructions_version(self, new_version: str) -> Agent:
        """Met à jour `instructions_version` (ligne `agents` + `agent_metrics`).

        Journalise un événement `instructions_updated`.
        """
        new_version = (new_version or "").strip()
        if not new_version:
            raise ValueError("Version d'instructions vide.")
        agent = self._ensure_agent_row()
        old_version = agent.instructions_version
        agent.instructions_version = new_version
        metric = (
            self.db_session.query(AgentMetric)
            .filter(AgentMetric.agent_id == agent.id)
            .first()
        )
        if metric is not None:
            metric.instructions_version = new_version
        self._commit()
        self.add_event(
            "instructions_updated",
            f"Instructions {old_version} → {new_version}.",
        )
        return agent

    # ------------------------------------------------------------------
    # Cycle de vie d'une tâche
    # ------------------------------------------------------------------

    def create_task(
        self,
        category: str,
        difficulty: str,
        task_text: str,
        context: Optional[Dict[str, Any]] = None,
        external_id: Optional[str] = None,
    ) -> Task:
        """Crée une tâche `pending` pour cet agent.

        La mission est stockée dans `context["task_text"]` (JSONB) — cf. note
        de mapping en tête de module.
        """
        category = (category or "").strip()
        difficulty = (difficulty or "").strip()
        task_text = (task_text or "").strip()
        if not category:
            raise ValueError("Catégorie de tâche vide.")
        if difficulty not in DIFFICULTIES:
            raise ValueError(
                f"Difficulté inconnue : {difficulty!r}. "
                f"Valeurs autorisées : {', '.join(sorted(DIFFICULTIES))}."
            )
        if not task_text:
            raise ValueError("Texte de la tâche vide.")
        agent = self._ensure_agent_row()
        context_json = dict(context or {})
        context_json["task_text"] = task_text  # la mission prime toujours
        task = Task(
            agent_id=agent.id,
            external_ref=external_id,
            category=category,
            difficulty=difficulty,
            status="pending",
            context=context_json,
        )
        self.db_session.add(task)
        self._commit()
        return task

    def mark_task_executed(
        self,
        task: Task,
        error_message: Optional[str] = None,
    ) -> Task:
        """Passe la tâche en `completed` (ou `failed` si erreur)."""
        now = _utcnow()
        task.status = "failed" if error_message else "completed"
        if task.started_at is None:
            task.started_at = now
        task.completed_at = now
        if error_message:
            task.context = dict(task.context or {})
            task.context["error"] = error_message
        self._commit()
        return task

    # ------------------------------------------------------------------
    # Réponses & évaluations
    # ------------------------------------------------------------------

    def save_response(
        self,
        task: Task,
        response_text: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Response:
        """Sauvegarde une réponse (nouvelle tentative, attempt_no incrémenté)."""
        if not response_text or not response_text.strip():
            raise ValueError("Réponse vide.")
        agent = self._ensure_agent_row()
        previous = (
            self.db_session.query(Response)
            .filter(Response.task_id == task.id)
            .count()
        )
        response = Response(
            task_id=task.id,
            agent_id=agent.id,
            attempt_no=previous + 1,
            content=response_text,
            metadata=dict(metadata or {}),
        )
        self.db_session.add(response)
        self._commit()
        return response

    def save_evaluation(
        self,
        response: Response,
        score: float,
        feedback_text: Optional[str] = None,
        category: Optional[str] = None,
        difficulty: Optional[str] = None,
    ) -> Evaluation:
        """Note une réponse (0–10) avec feedback, par l'évaluateur de l'agent."""
        score = round(float(score), 2)
        if not 0.0 <= score <= 10.0:
            raise ValueError(f"Score hors bornes (0–10) : {score}")
        meta: Dict[str, Any] = {}
        if category:
            meta["category"] = category
        if difficulty:
            meta["difficulty"] = difficulty
        evaluation = Evaluation(
            response_id=response.id,
            evaluator=self.evaluator,
            score=score,
            feedback=feedback_text,
            metadata=meta,
        )
        self.db_session.add(evaluation)
        self._commit()
        return evaluation

    # ------------------------------------------------------------------
    # Métriques agrégées (une ligne `agent_metrics` par agent)
    # ------------------------------------------------------------------

    def _metric_row(self) -> AgentMetric:
        """Récupère ou crée la ligne `agent_metrics` de cet agent."""
        agent = self._ensure_agent_row()
        metric = (
            self.db_session.query(AgentMetric)
            .filter(AgentMetric.agent_id == agent.id)
            .first()
        )
        if metric is None:
            metric = AgentMetric(
                agent_id=agent.id,
                tasks_target=11000,
                tasks_generated=0,
                instructions_version=agent.instructions_version,
                status="training",
                overall_avg_score=0,
                metrics_by_category={},
                metrics_by_difficulty={},
                top_strengths=[],
                top_weaknesses=[],
            )
            self.db_session.add(metric)
            self.db_session.flush()
        return metric

    @staticmethod
    def _weighted_update(
        bucket: Dict[str, Any],
        key: str,
        count: int,
        avg_score: Optional[float],
    ) -> None:
        """Moyenne pondérée incrémentale dans un bucket {count, avg_score}."""
        entry = bucket.get(key) or {"count": 0, "avg_score": 0.0}
        old_count = int(entry.get("count", 0))
        old_avg = float(entry.get("avg_score", 0.0))
        new_count = old_count + count
        if avg_score is None:
            new_avg = old_avg  # pas de score : on ne change pas la moyenne
        else:
            new_avg = (old_count * old_avg + count * float(avg_score)) / max(
                new_count, 1
            )
        bucket[key] = {
            "count": new_count,
            "avg_score": round(new_avg, 2),
        }

    def increment_metrics(
        self,
        count: int,
        category: str,
        difficulty: str,
        avg_score_for_batch: Optional[float] = None,
    ) -> AgentMetric:
        """Incrémente `tasks_generated` et met à jour les moyennes.

        - `metrics_by_category` / `metrics_by_difficulty` : moyennes pondérées
          incrémentales par bucket.
        - `overall_avg_score` : moyenne globale recalculée depuis les buckets
          par catégorie (source de vérité).
        """
        metric = self._metric_row()
        metric.tasks_generated = int(metric.tasks_generated or 0) + count

        by_cat = dict(metric.metrics_by_category or {})
        by_diff = dict(metric.metrics_by_difficulty or {})
        self._weighted_update(by_cat, category, count, avg_score_for_batch)
        self._weighted_update(by_diff, difficulty, count, avg_score_for_batch)
        metric.metrics_by_category = by_cat
        metric.metrics_by_difficulty = by_diff

        total = sum(int(entry.get("count", 0)) for entry in by_cat.values())
        weighted = sum(
            int(entry.get("count", 0)) * float(entry.get("avg_score", 0.0))
            for entry in by_cat.values()
        )
        metric.overall_avg_score = round(weighted / max(total, 1), 2)

        metric.updated_at = _utcnow()
        self._commit()
        return metric

    # ------------------------------------------------------------------
    # Événements
    # ------------------------------------------------------------------

    def add_event(self, event_type: str, details_text: str) -> Event:
        """Journalise un événement au nom de CET agent.

        (Le Main Agent surcharge cette méthode pour journaliser au nom des
        agents spécialisés : `add_event(agent_name, event_type, details)`.)
        """
        if event_type not in EVENT_TYPES:
            raise ValueError(
                f"Type d'événement inconnu : {event_type!r}. "
                f"Types autorisés : {', '.join(EVENT_TYPES)}"
            )
        agent = self._ensure_agent_row()
        event = Event(
            agent_id=agent.id,
            event_type=event_type,
            details={"message": details_text},
        )
        self.db_session.add(event)
        self._commit()
        return event

    # ------------------------------------------------------------------
    # LLM
    # ------------------------------------------------------------------

    def call_llm(self, prompt: str, **kwargs: Any) -> str:
        """Délègue l'appel au client LLM injecté (`generate(prompt, **kwargs)`)."""
        return self.llm.generate(prompt, **kwargs)

    # ------------------------------------------------------------------
    # Point d'entrée métier (implémenté par chaque agent)
    # ------------------------------------------------------------------

    @abstractmethod
    def run_task(self, task: Task) -> str:
        """Exécute une tâche et renvoie le texte de réponse."""
        raise NotImplementedError
