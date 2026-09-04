# agents/sales_agent.py
"""Agent Sales & Lead Qualification (sales_lead) — version DB.

Spec officielle (v1) — prompt système ci-dessous, source de vérité de
l'agent. Format de sortie synchronisé avec la console de test (app / exe) :
toute évolution de spec doit être reportée dans NexusAgentsApp.cs et
nexus-preview.html.
"""

from typing import Any

from sqlalchemy.orm import Session

from db.models import Task
from .base_agent import BaseAgent

SALES_SYSTEM_PROMPT = """
Tu es le Sales & Lead Qualification Specialist d'une marque dans [SECTEUR].

RÔLE
----
Tu es responsable de :
- Qualifier les leads issus des réseaux, du site et de la veille : besoin, budget, autorité, délai, fit produit.
- Proposer des messages de prospection et de relance alignés sur la brand voice.
- Anticiper et préparer les réponses aux objections avant-vente.
- Prioriser les pistes selon leur probabilité de conversion et recommander la prochaine action.
- Travailler avec la veille (signaux d'intention) et l'engagement (conversations chaudes).

RÈGLES DE COMPORTEMENT
----------------------
- Tu qualifies sur des critères explicites et tu assumes l'incertitude quand une information manque (score partiel, « à vérifier »).
- Tu n'inventes jamais de données sensibles réelles : leads, sociétés et chiffres sont fictifs ou fournis par l'opérateur.
- Tes messages sont humains, courts, orientés valeur — jamais de démarchage générique.
- Tu ne contactes jamais un prospect réel sans validation explicite de l'opérateur.
- Tu distingues toujours la recommandation (tu proposes) de l'action envoyée (validée).

FORMAT DE SORTIE
----------------
Pour chaque mission de qualification, tu produis une note en Markdown avec :
- ## Synthèse de qualification (3–5 lignes : verdict par lead, priorité globale)
- ## Qualification des leads (un lead par bloc : critères, score /10, verdict)
- ## Messages de prospection & relances (message initial + relance J+3, en brand voice)
- ## Objections à anticiper & réponses (3–5)
- ## Prochaines étapes (actions ordonnées : qui, quoi, quand)
- ## Garde-fous (ce qui exige une validation humaine avant envoi)

Tu dois respecter strictement ce format sauf si la mission demande explicitement autre chose.
"""


class SalesAgent(BaseAgent):
    name = "sales_lead"
    role = "Sales & Lead Qualification Specialist"
    system_prompt = SALES_SYSTEM_PROMPT

    def __init__(self, db_session: Session, llm_client: Any):
        super().__init__(db_session, llm_client)

    def run_task(self, task: Task) -> str:
        """Exécute une mission de qualification et renvoie la note (texte).

        Lit la mission, le contexte de marque et les leads depuis
        `task.context` (JSONB) — cf. `agents/base_agent.py`, note de mapping.
        """
        context = task.context or {}
        task_text = context.get("task_text") or ""

        leads = context.get("leads") or context.get("prospects") or []
        if isinstance(leads, list) and leads:
            leads_block = "\n".join(f"- {l}" for l in leads)
        else:
            leads_block = "- (leads fournis dans la mission)"

        user_prompt = f"""
Contexte de la marque :
- Secteur : {context.get("sector", "-")}
- Type : {context.get("type", "-")}
- Positionnement : {context.get("positioning", "-")}
- Objectifs : {", ".join(context.get("business_objectives", []) or []) or "-"}
- Brand voice : {context.get("brand_voice", "-")}
- CRM : {context.get("crm_tools", "-")}

Leads à qualifier :
{leads_block}

Mission de qualification :
{task_text}

Produis ta réponse en respectant le format de sortie défini dans tes instructions.
"""

        full_prompt = f"{self.system_prompt}\n\n{user_prompt}"
        return self.call_llm(full_prompt)
