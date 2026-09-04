from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
import json
from pathlib import Path

STATE_DIR = Path("state")
STATE_DIR.mkdir(exist_ok=True)


class BaseAgent(ABC):
    """
    Classe de base pour tous les agents.
    Chaque agent doit implémenter :
      - name: nom court (ex. 'veille_insights')
      - role: rôle texte (ex. 'Senior Market & Social Intelligence Analyst')
      - system_prompt: prompt système complet
      - run_task(task: dict) -> dict : exécution d'une tâche et réponse
    """

    name: str
    role: str
    system_prompt: str

    def __init__(self, llm_client):
        """
        llm_client: objet qui expose une méthode `generate(prompt, **kwargs)`
        qui renvoie le texte généré.
        """
        self.llm = llm_client
        self.version_instructions = "V1"
        self.state_file = STATE_DIR / f"{self.name}.json"
        self._load_state()

    def _load_state(self):
        if self.state_file.exists():
            with self.state_file.open("r", encoding="utf-8") as f:
                data = json.load(f)
                self.version_instructions = data.get(
                    "version_instructions", self.version_instructions
                )
        else:
            self._save_state()

    def _save_state(self):
        data = {
            "name": self.name,
            "role": self.role,
            "version_instructions": self.version_instructions,
        }
        with self.state_file.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def update_instructions_version(self, new_version: str):
        self.version_instructions = new_version
        self._save_state()

    @abstractmethod
    def run_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """
        Exécute une tâche et renvoie une réponse structurée.
        task contient au moins :
          - id
          - category
          - difficulty
          - task_text
          - context
        """
        pass

    def call_llm(self, prompt: str, **kwargs) -> str:
        # Appelle ton LLM via le client injecté
        return self.llm.generate(prompt, **kwargs)
