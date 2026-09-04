"""CLI Nexus Agents.

Usage :
    python main.py list
    python main.py run --agent veille_insights --task "..." [--sector "cosmétique"]
        [--context-contexte.json]
    python main.py train --agent veille_insights --batch 100 [--category cas_simple]
        [--difficulty medium] [--mock]

Exemples :
    python main.py list
    python main.py run --agent veille_insights ^
        --task "Identifier les 3 tendances à exploiter ce mois-ci" ^
        --sector "cosmétique" --networks instagram,tiktok
    python main.py train --batch 20 --mock   # démo hors-ligne rapide
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from typing import Any, Dict, List

from nexus_agents import agent_names, build_agent, create_client, list_agents
from training import run_training_batch


def build_context(args: argparse.Namespace) -> Dict[str, Any]:
    context: Dict[str, Any] = {
        "sector": args.sector,
        "type": args.type,
        "social_networks": [n.strip() for n in (args.networks or "").split(",") if n.strip()],
        "business_objectives": [
            o.strip() for o in (args.objectives or "").split(",") if o.strip()
        ],
        "brand_voice": args.brand_voice,
    }
    if args.context_file:
        with open(args.context_file, "r", encoding="utf-8") as f:
            file_context = json.load(f)
        # Le fichier complète/écrase les champs positionnels ci-dessus.
        context.update({k: v for k, v in file_context.items() if v not in (None, "", [])})
    return context


def cmd_list(_: argparse.Namespace) -> int:
    print("Agents disponibles :")
    for info in list_agents():
        print(f"- {info['name']} : {info['role']}  ({info['class']})")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    if args.agent not in agent_names():
        print(
            f"Agent inconnu : {args.agent!r}. "
            f"Agents disponibles : {', '.join(agent_names())}",
            file=sys.stderr,
        )
        return 2

    task: Dict[str, Any] = {
        "id": args.task_id or str(uuid.uuid4()),
        "category": args.category or "veille",
        "difficulty": args.difficulty or "medium",
        "task_text": args.task,
        "context": build_context(args),
    }

    agent = build_agent(args.agent, create_client(use_mock=args.mock))
    print(f"# {agent.role} — exécution de la tâche {task['id']}\n")
    result = agent.run_task(task)
    print(result["response_text"])
    print("\n---")
    print(json.dumps(result["metadata"], ensure_ascii=False))
    return 0


def cmd_train(args: argparse.Namespace) -> int:
    """Lance un batch d'entraînement piloté par le MainAgent."""
    client = create_client(use_mock=args.mock)
    main_agent = build_agent("main_agent", client)
    summary = run_training_batch(
        main_agent,
        agent_name=args.agent,
        batch_size=args.batch,
        category=args.category,
        difficulty=args.difficulty,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="main.py", description="Nexus Agents — exécute un agent sur une tâche."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="Liste les agents disponibles.")

    train_p = sub.add_parser("train", help="Boucle d'entraînement d'un agent spécialisé.")
    train_p.add_argument(
        "--agent",
        default="veille_insights",
        help="Agent à entraîner (défaut : veille_insights)",
    )
    train_p.add_argument(
        "--batch", type=int, default=100, help="Nombre de tâches du batch (défaut : 100)"
    )
    train_p.add_argument(
        "--category",
        default=None,
        help="Catégorie unique (sinon distribution sur le curriculum)",
    )
    train_p.add_argument(
        "--difficulty",
        default=None,
        help="Difficulté unique : easy/medium/hard (sinon distribution)",
    )
    train_p.add_argument(
        "--mock", action="store_true", help="Force le client LLM simulé (hors-ligne)"
    )

    run_p = sub.add_parser("run", help="Exécute un agent sur une tâche.")
    run_p.add_argument("--agent", required=True, help="Nom de l'agent (ex. veille_insights)")
    run_p.add_argument("--task", required=True, help="Texte de la tâche à exécuter")
    run_p.add_argument("--task-id", default=None, help="Identifiant de tâche (défaut : uuid)")
    run_p.add_argument("--category", default="veille", help="Catégorie de la tâche")
    run_p.add_argument("--difficulty", default="medium", help="Difficulté (easy/medium/hard)")
    run_p.add_argument("--sector", default=None, help="Secteur de la marque")
    run_p.add_argument("--type", dest="type", default=None, help="Type de marque")
    run_p.add_argument("--networks", default=None, help="Réseaux (ex. instagram,tiktok)")
    run_p.add_argument("--objectives", default=None, help="Objectifs métier (ex. leads,image)")
    run_p.add_argument("--brand-voice", default=None, help="Brand voice (ex. chaleureuse)")
    run_p.add_argument(
        "--context-file",
        default=None,
        help="Fichier JSON de contexte (champs : sector, type, social_networks, ...)",
    )
    run_p.add_argument(
        "--mock", action="store_true", help="Force le client LLM simulé (hors-ligne)"
    )

    args = parser.parse_args(argv)
    if args.command == "list":
        return cmd_list(args)
    if args.command == "run":
        return cmd_run(args)
    if args.command == "train":
        return cmd_train(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
