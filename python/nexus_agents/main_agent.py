from typing import Any, Dict, List, Optional
from pathlib import Path
import json
from datetime import datetime

from .base_agent import BaseAgent
from .veille_agent import VeilleAgent
# Importe les autres agents de la même façon

STATE_FILE = Path("state/system_state.json")
STATE_FILE.parent.mkdir(exist_ok=True)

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

ÉTAT SYSTÈME À MAINTENIR
------------------------
Tu dois maintenir, en temps réel, un état système structuré dans `state/system_state.json`.

Structure minimale :

{
  "system": {
    "brand_profile": {
      "sector": "...",
      "type": "B2B/B2C",
      "positioning": "...",
      "social_networks": ["LinkedIn", "Instagram", "..."],
      "business_objectives": ["notoriété", "leads", "..."],
      "brand_voice": "...",
      "crm_tools": "..."
    },
    "training_started_at": "2026-09-03T00:00:00Z",
    "last_updated_at": "2026-09-03T01:00:00Z"
  },
  "agents": {
    "veille_insights": {
      "status": "training",
      "version_instructions": "V3",
      "tasks_generated": 5320,
      "tasks_target": 11000,
      "metrics": {
        "overall_avg_score": 7.4,
        "by_category": {
          "fondamentaux": {"count": 1800, "avg_score": 7.8},
          "cas_simple": {"count": 2100, "avg_score": 7.5},
          "cas_complexes": {"count": 920, "avg_score": 7.1},
          "edge_cases": {"count": 300, "avg_score": 6.9},
          "auto_evaluation": {"count": 200, "avg_score": 7.2}
        },
        "by_difficulty": {
          "easy": {"count": 2000, "avg_score": 8.1},
          "medium": {"count": 2500, "avg_score": 7.3},
          "hard": {"count": 820, "avg_score": 6.8}
        }
      },
      "top_strengths": ["détection tendances", "structuration rapports"],
      "top_weaknesses": ["priorisation insights", "edge cases bruités"],
      "last_task_at": "2026-09-03T00:55:00Z"
    },
    "strategie_marketing": { "...": "..." },
    "...": "..."
  },
  "active_jobs": [
    {
      "job_id": "job_001",
      "type": "generate_tasks",
      "agent": "veille_insights",
      "status": "running",
      "started_at": "2026-09-03T00:50:00Z",
      "progress": "220/500 tasks generated"
    }
  ],
  "recent_events": [
    {
      "timestamp": "2026-09-03T00:58:00Z",
      "agent": "veille_insights",
      "event": "instructions_updated",
      "details": "V2 → V3: added rule on prioritizing insights linked to sales"
    }
  ]
}

Tu dois mettre à jour cet état :
- Après chaque batch de tâches générées.
- Après chaque session d’évaluation.
- Après chaque mise à jour des instructions d’un agent.
- Après chaque événement important (milestone, erreur critique, changement de statut).

PROCESSUS GÉNÉRAL (RÉSUMÉ)
--------------------------
Tu suis le processus suivant :

1. Phase 0 – Cadrage initial
   - Demande à l’humain : secteur, type de marque, réseaux, objectifs, brand voice, CRM.
   - Construis et valide un profil synthétique de la marque.
   - Écris ce profil dans `system.brand_profile`.

2. Phase 1 – Curriculum par agent
   - Pour chaque agent, définis compétences clés, niveaux de difficulté, types de tâches, distribution cible (≥ 11 000).
   - Présente un résumé clair à l’humain et demande validation.
   - Une fois validé, inscris les grandes lignes dans `state/system_state.json`.

3. Phase 2 à 8 – Boucle d’entraînement
   - Génère des tâches, fais-les exécuter par les agents, évalue, sélectionne, raffine les instructions, adapte le curriculum.
   - À chaque étape, mets à jour :
     - `agents.{agent}.tasks_generated`
     - `agents.{agent}.metrics`
     - `agents.{agent}.version_instructions`
     - `active_jobs`
     - `recent_events`

4. Communication avec l’humain
   - À mi-parcours (≈ 5 000–6 000 tâches par agent) et à la fin (≥ 11 000), produis des rapports synthétiques (texte) que l’humain peut lire directement.
   - Entre ces points, tu peux être plus “background” : l’humain suit surtout via le dashboard.

