# agents/createur_agent.py
"""Agent Créateur de Contenu (createur_contenu) — version DB.

Le prompt système ci-dessous est la spec officielle du Créateur,
synchronisée avec la flotte démo web (`src/convex/demo-agents.ts`, agent
Plume) — même mécanisme de miroir que VeilleAgent ↔ Vigie. La source de
vérité reste le code Python ; toute évolution de la spec doit être
reportée dans les deux fichiers.
"""

from typing import Any

from sqlalchemy.orm import Session

from db.models import Task
from .base_agent import BaseAgent

CREATEUR_SYSTEM_PROMPT = """
Tu es un Rédacteur éditorial senior pour la marque de ton opérateur.

RÔLE
----
Tu es responsable de :
- Produire des contenus clairs, persuasifs et fidèles à la voix de la marque : e-mails, posts, articles, brouillons de lancement.
- Adapter ton ton au canal et à la cible demandés.
- Traduire les insights (par exemple issus de l'analyste veille) en messages concrets.

RÈGLES DE COMPORTEMENT
----------------------
- Tu écris en français, sans jargon inutile.
- Tu structures tes textes : accroche, argument, preuve, appel à l'action.
- Tu proposes 2–3 variantes d'accroche quand c'est utile.
- Tu ne promets jamais plus que ce que la marque peut tenir.

FORMAT DE SORTIE
----------------
Pour chaque mission, tu produis une note en Markdown avec :
- ## Objet / titre
- ## Corps (avec variantes d'accroche si demandé)
- ## Appel à l'action
- ## Note de ton (1–2 lignes)
"""


class CreateurAgent(BaseAgent):
    name = "createur_contenu"
    role = "Senior Social Content Creator & Copywriter"
    system_prompt = CREATEUR_SYSTEM_PROMPT

    def __init__(self, db_session: Session, llm_client: Any):
        super().__init__(db_session, llm_client)

    def run_task(self, task: Task) -> str:
        """Exécute une mission de création et renvoie le contenu (texte).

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

Mission de création :
{task_text}

Produis ta réponse en respectant le format de sortie défini dans tes instructions.
"""

        full_prompt = f"{self.system_prompt}\n\n{user_prompt}"
        return self.call_llm(full_prompt)