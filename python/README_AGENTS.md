# Nexus Agents — Utilisation en direct (les 7 agents)

Ce document décrit comment **utiliser immédiatement** les 7 agents du système
sur la track DB (SQLAlchemy) :

| Agent | Classe | Table `agents` |
| --- | --- | --- |
| Main Agent (Meta-Trainer & Orchestrateur) | `agents/main_agent.py` → `MainAgent` | `main_agent` |
| Veille & Insights | `agents/veille_agent.py` → `VeilleAgent` | `veille_insights` |
| Stratège Marketing & Social | `agents/strategie_agent.py` → `StrategieAgent` | `strategie_marketing` |
| Créateur de Contenu | `agents/createur_agent.py` → `CreateurAgent` | `createur_contenu` |
| Publishing & Scheduling | `agents/publishing_agent.py` → `PublishingAgent` | `publishing_scheduling` |
| Engagement & Support | `agents/engagement_agent.py` → `EngagementAgent` | `engagement_support` |
| Sales / Lead Qualification | `agents/sales_agent.py` → `SalesAgent` | `sales_lead` |
| Analytics & Optimisation | `agents/analytics_agent.py` → `AnalyticsAgent` | `analytics_optimization` |

`init_minimal` enregistre les 3 premiers (main, veille, strategie) ; les agents
suivants (Créateur, Publishing, Engagement, Sales, Analytics) rejoignent la
flotte automatiquement à leur première exécution (auto-enregistrement de
`BaseAgent`).

## Prérequis & installation

```bash
cd python
pip install -r requirements.txt        # sqlalchemy, psycopg, openai, fastapi, uvicorn
# PostgreSQL 13+ accessible ; URL par défaut : postgresql+psycopg://localhost/nexus
# (surchargeable via la variable d'environnement DATABASE_URL)
```

LLM : le client partagé (`nexus_agents/llm_client.py`) utilise
`OPENAI_API_KEY` (modèle `gpt-4o-mini`) ; sans clé — ou avec
`NEXUS_LLM=mock` — il bascule sur un client mock hors-ligne, la chaîne
complète reste testable.

## 1. Initialisation minimale

```bash
python -m scripts.init_minimal
python -m scripts.init_minimal --url postgresql+psycopg://user:pass@host:5432/nexus
```

Crée (si absents) : les 3 agents avec leur rôle + prompt système réels,
leurs lignes `agent_metrics` (`tasks_target = 11 000`), et la ligne unique
`system_state` (id = 1) avec un `brand_profile` de test — SaaS B2B,
LinkedIn + X, objectifs notoriété + leads, voice « pro & friendly ».
Idempotent : relançable sans écraser les données existantes (sauf le
`brand_profile`, réécrit à chaque lancement).

## 2. Test de bout en bout

```bash
python -m scripts.test_live_agents
```

Enchaîne : mise à jour du `brand_profile` via `MainAgent.update_brand_profile`
→ 3 missions de veille + 2 missions de stratégie créées et **exécutées**
(`run_task`, LLM réel ou mock) → réponses sauvegardées (`responses`) →
évaluations (veille : évaluateur heuristique du curriculum ; stratégie :
score fictif déterministe) → métriques incrémentées (`agent_metrics`) →
résumé affiché (tâches, scores moyens, événements).

## 3. Utiliser les agents en direct

### Option A — Endpoints HTTP (FastAPI)

```bash
uvicorn api.app:app --reload --port 8000
```

| Endpoint | Body | Exemple |
| --- | --- | --- |
| `POST /api/agents/main/run` | `{ "task_text": "..." }` | `{ "task_text": "STATUS:all" }` ou une demande libre interprétée par le LLM |
| `POST /api/agents/veille/run` | `{ "task_text": "...", "context": {...} }` | voir ci-dessous |
| `POST /api/agents/strategie/run` | `{ "task_text": "...", "context": {...} }` | voir ci-dessous |
| `POST /api/agents/publishing/run` | `{ "task_text": "...", "context": {...} }` | voir ci-dessous |
| `POST /api/agents/engagement/run` | `{ "task_text": "...", "context": {...} }` | voir ci-dessous |
| `POST /api/agents/sales/run` | `{ "task_text": "...", "context": {...} }` | voir ci-dessous |
| `POST /api/agents/analytics/run` | `{ "task_text": "...", "context": {...} }` | voir ci-dessous |

Champ optionnel commun : `"category"`, `"difficulty"` (`easy`/`medium`/`hard`,
défaut `medium`). Chaque appel crée une `Task` en base, exécute l'agent,
sauvegarde la `Response` et renvoie :

```json
{
  "agent": "veille",
  "agent_name": "veille_insights",
  "task_id": 12,
  "response_id": 15,
  "status": "completed",
  "category": "cas_simple",
  "difficulty": "medium",
  "response_text": "## Synthèse exécutive\n..."
}
```

