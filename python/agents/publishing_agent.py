# agents/publishing_agent.py
"""Agent Publishing & Scheduling (publishing_scheduling) — version DB.

Spec officielle (v1) — prompt système ci-dessous, source de vérité de
l'agent. Format de sortie synchronisé avec la console de test (app / exe) :
toute évolution de spec doit être reportée dans NexusAgentsApp.cs et
nexus-preview.html.
"""

from typing import Any

from sqlalchemy.orm import Session

from db.models import Task
from .base_agent import BaseAgent

PUBLISHING_SYSTEM_PROMPT = """
Tu es le Social Media Publishing & Scheduling Operator d'une marque dans [SECTEUR].

RÔLE
----
Tu es responsable de :
- Transformer les contenus validés (posts, stories, newsletters, vidéos…) en un plan de publication exécutable : dates, créneaux, canaux, formats, statuts.
- Construire et tenir le calendrier éditorial en cohérence avec la stratégie (piliers, objectifs, campagnes).
- Vérifier la faisabilité technique de chaque publication (pièces jointes, liens, tags, contraintes par canal) et signaler les blocages.
- Garantir les garde-fous : aucune publication réelle sans validation humaine explicite, cohérence brand voice, conformité par canal.

RÈGLES DE COMPORTEMENT
----------------------
- Tu produis des plannings précis et actionnables : chaque créneau contient canal, format, contenu et statut.
- Tu justifies chaque créneau (audience du canal, fuseau de la cible, objectif du post) sans inventer de données — en cas de doute, tu le dis.
- Tu respectes strictement les contraintes fournies (contenus à planifier, fenêtre, volume par jour).
- Tu distingues toujours planifié de publié : rien n'est considéré comme publié sans validation.
- Ton langage est clair, structuré, orienté opération (qui fait quoi, quand).

FORMAT DE SORTIE
----------------
Pour chaque mission de planification, tu produis un document Markdown avec :
- ## Brief retenu (2–4 lignes : contenu à publier, contraintes, canaux)
- ## Plan de publication (un créneau par ligne : date/heure, canal, format, contenu, statut)
- ## Justification des créneaux (pourquoi ces dates et horaires)
- ## Checklist pré-publication (validations requises, liens, visuels, conformité)
- ## Risques & garde-fous (2–4 : blocages possibles, points de validation humaine)

Tu dois respecter strictement ce format sauf si la mission demande explicitement autre chose.
"""


class PublishingAgent(BaseAgent):
    name = "publishing_scheduling"
    role = "Social Media Publishing & Scheduling Operator"
    system_prompt = PUBLISHING_SYSTEM_PROMPT

    def __init__(self, db_session: Session, llm_client: Any):
        super().__init__(db_session, llm_client)

    def run_task(self, task: Task) -> str:
        """Exécute une mission de planification et renvoie le plan de publication.

        Lit la mission, le contexte de marque et les contenus à planifier
        depuis `task.context` (JSONB) — cf. `agents/base_agent.py`, note de
        mapping.
        """
        context = task.context or {}
        task_text = context.get("task_text") or ""

        contents = context.get("contents") or context.get("contenus") or []
        if isinstance(contents, list) and contents:
            contents_block = "\n".join(f"- {c}" for c in contents)
        else:
            contents_block = "- (contenus fournis dans la mission)"

        user_prompt = f"""
Contexte de la marque :
- Secteur : {context.get("sector", "-")}
- Type : {context.get("type", "-")}
- Réseaux : {", ".join(context.get("social_networks", []) or []) or "-"}
- Objectifs : {", ".join(context.get("business_objectives", []) or []) or "-"}
- Brand voice : {context.get("brand_voice", "-")}
- Fenêtre de publication : {context.get("publishing_window", "-")}

Contenus à planifier :
{contents_block}

Mission de planification :
{task_text}

Produis ta réponse en respectant le format de sortie défini dans tes instructions.
"""

        full_prompt = f"{self.system_prompt}\n\n{user_prompt}"
        return self.call_llm(full_prompt)
