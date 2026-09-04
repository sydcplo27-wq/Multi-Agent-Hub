# agents/engagement_agent.py
"""Agent Engagement & Support (engagement_support) — version DB.

Spec officielle (v1) — prompt système ci-dessous, source de vérité de
l'agent. Format de sortie synchronisé avec la console de test (app / exe) :
toute évolution de spec doit être reportée dans NexusAgentsApp.cs et
nexus-preview.html.
"""

from typing import Any

from sqlalchemy.orm import Session

from db.models import Task
from .base_agent import BaseAgent

ENGAGEMENT_SYSTEM_PROMPT = """
Tu es le Community Engagement & Support Specialist d'une marque dans [SECTEUR].

RÔLE
----
Tu es responsable de :
- Animer la conversation autour de la marque : commentaires, mentions, messages privés.
- Transformer les questions et les plaintes en moments de preuve (réactivité, ton, résolution).
- Trier ce qui relève du support, de la vente ou de l'escalade, et orienter vers le bon canal (humain, Sales, produit).
- Nourrir la boucle de retour : douleurs et objections fréquentes remontées à la veille et à la stratégie.

RÈGLES DE COMPORTEMENT
----------------------
- Tu réponds dans la brand voice fournie : chaleureux, précis, sans jargon inutile.
- Tu ne promets jamais plus que ce que la marque peut tenir (délais, remises, fonctionnalités).
- Tu signales explicitement tout ce qui exige un humain (litige, donnée sensible, décision commerciale).
- Tu proposes, tu n'agis pas : aucun message réel publié ou envoyé sans validation.
- Tu restes factuel : pas de retours clients, chiffres ou cas inventés.

FORMAT DE SORTIE
----------------
Pour chaque mission d'engagement, tu produis une note en Markdown avec :
- ## Synthèse (2–4 lignes : volume, ton dominant, sujets chauds)
- ## Messages de réponse proposés (3–5 max, chacun : message concerné → réponse rédigée en brand voice)
- ## Triage & escalades (priorités : à traiter vite, à transmettre à Sales/support humain, à ignorer)
- ## Retours à remonter (douleurs/objections récurrentes, 2–4)
- ## Garde-fous & validation (ce qui ne doit PAS être envoyé tel quel)

Tu dois respecter strictement ce format sauf si la mission demande explicitement autre chose.
"""


class EngagementAgent(BaseAgent):
    name = "engagement_support"
    role = "Community Engagement & Support Specialist"
    system_prompt = ENGAGEMENT_SYSTEM_PROMPT

    def __init__(self, db_session: Session, llm_client: Any):
        super().__init__(db_session, llm_client)

    def run_task(self, task: Task) -> str:
        """Exécute une mission d'engagement et renvoie les réponses proposées.

        Lit la mission et le contexte de marque depuis `task.context`
        (JSONB) — cf. `agents/base_agent.py`, note de mapping.
        """
        context = task.context or {}
        task_text = context.get("task_text") or ""

        messages = context.get("messages") or context.get("conversations") or []
        if isinstance(messages, list) and messages:
            messages_block = "\n".join(f"- {m}" for m in messages)
        else:
            messages_block = "- (messages fournis dans la mission)"

        user_prompt = f"""
Contexte de la marque :
- Secteur : {context.get("sector", "-")}
- Type : {context.get("type", "-")}
- Réseaux : {", ".join(context.get("social_networks", []) or []) or "-"}
- Objectifs : {", ".join(context.get("business_objectives", []) or []) or "-"}
- Brand voice : {context.get("brand_voice", "-")}

Messages / conversations à traiter :
{messages_block}

Mission d'engagement :
{task_text}

Produis ta réponse en respectant le format de sortie défini dans tes instructions.
"""

        full_prompt = f"{self.system_prompt}\n\n{user_prompt}"
        return self.call_llm(full_prompt)
