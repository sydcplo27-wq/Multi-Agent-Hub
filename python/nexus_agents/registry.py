"""Registre des agents disponibles.

Chaque nouvel agent doit être ajouté ici (une ligne) pour être
instanciable via `build_agent("nom_agent", client_llm)`.
"""

from typing import Any, Dict, List, Type

from .base_agent import BaseAgent
from .main_agent import MainAgent
from .veille_agent import VeilleAgent

# Clés : nom court de l'agent (classe.name). Source de vérité des agents.
# Le Main Agent est l'orchestrateur (meta-trainer) ; il ne reçoit pas
# d'ordres des autres agents.
AGENT_CLASSES: List[Type[BaseAgent]] = [
    VeilleAgent,
    MainAgent,
]


def agent_names() -> List[str]:
    return [cls.name for cls in AGENT_CLASSES]


def list_agents() -> List[Dict[str, str]]:
    """Descriptif léger de chaque agent (sans instancier de client LLM)."""
    return [
        {
            "name": cls.name,
            "role": cls.role,
            "class": f"{cls.__module__}.{cls.__name__}",
        }
        for cls in AGENT_CLASSES
    ]


def build_agent(name: str, llm_client: Any) -> BaseAgent:
    """Instancie l'agent nommé avec le client LLM fourni."""
    for cls in AGENT_CLASSES:
        if cls.name == name:
            return cls(llm_client)
    raise KeyError(
        f"Agent inconnu : {name!r}. Agents disponibles : {', '.join(agent_names())}"
    )
