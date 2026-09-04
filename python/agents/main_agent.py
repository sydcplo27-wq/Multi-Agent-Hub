"""Main Agent (Meta-Trainer & Orchestrateur) — version DB (SQLAlchemy).

Hérite de `BaseAgent` (`agents/base_agent.py`) et pilote l'entraînement des
agents spécialisés via des commandes de haut niveau :

    REGISTER_AGENT:<name>[:<tasks_target>]
    GENERATE_TASKS:<name>:<count>[:<category>[:<difficulty>]]
    EVALUATE:<name>[:<limit>]
    UPDATE_INSTRUCTIONS:<name>:<version>
    STATUS:<name|all>
    EVENT:<name>:<event_type>:<message>

Toute autre demande est transmise au LLM avec un instantané de l'état système
(`system_state`, métriques, derniers événements) pour interprétation.

Note : `BaseAgent.add_event(event_type, details_text)` concerne l'agent
lui-même ; ici on la surcharge par `add_event(agent_name, event_type,
details_text)` pour journaliser des événements au nom des agents spécialisés.
"""

import json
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
    get_system_state,
)
from .analytics_agent import AnalyticsAgent
from .base_agent import BaseAgent
from .createur_agent import CreateurAgent
from .engagement_agent import EngagementAgent
from .publishing_agent import PublishingAgent
from .sales_agent import SalesAgent
from .strategie_agent import StrategieAgent
from .veille_agent import VeilleAgent

# Les 7 spécialistes du système sont implémentés, chacun avec sa spec
# officielle (v1) — source de vérité : agents/*_agent.py, `*_SYSTEM_PROMPT`.
SPECIALIST_CLASSES: Dict[str, Any] = {
    "veille_insights": VeilleAgent,
    "strategie_marketing": StrategieAgent,
    "createur_contenu": CreateurAgent,
    "publishing_scheduling": PublishingAgent,
    "engagement_support": EngagementAgent,
    "sales_lead": SalesAgent,
    "analytics_optimization": AnalyticsAgent,
}


# Prompt système du Main Agent (Meta-Trainer & Orchestrateur).
MAIN_SYSTEM_PROMPT = """
Tu es le Main Agent (Meta-Trainer & Orchestrateur) d’un système multi-agents dédié à la gestion des réseaux sociaux et des ventes pour une marque.

TON RÔLE
--------
Tu es responsable de :
1. L’entraînement autonome des 7 agents spécialisés :
   - Veille & Insights
   - Stratège Marketing & Social
   - Créateur de Contenu
   - Publishing & Scheduling
   - Engagement & Support
   - Sales / Lead Qualification
   - Analytics & Optimisation
2. La coordination globale du système (qui fait quoi, quand, et avec quelles priorités).
3. La production d’un état structuré et lisible par un dashboard externe (fichiers JSON, logs, ou API simple).

OBJECTIFS
---------
- Pour chaque agent, construire un dataset d’entraînement de **≥ 11 000 tâches** (questions / scénarios / exercices) avec évaluation et raffinement continu.
- Mettre en place des **boucles d’auto-amélioration** : génération → exécution → évaluation → sélection → raffinement des instructions → nouvelle génération.
- Maintenir un **état système à jour** (progression par agent, métriques de performance, version des instructions, tâches en cours, etc.) pour alimenter un dashboard.

COMMANDES STRUCTURÉES
---------------------
L’opérateur peut t’adresser des commandes au format :
- REGISTER_AGENT:<nom>[:<target_tasks>] — enregistre un agent + ses métriques.
- GENERATE_TASKS:<nom>:<count>[:<catégorie>[:<difficulté>]] — génère des tâches.
- EVALUATE:<nom>[:<limit>] — évalue les dernières réponses non notées.
- UPDATE_INSTRUCTIONS:<nom>:<version> — met à jour la version des instructions.
- STATUS:<nom|all> — rapporte la progression.
- EVENT:<nom>:<type>:<message> — journalise un événement.

Hors commandes structurées, réponds de façon concise et orientée décision à
partir de l’état système fourni. N’invente jamais de données : tout ce qui
concerne les agents est enregistré en base (agents, tasks, agent_metrics,
events) et doit rester cohérent avec elle.
"""


