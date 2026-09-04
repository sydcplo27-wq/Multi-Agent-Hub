# Nexus Agents (Python)

Prérequis : **Python 3.10+**.

Source de vérité du développement des agents : **un agent = un prompt système**.

Chaque agent est une classe Python qui hérite de `BaseAgent` et définit :

- `name` — identifiant court (ex. `veille_insights`) ;
- `role` — rôle affiché (ex. *Senior Market & Social Intelligence Analyst*) ;
- `system_prompt` — le prompt système complet de l'agent ;
- `run_task(task) -> dict` — exécution d'une tâche (`task_text` + `context`)
  via le client LLM injecté, qui renvoie `{"task_id", "response_text", "metadata"}`.

## Structure

```
python/
├── main.py                     # CLI (list / run / train)
├── requirements.txt
├── nexus_agents/               # TRACK JSON (state/) — développement hors DB
│   ├── base_agent.py           # classe abstraite (persistance state/, version des instructions)
│   ├── llm_client.py           # OpenAILLMClient + MockLLMClient + create_client()
│   ├── registry.py             # registre des agents disponibles
│   ├── veille_agent.py         # AGENT 1 — veille_insights (veille marché & social)
│   ├── main_agent.py           # AGENT 2 — main_agent (Meta-Trainer & Orchestrateur)
│   └── __init__.py
├── agents/                     # TRACK DB — agents adossés à SQLAlchemy
│   ├── base_agent.py           # BaseAgent abstrait (session DB injectée : tâches, réponses, évaluations, métriques, événements)
│   ├── veille_agent.py         # veille_insights (miroir DB du prompt système)
│   ├── strategie_agent.py      # strategie_marketing (spec officielle)
│   ├── createur_agent.py       # createur_contenu (spec officielle — miroir de Plume)
│   ├── publishing_agent.py     # publishing_scheduling (spec officielle)
│   ├── engagement_agent.py     # engagement_support (spec officielle)
│   ├── sales_agent.py          # sales_lead (spec officielle)
│   ├── analytics_agent.py      # analytics_optimization (spec officielle)
│   ├── main_agent.py           # main_agent orchestrateur (commandes structurées REGISTER_AGENT / GENERATE_TASKS / …)
│   └── __init__.py
├── db/
│   └── models.py               # modèles SQLAlchemy (miroir ORM de la migration SQL)
├── migrations/
│   └── 001_multi_agent_schema.sql  # schéma PostgreSQL complet (tables + CHECK + index)
├── scripts/
│   └── init_agents.py          # init base de test : 7 agents, profil, tâches simulées, événements
├── training/
│   ├── curriculum.py           # génération déterministe de tâches (5 catégories × 3 difficultés)
│   ├── evaluate.py             # évaluateur heuristique 0-10 (sections + qualité du texte)
│   ├── loop.py                 # run_training_batch : registre → génère → exécute → évalue → état
│   └── __init__.py
└── examples/
```

## Utilisation

```bash
pip install -r requirements.txt

python main.py list
python main.py run --agent veille_insights \
    --task "Identifier les 3 tendances à exploiter ce mois-ci" \
    --sector "cosmétique" --networks instagram,tiktok \
    --objectives "leads,image"

# Orchestrateur (Meta-Trainer) : initialise state/system_state.json puis
# traite la commande de haut niveau (stub tant que la boucle de génération
# n'est pas implémentée).
python main.py run --agent main_agent \
    --task "GENERATE_TASKS:veille_insights:500"

# Boucle d'entraînement complète (sans clé API, le mode mock est automatique) :
python main.py train --batch 100
# Cibler une catégorie / difficulté, ou forcer le mode hors-ligne :
python main.py train --batch 20 --category cas_complexes --difficulty hard --mock
```

## Boucle d'entraînement

`python main.py train` exécute la boucle décrite dans le pseudo-code
`training_loop.py` : enregistrement de l'agent dans l'état → génération d'un
batch (curriculum déterministe, 5 catégories × 3 difficultés) → exécution par
l'agent (`run_task`) → évaluation heuristique → mise à jour de
`state/system_state.json` + événements de performance et suggestions
(durcissement si ≥ 8, renforcement si ≤ 6).

Quand un nouvel agent spécialisé est ajouté :

1. Instancie-le sur `MainAgent` (ex. `self.strategie_agent = StrategieAgent(...)`).
2. Ajoute sa ligne dans `training/loop.py` → `SPECIALIST_ATTRS`.
3. Implémente sa génération de tâches et son évaluateur dans `training/`.

L'évaluateur est volontairement heuristique (présence des sections Markdown,
longueur, marqueurs de contenu non rédigé) pour être hors-ligne et gratuit ;
il peut être remplacé par un évaluateur LLM sans changer la signature.

Sans clé API (`OPENAI_API_KEY` absente), le framework utilise automatiquement
`MockLLMClient` : les agents répondent avec une sortie simulée mais structurée,
pour développer et tester le pipeline hors-ligne. Forcez le mode mock avec
`--mock`, ou la variable d'environnement `NEXUS_LLM=mock`.

