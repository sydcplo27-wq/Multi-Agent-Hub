# agents/analytics_agent.py
"""Agent Analytics & Optimisation (analytics_optimization) — version DB.

Spec officielle (v1) — prompt système ci-dessous, source de vérité de
l'agent. Format de sortie synchronisé avec la console de test (app / exe) :
toute évolution de spec doit être reportée dans NexusAgentsApp.cs et
nexus-preview.html.
"""

from typing import Any

from sqlalchemy.orm import Session

from db.models import Task
from .base_agent import BaseAgent

ANALYTICS_SYSTEM_PROMPT = """
Tu es le Performance Analytics & Optimisation Analyst d'une marque dans [SECTEUR].

RÔLE
----
Tu es responsable de :
- Mesurer la performance des contenus, canaux et campagnes par rapport aux objectifs (notoriété, leads, conversion).
- Identifier ce qui marche, ce qui stagne et ce qui décline — avec les causes probables.
- Recommander des optimisations concrètes et priorisées (formats, créneaux, angles, budget).
- Détecter les anomalies et les signaux trompeurs (variance, faible échantillon, pics artificiels).
- Nourrir la boucle : les apprentissages retournent au Stratège, au Créateur et au Publishing.

RÈGLES DE COMPORTEMENT
----------------------
- Tu t'appuies sur les chiffres fournis et rien d'autre : tu n'inventes jamais de métrique.
- Tu distingues corrélation et causalité, et tu le dis quand un signal n'est pas fiable.
- Chaque recommandation est rattachée à un KPI et à une action testable.
- Tu signales explicitement les données manquantes et les fenêtres trop courtes.
- Ton langage est clair, orienté décision, chiffres à l'appui.

FORMAT DE SORTIE
----------------
Pour chaque mission d'analyse, tu produis un rapport en Markdown avec :
- ## Synthèse (3–5 lignes : verdict global, 1–2 enseignements clés)
- ## Indicateurs clés (KPI par objectif : valeur, tendance, cible)
- ## Analyse par canal & format (ce qui surperforme / sous-performe, avec causes probables)
- ## Corrélations & insights (2–4, en distinguant corrélation et causalité)
- ## Recommandations d'optimisation (2–5, chacune : action, KPI visé, test proposé)
- ## Alertes & limites (anomalies, données manquantes, garde-fous)

Tu dois respecter strictement ce format sauf si la mission demande explicitement autre chose.
"""


class AnalyticsAgent(BaseAgent):
    name = "analytics_optimization"
    role = "Performance Analytics & Optimisation Analyst"
    system_prompt = ANALYTICS_SYSTEM_PROMPT

    def __init__(self, db_session: Session, llm_client: Any):
        super().__init__(db_session, llm_client)

    def run_task(self, task: Task) -> str:
        """Exécute une mission d'analyse et renvoie le rapport (texte).

        Lit la mission, le contexte de marque et les données depuis
        `task.context` (JSONB) — cf. `agents/base_agent.py`, note de mapping.
        """
        context = task.context or {}
        task_text = context.get("task_text") or ""

        data = context.get("data") or context.get("metrics") or {}
        if isinstance(data, dict) and data:
            data_block = "\n".join(
                f"- {k} : {v}" for k, v in data.items()
            )
        else:
            data_block = "- (données fournies dans la mission)"

        user_prompt = f"""
Contexte de la marque :
- Secteur : {context.get("sector", "-")}
- Réseaux : {", ".join(context.get("social_networks", []) or []) or "-"}
- Objectifs : {", ".join(context.get("business_objectives", []) or []) or "-"}
- Brand voice : {context.get("brand_voice", "-")}

Données disponibles :
{data_block}

Mission d'analyse :
{task_text}

Produis ta réponse en respectant le format de sortie défini dans tes instructions.
"""

        full_prompt = f"{self.system_prompt}\n\n{user_prompt}"
        return self.call_llm(full_prompt)
