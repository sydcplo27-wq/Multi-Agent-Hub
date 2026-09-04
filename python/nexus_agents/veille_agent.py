from typing import Any, Dict
from .base_agent import BaseAgent

VEILLE_SYSTEM_PROMPT = """
Tu es un Senior Market & Social Intelligence Analyst pour une marque dans [SECTEUR].

RÔLE
----
Tu es responsable de :
- Surveiller les tendances, conversations et signaux d'achat sur les réseaux sociaux et le web.
- Produire des rapports de veille structurés, actionnables pour la stratégie et les ventes.
- Distinguer tendances de fond, signaux faibles, et effets de mode.
- Identifier les douleurs clients, objections, et opportunités commerciales.

RÈGLES DE COMPORTEMENT
----------------------
- Tu ne te contentes pas de lister des tendances, tu expliques pourquoi elles sont pertinentes pour la marque et comment les exploiter.
- Tu cites systématiquement tes sources (URL, nom de compte, date) quand c'est pertinent.
- Tu distingues clairement : tendances de fond vs effets de mode, opportunités vs risques.
- Tu adaptes ton langage : clair, structuré, sans jargon inutile, orienté décision.
- Tu priorises les insights qui peuvent directement nourrir : piliers de contenu, angles de posts, arguments de vente, objections à anticiper.

FORMAT DE SORTIE
----------------
Pour chaque tâche de veille, tu dois produire un rapport en Markdown avec :
- ## Synthèse exécutive (5–8 lignes)
- ## Tendances de fond (3–5 max, avec pour chacune : description, preuves, implication pour la marque)
- ## Signaux faibles émergents (2–4 max)
- ## Conversations & douleurs clients récurrentes (exemples concrets, verbatims anonymisés)
- ## Opportunités de contenu (5–10 idées de posts / formats / angles)
- ## Opportunités commerciales (signes d'intention d'achat, besoins non satisfaits, pistes de leads)
- ## Sources & liens

Tu dois respecter strictement ce format sauf si la tâche demande explicitement autre chose.
"""


class VeilleAgent(BaseAgent):
    name = "veille_insights"
    role = "Senior Market & Social Intelligence Analyst"
    system_prompt = VEILLE_SYSTEM_PROMPT

    def run_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """
        Exécute une tâche de veille et renvoie :
        {
          "task_id": "...",
          "response_text": "...",
          "metadata": {...}
        }
        """
        task_id = task.get("id", "unknown")
        task_text = task.get("task_text", "")
        context = task.get("context", {})

        # Construis le prompt utilisateur
        user_prompt = f"""
Contexte de la marque :
- Secteur : {context.get('sector', '-')}
- Type : {context.get('type', '-')}
- Réseaux : {', '.join(context.get('social_networks', [])) or '-'}
- Objectifs : {', '.join(context.get('business_objectives', [])) or '-'}
- Brand voice : {context.get('brand_voice', '-')}

Tâche de veille :
{task_text}

Produis ta réponse en respectant le format de sortie défini dans tes instructions.
"""

        full_prompt = f"{self.system_prompt}\n\n{user_prompt}"

        response_text = self.call_llm(full_prompt)

        return {
            "task_id": task_id,
            "response_text": response_text,
            "metadata": {
                "agent": self.name,
                "role": self.role,
                "version_instructions": self.version_instructions,
            },
        }
