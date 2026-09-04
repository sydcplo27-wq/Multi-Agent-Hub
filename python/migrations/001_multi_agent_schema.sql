-- ============================================================================
-- Nexus Agents — schéma multi-agents unique et normalisé (PostgreSQL 13+)
--
-- Tables :
--   agents, tasks, responses, evaluations, system_state, agent_metrics, events
--
-- Choix de conception :
--   * Un schéma unique multi-agents : AUCUNE table par agent.
--   * JSONB pour les données flexibles (contexte, métadonnées, métriques
--     détaillées, profil de marque, événements).
--   * Les lignes « metrics » (agents) et « buckets » (catégories/difficultés)
--     restent requêtables par SQL classique : les moyennes réelles se
--     recalculent depuis `evaluations`, le JSONB sert de snapshot pour le
--     dashboard.
--   * `system_state` est verrouillé à une seule ligne via CHECK (id = 1).
--
-- Prérequis : PostgreSQL >= 13 (gen_random_uuid n'est pas utilisé ici, mais
-- les types identity et jsonb le sont).
-- ============================================================================

BEGIN;

-- ---------------------------------------------------------------------------
-- 1. agents — registre des agents (orchestrateur + spécialistes)
-- ---------------------------------------------------------------------------
CREATE TABLE agents (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name                 TEXT NOT NULL,
    role                 TEXT NOT NULL,
    agent_type           TEXT NOT NULL DEFAULT 'specialist'
                         CHECK (agent_type IN ('orchestrator', 'specialist')),
    system_prompt        TEXT,                          -- persona + format de sortie
    instructions_version TEXT NOT NULL DEFAULT 'V1',    -- V1, V2, …
    status               TEXT NOT NULL DEFAULT 'training'
                         CHECK (status IN ('training', 'active', 'paused', 'archived')),
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT agents_name_unique UNIQUE (name),
    CONSTRAINT agents_name_not_empty CHECK (btrim(name) <> ''),
    CONSTRAINT agents_role_not_empty CHECK (btrim(role) <> '')
);

COMMENT ON TABLE agents IS
    'Un agent = une ligne, quel que soit son type (main_agent, veille_insights, …).';

-- ---------------------------------------------------------------------------
-- 2. tasks — tâches générées pour un agent (curriculum)
-- ---------------------------------------------------------------------------
CREATE TABLE tasks (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    agent_id     BIGINT NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
    external_ref TEXT,                          -- id d'origine (ex. veille-cas_simple-medium-00042)
    category     TEXT NOT NULL,                 -- ex. fondamentaux, cas_simple, edge_cases…
    difficulty   TEXT NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
    status       TEXT NOT NULL DEFAULT 'pending'
                 CHECK (status IN ('pending', 'running', 'completed', 'failed', 'skipped')),
    context      JSONB NOT NULL DEFAULT '{}'::jsonb,   -- profil marque, brief, params
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    started_at   TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    CONSTRAINT tasks_agent_external_ref_unique UNIQUE (agent_id, external_ref),
    CONSTRAINT tasks_category_not_empty CHECK (btrim(category) <> '')
);

-- ---------------------------------------------------------------------------
-- 3. responses — réponse d'un agent à une tâche (une ligne par tentative)
-- ---------------------------------------------------------------------------
CREATE TABLE responses (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id    BIGINT NOT NULL REFERENCES tasks (id) ON DELETE CASCADE,
    agent_id   BIGINT NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
    attempt_no INT NOT NULL DEFAULT 1 CHECK (attempt_no >= 1),
    content    TEXT NOT NULL,                   -- response_text produite par l'agent
    metadata   JSONB NOT NULL DEFAULT '{}'::jsonb,   -- version_instructions, contexte utilisé…
    model      TEXT,                            -- modèle LLM ayant produit la réponse
    latency_ms INT CHECK (latency_ms >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT responses_task_attempt_unique UNIQUE (task_id, attempt_no),
    CONSTRAINT responses_content_not_empty CHECK (btrim(content) <> '')
);

-- ---------------------------------------------------------------------------
-- 4. evaluations — évaluation (score 0-10 + feedback) d'une réponse
-- ---------------------------------------------------------------------------
CREATE TABLE evaluations (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    response_id BIGINT NOT NULL REFERENCES responses (id) ON DELETE CASCADE,
    evaluator   TEXT NOT NULL DEFAULT 'heuristic_v1',  -- heuristic_v1, llm_gpt4o, …
    score       NUMERIC(4, 2) NOT NULL CHECK (score BETWEEN 0 AND 10),
    feedback    TEXT,
    metadata    JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Un seul résultat par (réponse, évaluateur) : un re-run d'un même
    -- évaluateur met à jour la ligne (ON CONFLICT DO UPDATE).
    CONSTRAINT evaluations_response_evaluator_unique UNIQUE (response_id, evaluator),
    CONSTRAINT evaluations_evaluator_not_empty CHECK (btrim(evaluator) <> '')
);

-- ---------------------------------------------------------------------------
-- 5. agent_metrics — progression & métriques agrégées PAR agent (snapshot)
-- ---------------------------------------------------------------------------
CREATE TABLE agent_metrics (
    agent_id              BIGINT PRIMARY KEY
                          REFERENCES agents (id) ON DELETE CASCADE,
    tasks_target          INT NOT NULL DEFAULT 11000 CHECK (tasks_target > 0),
    tasks_generated       INT NOT NULL DEFAULT 0 CHECK (tasks_generated >= 0),
    instructions_version  TEXT NOT NULL DEFAULT 'V1',
    status                TEXT NOT NULL DEFAULT 'training'
                          CHECK (status IN ('training', 'active', 'paused', 'archived', 'done')),
    overall_avg_score     NUMERIC(4, 2) NOT NULL DEFAULT 0
                          CHECK (overall_avg_score BETWEEN 0 AND 10),
    metrics_by_category   JSONB NOT NULL DEFAULT '{}'::jsonb,   -- {cat: {count, avg_score}}
    metrics_by_difficulty JSONB NOT NULL DEFAULT '{}'::jsonb,   -- {diff: {count, avg_score}}
    top_strengths         JSONB NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(top_strengths) = 'array'),
    top_weaknesses        JSONB NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(top_weaknesses) = 'array'),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- 6. system_state — état global du système (UNE seule ligne, id = 1)