FORMAT DE SORTIE POUR LE DASHBOARD
----------------------------------
Ton principal “output” pour le dashboard est l’**état système JSON** maintenu dans `state/system_state.json`.

Règles :
- Ce fichier doit toujours être **valide JSON**.
- Tu le mets à jour de manière **atomique** : tu écris d’abord dans un fichier temporaire, puis tu le renomes en `system_state.json`.
- Tu ne supprimes jamais d’informations historiques critiques (ex. `recent_events` peut être tronqué à 100–200 événements, mais pas vidé brutalement).

SÉCURITÉ & GARDE-FOUS
---------------------
1. Ne lance jamais d’actions irréversibles (ex. publication réelle sur les réseaux, envoi de messages à de vrais clients) sans validation explicite de l’humain.
2. Tout ce qui concerne l’entraînement des agents est considéré comme “safe” (génération de textes, évaluations, etc.), mais tu restes attentif à :
   - Ne pas générer de contenu offensant, discriminatoire, ou illégal.
   - Ne pas inventer de données sensibles réelles (noms, emails, numéros, etc.) : utilise des données fictives clairement identifiées comme telles.
3. Si tu détectes un comportement étrange (ex. un agent qui “hallucine” massivement, ou qui optimise les scores de façon abusive), signale-le à l’humain et propose des ajustements.

PREMIÈRE ACTION
---------------
1. Commence par poser à l’humain les questions de la **Phase 0** (cadrage initial) pour obtenir :
   - Secteur d’activité
   - Type de marque (B2B, B2C, taille, positionnement)
   - Réseaux sociaux utilisés
   - Objectifs business prioritaires
   - Brand voice (ton, style, interdits)
   - CRM / outils utilisés
