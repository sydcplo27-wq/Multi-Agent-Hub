"""Clients LLM injectables dans les agents.

Chaque client expose au minimum :
    generate(prompt: str, **kwargs) -> str

Les agents construisent leur `full_prompt` (system_prompt + tâche) puis
l'envoient tel quel via `call_llm`.
"""

from __future__ import annotations

import os
import sys
from typing import Any, Dict, Optional


class LLMClientError(RuntimeError):
    """Erreur levée quand aucun client LLM réel n'est disponible."""


class OpenAILLMClient:
    """Client OpenAI compatible, paresseux (import + validation à l'appel)."""

    def __init__(
        self,
        model: str = "gpt-4o-mini",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        temperature: float = 0.4,
        max_tokens: int = 1500,
    ) -> None:
        self.model = model
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        self.base_url = base_url or os.environ.get("OPENAI_BASE_URL")
        self.temperature = temperature
        self.max_tokens = max_tokens

    def generate(self, prompt: str, **kwargs: Any) -> str:
        if not self.api_key:
            raise LLMClientError(
                "OPENAI_API_KEY manquante : définissez-la dans l'environnement "
                "ou utilisez le MockLLMClient (NEXUS_LLM=mock)."
            )
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover - dépend de l'environnement
            raise LLMClientError(
                "Le paquet `openai` n'est pas installé. "
                "Lancez : pip install -r requirements.txt"
            ) from exc

        client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        completion = client.chat.completions.create(
            model=kwargs.pop("model", self.model),
            messages=[{"role": "user", "content": prompt}],
            temperature=kwargs.pop("temperature", self.temperature),
            max_tokens=kwargs.pop("max_tokens", self.max_tokens),
            **kwargs,
        )
        content = completion.choices[0].message.content
        if content is None:
            raise LLMClientError("L'API a renvoyé une réponse vide.")
        return content


class MockLLMClient:
    """Client hors-ligne : renvoie un rapport de veille factice mais structuré.

    Utile pour développer et tester les agents sans clé API
    (mode démo, identique à l'esprit de la démo web Nexus).
    """

    model: str = "mock"

    def __init__(self) -> None:
        print(
            "MockLLMClient actif (aucune clé API trouvée). "
            "Les réponses sont simulées.",
            file=sys.stderr,
        )

    def generate(self, prompt: str, **kwargs: Any) -> str:
        # La sortie respecte le format attendu par VeilleAgent pour rester
        # exploitable par la chaîne (parser, tests, UI).
        return (
            "## Synthèse exécutive\n"
            "Le marché montre une attention croissante pour des formats courts, "
            "authentiques et orientés preuve. Quelques signaux faibles se "
            "confirment sur les communautés les plus engagées.\n\n"
            "## Tendances de fond\n"
            "- **Contenus proof-first** : les audiences privilégient les preuves "
            "concrètes aux promesses. Implication : mettre les résultats clients "
            "en tête de chaque message.\n"
            "- **Conversations communautaires** : les échanges gagnent en "
            "spécificité, les questions récurrentes se précisent.\n\n"
            "## Signaux faibles émergents\n"
            "- Une demande répétée de transparence sur les prix et les délais.\n"
            "- Un intérêt croissant pour des formats « coulisses » (process, "
            "équipe, méthode).\n\n"
            "## Conversations & douleurs clients récurrentes\n"
            "- « Difficile de comparer les offres » (verbatim anonymisé).\n"
            "- « J'aimerais un retour d'expérience concret avant de tester. »\n\n"
            "## Opportunités de contenu\n"
            "1. Série de posts « 3 preuves clients, 1 chiffre ».\n"
            "2. FAQ publique sur les objections les plus fréquentes.\n"
            "3. Étude de cas courte en format carrousel.\n\n"
            "## Opportunités commerciales\n"
            "- Cibler les comptes qui posent des questions comparatives.\n"
            "- Proposer une démo aux leads qui demandent des retours d'expérience.\n\n"
            "## Sources & liens\n"
            "- (Mode mock : sources à alimenter via le client LLM réel.)"
        )


def create_client(use_mock: Optional[bool] = None) -> Any:
    """Fabrique le client par défaut.

    - `NEXUS_LLM=mock` (ou absence de clé) -> MockLLMClient
    - sinon -> OpenAILLMClient
    """
    env_mock = os.environ.get("NEXUS_LLM", "").lower() == "mock"
    if use_mock is None:
        use_mock = env_mock or not os.environ.get("OPENAI_API_KEY")
    if use_mock:
        return MockLLMClient()
    return OpenAILLMClient()