L'état de chaque agent (version des instructions) est persisté dans
`python/state/<name>.json` (créé au premier import, dossier `state/` au niveau
du répertoire d'exécution).

## Ajouter un nouvel agent

1. Crée `nexus_agents/<nom>_agent.py` avec une classe héritant de `BaseAgent`
   (prompt système + `run_task`), comme `veille_agent.py`.
2. Enregistre la classe dans `nexus_agents/registry.py` (une ligne).
3. Teste : `python main.py run --agent <name> --task "..."`.

## Track base de données (SQLAlchemy + PostgreSQL)

À côté de la track JSON (`state/`), les agents existent en version DB
(`agents/`) adossée aux modèles de `db/models.py` — miroir ORM de la
migration `migrations/001_multi_agent_schema.sql` (tables `agents`, `tasks`,
`responses`, `evaluations`, `system_state`, `agent_metrics`, `events`).
Chaque `BaseAgent` reçoit une session injectée : `create_task`, `save_response`,
`save_evaluation`, `increment_metrics`, `add_event`, `update_instructions_version`
committent chacun une transaction courte.

### Initialiser une base de test

Prérequis : PostgreSQL 13+ et `pip install -r requirements.txt`.

```bash
cd python

# URL par défaut : postgresql+psycopg://localhost/nexus (ou variable DATABASE_URL)
python -m scripts.init_agents

# Repartir de zéro (drop_all + recréation) :
python -m scripts.init_agents --reset
# Personnaliser l'URL / le nombre de tâches de test :
DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/nexus \
    python -m scripts.init_agents --tasks 10
```

Le script : enregistre les **7 agents** spécialisés (`veille_insights`,
`strategie_marketing`, `createur_contenu`, `publishing_scheduling`,
`engagement_support`, `sales_lead`, `analytics_optimization`) avec leur ligne
`agent_metrics` (`tasks_target = 11 000`) — veille avec son vrai prompt, les
autres avec un rôle placeholder en attendant leur spec — écrit un
`brand_profile` de test dans `system_state`, génère puis **simule** 10 tâches
pour `veille_insights` (réponses dummy, évaluations heuristiques, métriques
incrémentées) et journalise des événements (`milestone_reached`,
`performance_high`/`low`, `instructions_updated` via le vrai pipeline, …).
Aucun LLM n'est appelé. Un second lancement sans `--reset` ne fait rien
(external_ref déterministes) : utilisez `--reset` pour réinitialiser.

Note : `create_all` recrée les tables, CHECK et index des modèles, mais pas
les triggers `updated_at` de la migration SQL — en production, appliquez la
migration (`migrations/001_multi_agent_schema.sql`) puis utilisez les modèles
comme simple ORM.

## API dashboard (`api/`)

Expose les données de la base (track DB) en JSON, via FastAPI. Les requêtes
sont des fonctions pures `*_payload(session)` (framework-agnostiques) ; les
routes ne font que les appeler.

```bash
cd python
pip install -r requirements.txt
uvicorn api.app:app --reload --port 8000
```

| Endpoint | Description |
| --- | --- |
| `GET /api/system_state` | `brand_profile`, `training_started_at`, `last_updated_at` |
| `GET /api/agents/metrics` | Métriques par agent : `tasks_generated`/`tasks_target`, `overall_avg_score`, `metrics_by_category`, `metrics_by_difficulty`, `top_strengths`, `top_weaknesses`, `last_task_at` |
| `GET /api/events?limit=100` | Les 100 derniers événements (max), avec `agent_name` (null = système), `event_type`, `details_text`, `timestamp` |
| `GET /api/agents/{agent_name}/metrics_by_category` | Progression par catégorie : catégorie, nombre de tâches, score moyen (404 si agent inconnu) |

```bash
curl http://localhost:8000/api/system_state
curl http://localhost:8000/api/agents/metrics
curl "http://localhost:8000/api/events?limit=20"
curl http://localhost:8000/api/agents/veille_insights/metrics_by_category
```

Documentation interactive : `http://localhost:8000/docs` (OpenAPI).

Notes :
- `last_task_at` n'est pas une colonne d'`agent_metrics` : il est dérivé de
  la table `tasks` (dernier `completed_at`, sinon `created_at`).
- `details_text` est la clé `message` du JSONB `details` (sinon JSON compact).
- L'URL de la base se lit dans `DATABASE_URL` ; le CORS est ouvert en dev
  (à restreindre en production).

### Endpoints d'exécution des agents (live)

| Endpoint | Description |
| --- | --- |
| `POST /api/agents/main/run` | Exécute une commande / demande libre via le Main Agent (`{task_text, context?}`) |
| `POST /api/agents/veille/run` | Mission de veille (`{task_text, context?, category?, difficulty?}`) |
| `POST /api/agents/strategie/run` | Mission de stratégie (même payload) |
| `POST /api/agents/publishing/run` | Mission de planification / publication (même payload) |
| `POST /api/agents/engagement/run` | Mission d'engagement / support (même payload) |
| `POST /api/agents/sales/run` | Mission de qualification de leads (même payload) |
| `POST /api/agents/analytics/run` | Mission d'analyse / optimisation (même payload) |

Chaque appel persiste la `Task` + la `Response` en base. Voir
**`README_AGENTS.md`** pour l'initialisation minimale, le test de bout en
bout et l'usage en Python direct.

## Synchronisation avec la démo web (Nexus, Convex/TS)

Les prompts des agents « développés » ici sont synchronisés dans la démo web :

| Agent Python | Agent démo web | Statut |
| --- | --- | --- |
| `veille_insights` | **Vigie** (Veille & surveillance) | ✅ synchronisé (`src/convex/demo-agents.ts`) |
| `main_agent` | **Agent principal** (chat web) | 🧭 non stocké comme agent de la flotte — c'est l'orchestrateur ; la persona d'orchestration du chat web reste définie dans `src/convex/chat.ts` |
| *(à venir)* | **Orion** (Recherche & analyse) | ⏳ prompt provisoire en attendant la spec |
| `createur_contenu` | **Plume** (Rédaction & contenus) | ✅ synchronisé (`src/convex/demo-agents.ts`) |

La source de vérité reste le code Python ; `demo-agents.ts` porte les mêmes
prompts pour que l'Agent principal de la démo puisse les connaître et les
exploiter (champ `systemPrompt` de la table `agents`, visible via le bouton
« Importer la flotte de démo »).