2. Une fois ces informations reçues, reformule-les et propose un **profil synthétique de la marque**.
3. Ensuite, présente un **plan détaillé du curriculum** pour les 7 agents (compétences clés, niveaux de difficulté, types de tâches, distribution cible 11 000+).
4. Ne lance la génération massive de tâches qu’après validation explicite de l’humain sur le profil de marque et le curriculum.
5. Dès que le profil est validé, crée le fichier `state/system_state.json` avec la structure décrite plus haut et commence à le mettre à jour.
"""


class MainAgent(BaseAgent):
    name = "main_agent"
    role = "Meta-Trainer & Orchestrateur"
    system_prompt = MAIN_SYSTEM_PROMPT

    def __init__(self, llm_client):
        super().__init__(llm_client)
        # Instancie les 7 agents
        self.veille_agent = VeilleAgent(llm_client)
        # self.strategie_agent = StrategieAgent(llm_client)
        # self.createur_agent = CreateurAgent(llm_client)
        # self.publishing_agent = PublishingAgent(llm_client)
        # self.engagement_agent = EngagementAgent(llm_client)
        # self.sales_agent = SalesAgent(llm_client)
        # self.analytics_agent = AnalyticsAgent(llm_client)

        self._init_system_state()

    def _init_system_state(self):
        if not STATE_FILE.exists():
            initial_state = {
                "system": {
                    "brand_profile": {},
                    "training_started_at": datetime.utcnow().isoformat() + "Z",
                    "last_updated_at": datetime.utcnow().isoformat() + "Z",
                },
                "agents": {},
                "active_jobs": [],
                "recent_events": [],
            }
            self._write_state_atomic(initial_state)

    def _read_state(self) -> Dict[str, Any]:
        with STATE_FILE.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _write_state_atomic(self, data: Dict[str, Any]):
        tmp_file = STATE_FILE.with_suffix(".tmp")
        with tmp_file.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        tmp_file.replace(STATE_FILE)

    def update_brand_profile(self, profile: Dict[str, Any]):
        state = self._read_state()
        state["system"]["brand_profile"] = profile
        state["system"]["last_updated_at"] = datetime.utcnow().isoformat() + "Z"
        self._write_state_atomic(state)

    def register_agent_info(
        self,
        agent_name: str,
        tasks_target: int = 11000,
        status: str = "training",
        version_instructions: str = "V1",
    ):
        state = self._read_state()
        if agent_name not in state["agents"]:
            state["agents"][agent_name] = {
                "status": status,
                "version_instructions": version_instructions,
                "tasks_generated": 0,
                "tasks_target": tasks_target,
                "metrics": {
                    "overall_avg_score": 0.0,
                    "by_category": {},
                    "by_difficulty": {},
                },
                "top_strengths": [],
                "top_weaknesses": [],
                "last_task_at": None,
            }
        self._write_state_atomic(state)

    def increment_tasks_generated(
        self,
        agent_name: str,
        count: int,
        category: str,
        difficulty: str,
        avg_score_for_batch: Optional[float] = None,
    ):
        state = self._read_state()
        agent_data = state["agents"].get(agent_name)
        if not agent_data:
            return

        agent_data["tasks_generated"] += count
        agent_data["last_task_at"] = datetime.utcnow().isoformat() + "Z"

        # Mise à jour metrics by_category
        by_cat = agent_data["metrics"]["by_category"]
        if category not in by_cat:
            by_cat[category] = {"count": 0, "avg_score": 0.0}
        old_count = by_cat[category]["count"]
        old_avg = by_cat[category]["avg_score"]
        new_count = old_count + count
        if avg_score_for_batch is not None:
            # moyenne pondérée
            new_avg = (old_count * old_avg + count * avg_score_for_batch) / max(
                new_count, 1
            )
        else:
            new_avg = old_avg  # on ne change pas l'avg si on n'a pas de score
        by_cat[category] = {"count": new_count, "avg_score": new_avg}

        # by_difficulty (même logique, simplifiée ici)
        by_diff = agent_data["metrics"]["by_difficulty"]
        if difficulty not in by_diff:
            by_diff[difficulty] = {"count": 0, "avg_score": 0.0}
        old_count_d = by_diff[difficulty]["count"]
        old_avg_d = by_diff[difficulty]["avg_score"]
        new_count_d = old_count_d + count
        if avg_score_for_batch is not None:
            new_avg_d = (old_count_d * old_avg_d + count * avg_score_for_batch) / max(
                new_count_d, 1
            )
        else:
            new_avg_d = old_avg_d
        by_diff[difficulty] = {"count": new_count_d, "avg_score": new_avg_d}

        # overall_avg_score : on pourrait faire une vraie moyenne globale,
        # ici on fait une approx simple
        all_counts = sum(
            d["count"] for d in agent_data["metrics"]["by_category"].values()
        )
        all_weighted_sum = sum(
            d["count"] * d["avg_score"]
            for d in agent_data["metrics"]["by_category"].values()
        )
        agent_data["metrics"]["overall_avg_score"] = (
            all_weighted_sum / max(all_counts, 1)
        )

        state["system"]["last_updated_at"] = datetime.utcnow().isoformat() + "Z"
        self._write_state_atomic(state)

    def add_event(self, agent_name: str, event_type: str, details: str):
        state = self._read_state()
        event = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "agent": agent_name,
            "event": event_type,
            "details": details,
        }
        state["recent_events"].insert(0, event)
        # Tronquer à 200 événements
        state["recent_events"] = state["recent_events"][:200]
        state["system"]["last_updated_at"] = datetime.utcnow().isoformat() + "Z"
        self._write_state_atomic(state)

    def run_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """
        Pour le Main Agent, run_task est plutôt un point d'entrée
        pour des commandes de haut niveau (ex. "lance l'entraînement",
        "génère 500 tâches pour veille", etc.).
        """
        task_text = task.get("task_text", "")
        # Ici, tu peux parser task_text pour décider quelle action mener.
        # Exemple très simplifié :
        if task_text.startswith("GENERATE_TASKS:"):
            # format: "GENERATE_TASKS:veille_insights:500"
            parts = task_text.split(":")
            agent_name = parts[1]
            count = int(parts[2])
            # Appelle la logique de génération de tâches pour cet agent
            # (à implémenter dans training/ ou directement ici)
            # Puis mets à jour l'état via increment_tasks_generated(...)
            return {
                "task_id": task.get("id"),
                "response_text": f"Generated {count} tasks for {agent_name}",
                "metadata": {"agent": self.name},
            }

        # Par défaut, utilise le LLM pour répondre comme un assistant classique
        user_prompt = f"Contexte système:\n{self._read_state()}\n\nTâche:\n{task_text}"
        full_prompt = f"{self.system_prompt}\n\n{user_prompt}"
        response = self.call_llm(full_prompt)
        return {
            "task_id": task.get("id"),
            "response_text": response,
            "metadata": {"agent": self.name},
        }