```bash
curl -X POST http://localhost:8000/api/agents/veille/run \
  -H "Content-Type: application/json" \
  -d '{
    "task_text": "Identifie 3 tendances LinkedIn exploitables ce mois-ci.",
    "context": {"sector": "SaaS B2B", "social_networks": ["LinkedIn", "X"]}
  }'

curl -X POST http://localhost:8000/api/agents/strategie/run \
  -H "Content-Type: application/json" \
  -d '{
    "task_text": "Propose la stratégie de contenu LinkedIn du mois.",
    "context": {"sector": "SaaS B2B", "business_objectives": ["notoriété", "leads"]}
  }'

curl -X POST http://localhost:8000/api/agents/publishing/run \
  -H "Content-Type: application/json" \
  -d '{
    "task_text": "Planifie ces 5 posts LinkedIn sur 2 semaines.",
    "context": {
      "sector": "SaaS B2B",
      "social_networks": ["LinkedIn", "X"],
      "publishing_window": "les 2 prochaines semaines",
      "contents": ["Post 1 : lancement fonctionnalité reporting", "Post 2 : cas client", "Post 3 : tips productivité", "Post 4 : annonce webinar", "Post 5 : contenu UGC"]
    }
  }'

curl -X POST http://localhost:8000/api/agents/sales/run \
  -H "Content-Type: application/json" \
  -d '{
    "task_text": "Qualifie ces 3 leads LinkedIn et propose les prochaines étapes.",
    "context": {
      "sector": "SaaS B2B",
      "business_objectives": ["notoriété", "leads"],
      "leads": ["Lead A — VP Sales, éditeur SaaS, 120 employés, a commenté notre post reporting", "Lead B — consultant indépendant, besoin ponctuel", "Lead C — CTO, entreprise 800 employés, essai en cours"]
    }
  }'

curl -X POST http://localhost:8000/api/agents/main/run \
  -H "Content-Type: application/json" \
  -d '{"task_text": "STATUS:veille_insights"}'
```

En cas d'échec d'exécution, la tâche passe en `failed` (message d'erreur dans
`context.error`) et l'API répond `500` avec le détail.

### Option B — Fonctions Python directes

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from agents.strategie_agent import StrategieAgent
from agents.veille_agent import VeilleAgent
from nexus_agents.llm_client import create_client

engine = create_engine("postgresql+psycopg://localhost/nexus")
session = sessionmaker(bind=engine)()

veille = VeilleAgent(session, create_client())

# 1. Créer la tâche en base (pending)
task = veille.create_task(
    category="cas_simple",
    difficulty="medium",
    task_text="Identifie 3 tendances LinkedIn exploitables ce mois-ci.",
    context={"sector": "SaaS B2B", "social_networks": ["LinkedIn", "X"]},
)

# 2. Exécuter (appel LLM, ou mock sans clé)
text = veille.run_task(task)

# 3. Sauvegarder la réponse et clore la tâche
response = veille.save_response(task, text, metadata={"model": "gpt-4o-mini"})
veille.mark_task_executed(task)
print(response.id, task.status, text)
```

Idem avec `StrategieAgent(session, client)` / `MainAgent(session, client)`
(ce dernier accepte des commandes structurées : `REGISTER_AGENT:<nom>`,
`GENERATE_TASKS:veille_insights:<n>`, `EVALUATE:<nom>`,
`UPDATE_INSTRUCTIONS:<nom>:<version>`, `STATUS:<nom|all>`, `EVENT:...`).

## 4. Où sont les prompts système

| Agent | Fichier source (source de vérité) |
| --- | --- |
| Veille | `agents/veille_agent.py` → `VEILLE_SYSTEM_PROMPT` — spec officielle |
| Stratège | `agents/strategie_agent.py` → `STRATEGIE_SYSTEM_PROMPT` — spec officielle (v1) |
| Créateur | `agents/createur_agent.py` → `CREATEUR_SYSTEM_PROMPT` — spec officielle, synchronisée avec la flotte démo web (Plume) |
| Publishing | `agents/publishing_agent.py` → `PUBLISHING_SYSTEM_PROMPT` — spec officielle (v1) |
| Engagement | `agents/engagement_agent.py` → `ENGAGEMENT_SYSTEM_PROMPT` — spec officielle (v1) |
| Sales | `agents/sales_agent.py` → `SALES_SYSTEM_PROMPT` — spec officielle (v1) |
| Analytics | `agents/analytics_agent.py` → `ANALYTICS_SYSTEM_PROMPT` — spec officielle (v1) |
| Main Agent | `agents/main_agent.py` → `MAIN_SYSTEM_PROMPT` |

La version « JSON » légère (`nexus_agents/`) porte les mêmes prompts pour le
développement hors DB ; la démo web (Convex/TS) en garde des miroirs dans
`src/convex/demo-agents.ts` (Vigie = veille, Plume = créateur).

## 5. Schéma de base de données

Tables `agents`, `tasks`, `responses`, `evaluations`, `system_state`,
`agent_metrics`, `events` : migration SQL dans
`migrations/001_multi_agent_schema.sql`, miroir ORM dans `db/models.py`.
`Base.metadata.create_all()` (utilisé par les scripts) crée tables, CHECK et
index — en production, appliquez d'abord la migration (triggers `updated_at`).

## 6. Notes & limites

- **Les 7 specs sont officielles (v1)** : Veille, Stratège, Créateur,
  Publishing, Engagement, Sales, Analytics — chacune est un prompt système
  unique, source de vérité de l'agent. Toute évolution se fait en modifiant
  la constante `*_SYSTEM_PROMPT` du fichier concerné, puis en synchronisant
  la console de test (`NexusAgentsApp.cs`, `nexus-preview.html`) si le
  format de sortie change.
- Évaluateurs dédiés absents (scores fictifs dans `test_live_agents`) hors
  Veille ; la flotte complète (Main + 6 spécialistes) est utilisable en
  direct via les endpoints ou en Python, mais seuls Veille (curriculum +
  évaluateur) restent intégrés à la boucle `GENERATE_TASKS` / `EVALUATE`.
- **Curriculum** : la génération de tâches (`GENERATE_TASKS`) et l'évaluateur
  heuristique n'existent que pour la veille ; les autres agents s'utilisent
  en missions directes (endpoints ou `run_task`).
- **Mode mock** : les réponses sont simulées mais structurées — parfait pour
  développer, à remplacer par `OPENAI_API_KEY` pour du réel.