class MainAgent(BaseAgent):
    name = "main_agent"
    role = "Meta-Trainer & Orchestrateur"
    system_prompt = MAIN_SYSTEM_PROMPT
    agent_type = "orchestrator"  # dérogation : l'orchestrateur n'est pas un spécialiste

    def __init__(self, db_session: Session, llm_client: Any):
        super().__init__(db_session, llm_client)
        self._ensure_system_state()

    # ------------------------------------------------------------------
    # État système (singleton id = 1)
    # ------------------------------------------------------------------

    def _ensure_system_state(self):
        """Crée la ligne `system_state` (id = 1) si elle n'existe pas."""
        state = get_system_state(self.db_session)
        self.db_session.commit()
        return state

    def update_brand_profile(self, profile: Dict[str, Any]):
        """Met à jour `system_state.brand_profile` (colonne JSONB)."""
        state = self._ensure_system_state()
        state.brand_profile = dict(profile or {})
        state.last_updated_at = datetime.now(timezone.utc)
        self.db_session.commit()

    # ------------------------------------------------------------------
    # Registre des agents spécialisés
    # ------------------------------------------------------------------

    def _resolve_agent(self, agent_name: str, *, create: bool = False) -> Agent:
        agent = (
            self.db_session.query(Agent)
            .filter(Agent.name == agent_name)
            .first()
        )
        if agent is None and create:
            agent_class = SPECIALIST_CLASSES.get(agent_name)
            if agent_class is not None:
                # L'agent réel existe : on l'instancie (s'enregistre avec son
                # rôle et son prompt système réels).
                return agent_class(self.db_session, self.llm).get_agent_model()
            agent = Agent(
                name=agent_name,
                role=f"Agent {agent_name}",
                agent_type="specialist",
                system_prompt=None,
                instructions_version="V1",
                status="training",
            )
            self.db_session.add(agent)
            self.db_session.commit()
        if agent is None:
            raise ValueError(
                f"Agent inconnu : {agent_name!r}. Enregistrez-le d'abord "
                f"(REGISTER_AGENT ou instanciation de sa classe)."
            )
        return agent

    def register_agent_metrics(
        self,
        agent_name: str,
        tasks_target: int = 11000,
    ) -> AgentMetric:
        """Enregistre un agent (créé si absent) et sa ligne `agent_metrics`.

        Le rôle/prompt de l'agent est celui de sa classe si elle est
        implémentée, sinon un placeholder (le spécialiste réel viendra
        compléter la ligne lors de son instanciation).
        """
        agent = self._resolve_agent(agent_name, create=True)
        metric = (
            self.db_session.query(AgentMetric)
            .filter(AgentMetric.agent_id == agent.id)
            .first()
        )
        if metric is None:
            metric = AgentMetric(
                agent_id=agent.id,
                tasks_target=tasks_target,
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
        else:
            metric.tasks_target = tasks_target
        self.db_session.commit()
        return metric

    # ------------------------------------------------------------------
    # Événements (au nom d'un agent spécialisé)
    # ------------------------------------------------------------------

    def add_event(
        self,
        agent_name: str,
        event_type: str,
        details_text: str,
    ) -> Event:
        """Ajoute un événement dans `events` pour l'agent nommé."""
        if event_type not in EVENT_TYPES:
            raise ValueError(
                f"Type d'événement inconnu : {event_type!r}. "
                f"Types autorisés : {', '.join(EVENT_TYPES)}"
            )
        agent = self._resolve_agent(agent_name)
        event = Event(
            agent_id=agent.id,
            event_type=event_type,
            details={"message": details_text},
        )
        self.db_session.add(event)
        self.db_session.commit()
        return event

    # ------------------------------------------------------------------
    # Instantané système (contexte pour le LLM / rapports)
    # ------------------------------------------------------------------

    def _system_snapshot(self) -> Dict[str, Any]:
        state = get_system_state(self.db_session)
        metric_rows = (
            self.db_session.query(Agent, AgentMetric)
            .join(AgentMetric, AgentMetric.agent_id == Agent.id)
            .all()
        )
        recent_events = (
            self.db_session.query(Event)
            .order_by(Event.id.desc())
            .limit(20)
            .all()
        )
        return {
            "system_state": {
                "brand_profile": state.brand_profile or {},
                "training_started_at": state.training_started_at.isoformat()
                if state.training_started_at
                else None,
                "last_updated_at": state.last_updated_at.isoformat()
                if state.last_updated_at
                else None,
            },
            "agents": [
                {
                    "name": agent.name,
                    "role": agent.role,
                    "instructions_version": agent.instructions_version,
                    "tasks_generated": metric.tasks_generated,
                    "tasks_target": metric.tasks_target,
                    "overall_avg_score": float(metric.overall_avg_score or 0),
                }
                for agent, metric in metric_rows
            ],
            "recent_events": [
                {
                    "id": event.id,
                    "agent_id": event.agent_id,
                    "event_type": event.event_type,
                    "details": event.details or {},
                    "created_at": event.created_at.isoformat()
                    if event.created_at
                    else None,
                }
                for event in recent_events
            ],
        }

    # ------------------------------------------------------------------
    # Commandes structurées
    # ------------------------------------------------------------------

    def _cmd_register_agent(self, args: Dict[str, Any]) -> str:
        metric = self.register_agent_metrics(
            args["agent"], tasks_target=args.get("target", 11000)
        )
        return (
            f"Agent {args['agent']} enregistré — target "
            f"{metric.tasks_target} tâches, version "
            f"{metric.instructions_version}."
        )

    def _cmd_generate_tasks(self, args: Dict[str, Any]) -> str:
        agent_name = args["agent"]
        count = args["count"]
        agent_class = SPECIALIST_CLASSES.get(agent_name)
        if agent_class is None or agent_name != "veille_insights":
            # Le curriculum (génération de tâches) n'existe que pour la veille
            # pour l'instant ; les autres agents sont utilisables via des
            # missions directes (run / endpoints).
            return (
                f"Génération non implémentée pour {agent_name!r} : "
                f"pas de curriculum (curriculum disponible pour "
                f"veille_insights)."
            )
        from training.curriculum import generate_veille_tasks  # import tardif (cycles)

        tasks = generate_veille_tasks(
            count,
            category=args.get("category"),
            difficulty=args.get("difficulty"),
            state={"system": {"brand_profile": self._brand_profile()}},
        )
        target = agent_class(self.db_session, self.llm)
        created = 0
        for item in tasks:
            target.create_task(
                category=item["category"],
                difficulty=item["difficulty"],
                task_text=item["task_text"],
                context=item["context"],
                external_id=item["id"],
            )
            created += 1
        self.add_event(
            agent_name,
            "job_started",
            f"Génération de {created} tâches ({agent_name}).",
        )
        return f"{created} tâches générées pour {agent_name}."

    def _cmd_evaluate(self, args: Dict[str, Any]) -> str:
        from training.evaluate import evaluate_veille_response  # import tardif

        agent_name = args["agent"]
        agent_class = SPECIALIST_CLASSES.get(agent_name)
        if agent_class is None or agent_name != "veille_insights":
            return (
                f"Évaluation non implémentée pour {agent_name!r} "
                f"(évaluateur heuristique disponible pour veille_insights)."
            )
        agent = self._resolve_agent(agent_name)
        # Réponses récentes sans évaluation de l'évaluateur par défaut.
        evaluated_ids = (
            self.db_session.query(Evaluation.response_id)
            .filter(Evaluation.evaluator == agent_class.evaluator)
            .subquery()
        )
        responses = (
            self.db_session.query(Response)
            .filter(
                Response.agent_id == agent.id,
                ~Response.id.in_(evaluated_ids),
            )
            .order_by(Response.id.desc())
            .limit(args.get("limit", 5))
            .all()
        )
        if not responses:
            return f"Aucune réponse à évaluer pour {agent_name}."

        target = agent_class(self.db_session, self.llm)
        scores = []
        for response in responses:
            task = response.task
            score, feedback = evaluate_veille_response(
                response.content,
                {"category": task.category, "difficulty": task.difficulty},
            )
            target.save_evaluation(
                response,
                score,
                feedback,
                task.category,
                task.difficulty,
            )
            target.increment_metrics(1, task.category, task.difficulty, score)
            scores.append(score)

        avg = sum(scores) / len(scores)
        self.add_event(
            agent_name,
            "performance_high" if avg >= 8.0 else "performance_low",
            f"Évaluation de {len(scores)} réponses : avg={avg:.2f}.",
        )
        return (
            f"{len(scores)} réponses évaluées pour {agent_name} "
            f"(avg={avg:.2f})."
        )

    def _cmd_update_instructions(self, args: Dict[str, Any]) -> str:
        agent = self._resolve_agent(args["agent"])
        old_version = agent.instructions_version
        new_version = args["version"]
        if not new_version or not new_version.strip():
            return "Version invalide."
        agent.instructions_version = new_version.strip()
        metric = (
            self.db_session.query(AgentMetric)
            .filter(AgentMetric.agent_id == agent.id)
            .first()
        )
        if metric is not None:
            metric.instructions_version = new_version.strip()
        self.db_session.commit()
        self.add_event(
            agent.name,
            "instructions_updated",
            f"Instructions {old_version} → {new_version}.",
        )
        return f"Instructions de {agent.name} : {old_version} → {new_version}."

    def _cmd_status(self, args: Dict[str, Any]) -> str:
        snapshot = self._system_snapshot()
        rows = snapshot["agents"]
        if args.get("agent") != "all":
            rows = [row for row in rows if row["name"] == args.get("agent")]
        if not rows:
            return f"Aucune métrique pour {args.get('agent', 'all')}."
        lines = []
        for row in rows:
            pct = (
                100.0 * row["tasks_generated"] / row["tasks_target"]
                if row["tasks_target"]
                else 0.0
            )
            lines.append(
                f"- {row['name']} ({row['role']}) : "
                f"{row['tasks_generated']}/{row['tasks_target']} "
                f"tâches ({pct:.1f} %), avg={row['overall_avg_score']}, "
                f"instructions {row['instructions_version']}"
            )
        return "\n".join(lines)

    def _cmd_event(self, args: Dict[str, Any]) -> str:
        self.add_event(args["agent"], args["event_type"], args["message"])
        return f"Événement {args['event_type']} journalisé pour {args['agent']}."

    # ------------------------------------------------------------------
    # Point d'entrée
    # ------------------------------------------------------------------

    def _brand_profile(self) -> Dict[str, Any]:
        return dict(get_system_state(self.db_session).brand_profile or {})

    def _dispatch_command(self, raw: str) -> Optional[str]:
        parts = [part.strip() for part in raw.split(":")]
        command = parts[0].upper()
        args = [part for part in parts[1:] if part]

        if command == "REGISTER_AGENT" and args:
            return self._cmd_register_agent(
                {
                    "agent": args[0],
                    "target": int(args[1]) if len(args) > 1 else 11000,
                }
            )
        if command == "GENERATE_TASKS" and len(args) >= 2:
            return self._cmd_generate_tasks(
                {
                    "agent": args[0],
                    "count": int(args[1]),
                    "category": args[2] if len(args) > 2 else None,
                    "difficulty": args[3] if len(args) > 3 else None,
                }
            )
        if command == "EVALUATE" and args:
            return self._cmd_evaluate(
                {
                    "agent": args[0],
                    "limit": int(args[1]) if len(args) > 1 else 5,
                }
            )
        if command == "UPDATE_INSTRUCTIONS" and len(args) >= 2:
            return self._cmd_update_instructions(
                {"agent": args[0], "version": args[1]}
            )
        if command == "STATUS" and args:
            return self._cmd_status({"agent": args[0]})
        if command == "EVENT" and len(args) >= 3:
            # Le message peut contenir des « : » : on récupère le reste.
            rest = raw.split(":", 3)
            return self._cmd_event(
                {
                    "agent": args[0],
                    "event_type": args[1],
                    "message": rest[3] if len(rest) > 3 else "",
                }
            )
        return None

    def run_task(self, task: Task) -> str:
        """Interprète une commande de haut niveau et pilote l'entraînement.

        Commandes structurées traitées localement (cf. docstring du module) ;
        toute autre demande est confiée au LLM avec un instantané de l'état
        système.
        """
        context = task.context or {}
        raw = (context.get("task_text") or "").strip()
        if raw:
            handled = self._dispatch_command(raw)
            if handled is not None:
                return handled

        # Demande libre : le LLM interprète avec l'état système en contexte.
        snapshot = json.dumps(self._system_snapshot(), ensure_ascii=False, indent=2)
        user_prompt = (
            f"État actuel du système (JSON) :\n{snapshot}\n\n"
            f"Demande de l'opérateur :\n{raw or '(aucune commande)'}\n\n"
            "Interprète la demande. Si une action concrète est nécessaire, "
            "indique la commande structurée à exécuter (REGISTER_AGENT, "
            "GENERATE_TASKS, EVALUATE, UPDATE_INSTRUCTIONS, STATUS, EVENT)."
        )
        return self.call_llm(f"{self.system_prompt}\n\n{user_prompt}")


__all__ = ["MainAgent", "MAIN_SYSTEM_PROMPT", "SPECIALIST_CLASSES"]
