"""Nexus Agents — boucle d'entraînement.

Implémentation réelle du pseudo-code `training_loop.py` fourni :
génération → exécution → évaluation → mise à jour de l'état système.

Exemple (depuis python/) :
    from nexus_agents import build_agent, create_client
    from training import run_training_batch

    main = build_agent("main_agent", create_client())
    run_training_batch(main, batch_size=100)
"""

from .curriculum import generate_veille_tasks
from .evaluate import evaluate_veille_response
from .loop import run_training_batch

__all__ = [
    "generate_veille_tasks",
    "evaluate_veille_response",
    "run_training_batch",
]
