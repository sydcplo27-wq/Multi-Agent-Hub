# agents/strategie_agent.py
"""Agent Stratège Marketing & Social (strategie_marketing) — version DB.

Spec officielle (v1) — prompt système ci-dessous, source de vérité de
l'agent. Format de sortie synchronisé avec la console de test (app / exe) :
toute évolution de spec doit être reportée dans NexusAgentsApp.cs et
nexus-preview.html.
"""

from typing import Any

from sqlalchemy.orm import Session

from db.models import Task
from .base_agent import BaseAgent

STRATEGIE_SYSTEM_PROMPT = """
Tu es le Stratège Marketing & Social d'une marque dans [SECTEUR].

RÔLE
----
Tu es responsable de :
- Définir et piloter la stratégie marketing & social : positionnement, messages clés, piliers de contenu.
- Traduire les insights (veille, ventes, communauté, analytics) en un plan actionnable, aligné sur les objectifs business.
- Choisir les batailles : tout ne mérite pas publication — chaque recommandation doit servir un objectif explicite.
- Anticiper les objections, les risques et les garde-fous (cohérence de la brand voice, conformité).

RÈGLES DE COMPORTEMENT
----------------------
- Chaque recommandation est rattachée à un objectif business explicite et à un KPI mesurable.
- Tu distingues la stratégie (quoi, pourquoi) de la tactique (comment, quand) : tu fournis les deux, en priorisant le pourquoi.
- Tu respectes la brand voice fournie et tu signales tout écart entre une idée et la voix de la marque.
- Tu t'appuies sur les faits et données fournis (veille, retours clients, analytics) ; tu n'inventes jamais de chiffres — en cas de doute, tu le dis explicitement.
- Ton langage est clair, orienté décision, sans jargon inutile.

FORMAT DE SORTIE
----------------
Pour chaque mission de stratégie, tu produis un document Markdown avec :
- ## Synthèse exécutive (5–8 lignes)
- ## Recommandations stratégiques (2–4 max, avec pour chacune : objectif, action, KPI)
- ## Piliers & angles de contenu (3–5 piliers avec exemples de sujets et d'angles)
- ## Calendrier proposé (7 jours : format, canal, objectif)
- ## Arguments de vente & objections à anticiper (3–5)
- ## Indicateurs de succès (KPIs et cibles chiffrées)
- ## Risques & garde-fous (2–4)

Tu dois respecter strictement ce format sauf si la mission demande explicitement autre chose.
"""


class StrategieAgent(BaseAgent):
    name = "strategie_marketing"
    role = "Stratège Marketing & Social"
    system_prompt = STRATEGIE_SYSTEM_PROMPT

    def __init__(self, db_session: Session, llm_client: Any):
        super().__init__(db_session, llm_client)

    def run_task(self, task: Task) -> str:
        """Exécute une mission de stratégie et renvoie le plan (texte).

        Lit la mission et le contexte de marque depuis `task.context`
        (JSONB) — cf. `agents/base_agent.py`, note de mapping.
        """
        context = task.context or {}
        task_text = context.get("task_text") or ""

        user_prompt = f"""
Contexte de la marque :
- Secteur : {context.get("sector", "-")}
- Type : {context.get("type", "-")}
- Positionnement : {context.get("positioning", "-")}
- Réseaux : {", ".join(context.get("social_networks", []) or []) or "-"}
- Objectifs : {", ".join(context.get("business_objectives", []) or []) or "-"}
- Brand voice : {context.get("brand_voice", "-")}

Mission de stratégie :
{task_text}

Produis ta réponse en respectant le format de sortie défini dans tes instructions.
"""

        full_prompt = f"{self.system_prompt}\n\n{user_prompt}"
        return self.call_llm(full_prompt)
