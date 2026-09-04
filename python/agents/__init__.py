"""Agents DB (SQLAlchemy) — classes importables depuis `agents`."""

from .analytics_agent import ANALYTICS_SYSTEM_PROMPT, AnalyticsAgent
from .base_agent import BaseAgent, DIFFICULTIES
from .createur_agent import CREATEUR_SYSTEM_PROMPT, CreateurAgent
from .engagement_agent import ENGAGEMENT_SYSTEM_PROMPT, EngagementAgent
from .main_agent import MAIN_SYSTEM_PROMPT, SPECIALIST_CLASSES, MainAgent
from .publishing_agent import PUBLISHING_SYSTEM_PROMPT, PublishingAgent
from .sales_agent import SALES_SYSTEM_PROMPT, SalesAgent
from .strategie_agent import STRATEGIE_SYSTEM_PROMPT, StrategieAgent
from .veille_agent import VEILLE_SYSTEM_PROMPT, VeilleAgent

__all__ = [
    "ANALYTICS_SYSTEM_PROMPT",
    "AnalyticsAgent",
    "BaseAgent",
    "CREATEUR_SYSTEM_PROMPT",
    "CreateurAgent",
    "DIFFICULTIES",
    "ENGAGEMENT_SYSTEM_PROMPT",
    "EngagementAgent",
    "MAIN_SYSTEM_PROMPT",
    "MainAgent",
    "PUBLISHING_SYSTEM_PROMPT",
    "PublishingAgent",
    "SALES_SYSTEM_PROMPT",
    "SalesAgent",
    "SPECIALIST_CLASSES",
    "STRATEGIE_SYSTEM_PROMPT",
    "StrategieAgent",
    "VEILLE_SYSTEM_PROMPT",
    "VeilleAgent",
]