-- ---------------------------------------------------------------------------
CREATE TABLE system_state (
    id                  INT PRIMARY KEY CHECK (id = 1),  -- verrouille une seule ligne
    brand_profile       JSONB NOT NULL DEFAULT '{}'::jsonb
                        CHECK (jsonb_typeof(brand_profile) = 'object'),
    settings            JSONB NOT NULL DEFAULT '{}'::jsonb
                        CHECK (jsonb_typeof(settings) = 'object'),
    training_started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Le CHECK (id = 1) interdit toute 2e ligne : le singleton est garanti par la BDD.
    CONSTRAINT system_state_single_row CHECK (id = 1)
);

-- ---------------------------------------------------------------------------
-- 7. events — journal d'événements (instructions_updated, milestone, …)
-- ---------------------------------------------------------------------------
CREATE TABLE events (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    agent_id   BIGINT REFERENCES agents (id) ON DELETE SET NULL,  -- NULL = événement système
    event_type TEXT NOT NULL CHECK (event_type IN (
                   'instructions_updated',
                   'milestone_reached',
                   'performance_high',
                   'performance_low',
                   'suggestion',
                   'job_started',
                   'job_finished',
                   'error',
                   'system'
               )),
    details    JSONB NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(details) = 'object'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Index utiles
-- ---------------------------------------------------------------------------
CREATE INDEX idx_agents_type_status        ON agents (agent_type, status);
CREATE INDEX idx_tasks_agent_status_created ON tasks (agent_id, status, created_at DESC);
CREATE INDEX idx_tasks_agent_category      ON tasks (agent_id, category);
CREATE INDEX idx_tasks_agent_difficulty    ON tasks (agent_id, difficulty);
CREATE INDEX idx_tasks_context_gin         ON tasks USING gin (context);
CREATE INDEX idx_responses_agent_created   ON responses (agent_id, created_at DESC);
CREATE INDEX idx_evaluations_created       ON evaluations (created_at DESC);
CREATE INDEX idx_events_agent_created      ON events (agent_id, created_at DESC);
CREATE INDEX idx_events_type_created       ON events (event_type, created_at DESC);
CREATE INDEX idx_events_details_gin        ON events USING gin (details);

-- ---------------------------------------------------------------------------
-- Mise à jour automatique de updated_at / last_updated_at
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION set_system_state_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.last_updated_at := now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_agents_updated_at
    BEFORE UPDATE ON agents
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_agent_metrics_updated_at
    BEFORE UPDATE ON agent_metrics
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_system_state_updated_at
    BEFORE UPDATE ON system_state
    FOR EACH ROW EXECUTE FUNCTION set_system_state_updated_at();

-- ---------------------------------------------------------------------------
-- Seed : la ligne unique de system_state (singleton id = 1)
-- ---------------------------------------------------------------------------
INSERT INTO system_state (id, brand_profile, settings)
VALUES (1, '{}'::jsonb, '{}'::jsonb)
ON CONFLICT (id) DO NOTHING;

-- ---------------------------------------------------------------------------
-- Exemples de requêtes (à copier dans tes outils d'analyse)
-- ---------------------------------------------------------------------------
--
-- Progression par agent :
--   SELECT a.name, a.role, m.status, m.instructions_version,
--          m.tasks_generated, m.tasks_target,
--          ROUND(100.0 * m.tasks_generated / NULLIF(m.tasks_target, 0), 1) AS pct
--   FROM   agents a
--   LEFT JOIN agent_metrics m ON m.agent_id = a.id
--   WHERE  a.agent_type = 'specialist'
--   ORDER  BY m.tasks_generated DESC;
--
-- Score moyen par catégorie et difficulté (moyennes RÉELLES) :
--   SELECT t.agent_id, t.category, t.difficulty,
--          COUNT(*)                       AS nb_evaluations,
--          ROUND(AVG(e.score), 2)         AS avg_score,
--          ROUND(MIN(e.score), 2)         AS min_score,
--          ROUND(MAX(e.score), 2)         AS max_score
--   FROM   evaluations e
--   JOIN   responses r ON r.id = e.response_id
--   JOIN   tasks      t ON t.id = r.task_id
--   WHERE  e.evaluator = 'heuristic_v1'
--   GROUP  BY t.agent_id, t.category, t.difficulty
--   ORDER  BY t.agent_id, t.category, t.difficulty;
--
-- Derniers événements :
--   SELECT e.created_at, a.name AS agent, e.event_type, e.details
--   FROM   events e
--   LEFT   JOIN agents a ON a.id = e.agent_id
--   ORDER  BY e.created_at DESC
--   LIMIT  50;
--
-- Forcer une évaluation « upsert » (un évaluateur = un résultat) :
--   INSERT INTO evaluations (response_id, evaluator, score, feedback)
--   VALUES (42, 'heuristic_v1', 7.5, 'Structure incomplète')
--   ON CONFLICT (response_id, evaluator)
--   DO UPDATE SET score = EXCLUDED.score, feedback = EXCLUDED.feedback,
--                 metadata = EXCLUDED.metadata, created_at = now();

COMMIT;
