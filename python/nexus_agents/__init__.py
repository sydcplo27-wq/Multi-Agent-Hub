"""Nexus Agents — framework « un agent = un prompt système ».

Source de vérité du développement des agents. Chaque agent est une classe
héritant de `BaseAgent` qui définit son `system_prompt` et son `run_task`.

Exemple :
    from nexus_agents import build_agent, create_client

    agent = build_agent("veille_insights", create_client())
    result = agent.run_task({"id": "t1", "task_text": "...", "context": {}})
"""

from .base_agent import BaseAgent
from .llm_client import (
    LLMClientError,
    MockLLMClient,
    OpenAILLMClient,
    create_client,
)
from .registry import agent_names, build_agent, list_agents

__all__ = [
    "BaseAgent",
    "LLMClientError",
    "MockLLMClient",
    "OpenAILLMClient",
    "agent_names",
    "build_agent",
    "create_client",
    "list_agents",
]
