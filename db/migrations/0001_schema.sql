-- Dieta — schema base (plano, seção 5).
-- Escopo raiz: user_id. Chaves UUID. Nutrientes por 100 g em NUMERIC(10,2).
-- Gramas NUMERIC(8,2). Datas civis DATE. Timezone America/Cuiaba na API.
-- Sem BEGIN/COMMIT: o runner envolve cada arquivo numa transação.

CREATE EXTENSION IF NOT EXISTS btree_gist;   -- exclusão de períodos de meta sobrepostos
CREATE EXTENSION IF NOT EXISTS unaccent;     -- busca sem acento

-- ---------------------------------------------------------------------------
-- Funções utilitárias de contexto
-- ---------------------------------------------------------------------------

-- Usuário da requisição, definido pela API com SET LOCAL app.user_id.
-- Fora de contexto devolve NULL e as políticas RLS não liberam linha nenhuma.
CREATE OR REPLACE FUNCTION app_user_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT nullif(current_setting('app.user_id', true), '')::uuid
$$;

-- Ator para auditoria: 'user:<id>' | 'agent:<nome>' | 'system' (pela API) ou
-- 'db:<papel>' quando alguém escreve direto no banco (ex.: hermes via fn_*).
CREATE OR REPLACE FUNCTION app_actor() RETURNS text
LANGUAGE sql STABLE AS $$
  SELECT coalesce(nullif(current_setting('app.actor', true), ''), 'db:' || session_user)
$$;

CREATE OR REPLACE FUNCTION trg_set_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END $$;

-- Nome normalizado para busca: minúsculas, sem acento. IMMUTABLE de propósito
-- (o dicionário unaccent padrão não muda) para servir em coluna gerada e índice.
CREATE OR REPLACE FUNCTION norm_text(p text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT lower(unaccent('unaccent', coalesce(p, '')))
$$;

-- ---------------------------------------------------------------------------
-- Tipos
-- ---------------------------------------------------------------------------
CREATE TYPE family_role    AS ENUM ('admin', 'member');
CREATE TYPE sex_kind       AS ENUM ('male', 'female');
CREATE TYPE bmr_formula    AS ENUM ('mifflin', 'harris', 'katch');
CREATE TYPE split_mode     AS ENUM ('percent', 'g_per_kg');
CREATE TYPE food_scope     AS ENUM ('global', 'family', 'user');
CREATE TYPE food_source    AS ENUM ('taco', 'tbca', 'off', 'label', 'sheet', 'custom');
CREATE TYPE food_state     AS ENUM ('raw', 'cooked', 'dry', 'powder', 'other');
CREATE TYPE macro_kind     AS ENUM ('carb', 'protein', 'fat');
CREATE TYPE diary_status   AS ENUM ('planned', 'eaten_as_planned', 'adjusted', 'skipped', 'extra');
CREATE TYPE entry_source   AS ENUM ('screen', 'agent', 'photo', 'template');
CREATE TYPE photo_pose     AS ENUM ('front', 'side', 'back');
CREATE TYPE exercise_scope AS ENUM ('global', 'user');
CREATE TYPE exercise_kind  AS ENUM ('strength', 'cardio', 'mobility');
CREATE TYPE storage_kind   AS ENUM ('fridge', 'freezer', 'pantry');
CREATE TYPE asset_kind     AS ENUM ('photo', 'label', 'receipt');

-- ---------------------------------------------------------------------------
-- 5.1 Pessoas e famílias
-- ---------------------------------------------------------------------------
CREATE TABLE users (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email         TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  name          TEXT NOT NULL,
  avatar_color  TEXT NOT NULL DEFAULT 'slate',
  timezone      TEXT NOT NULL DEFAULT 'America/Cuiaba',
  -- preferências de exibição, unidades, compartilhar diário com a casa etc. (defaults na API)
  settings      JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_email_key ON users (lower(email));

-- JWT curto + refresh em cookie httpOnly.
CREATE TABLE refresh_tokens (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash  TEXT NOT NULL UNIQUE,
  user_agent  TEXT,
  expires_at  TIMESTAMPTZ NOT NULL,
  revoked_at  TIMESTAMPTZ,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX refresh_tokens_user_idx ON refresh_tokens (user_id);

CREATE TABLE families (
  id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name               TEXT NOT NULL,
  created_by_user_id UUID NOT NULL REFERENCES users(id),
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE family_members (
  family_id          UUID NOT NULL REFERENCES families(id) ON DELETE CASCADE,
  user_id            UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role               family_role NOT NULL DEFAULT 'member',
  -- diário é de cada um; abrir para a casa é opção (decisão 8 do plano)
  share_diary        BOOLEAN NOT NULL DEFAULT false,
  invited_by_user_id UUID REFERENCES users(id),
  joined_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (family_id, user_id)
);

-- Papéis de banco (ex.: hermes) autorizados a ler os dados de um usuário.
CREATE TABLE db_role_grants (
  user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role_name  TEXT NOT NULL,
  granted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, role_name)
);

CREATE TABLE profiles (
  user_id    UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  sex        sex_kind NOT NULL,
  birth_date DATE NOT NULL,
  height_cm  NUMERIC(5,1) NOT NULL CHECK (height_cm > 0),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Meta com histórico (A6): cada período guarda a fórmula e os parâmetros que a
-- pessoa escolheu. O app calcula e mostra; a pessoa define (target_kcal_override).
CREATE TABLE goal_periods (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id              UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  starts_on            DATE NOT NULL,
  ends_on              DATE,
  -- entradas da fórmula (peso explícito: a pessoa escolhe com qual peso calcular)
  weight_kg            NUMERIC(5,2) NOT NULL CHECK (weight_kg > 0),
  bmr_formula          bmr_formula NOT NULL DEFAULT 'mifflin',
  activity_factor      NUMERIC(4,2) NOT NULL DEFAULT 1.2 CHECK (activity_factor BETWEEN 1 AND 3),
  body_fat_pct         NUMERIC(4,1) CHECK (body_fat_pct BETWEEN 1 AND 70),
  adjustment_kcal      INT NOT NULL DEFAULT 0,
  adjustment_pct       NUMERIC(5,2) NOT NULL DEFAULT 0,
  target_kcal_override NUMERIC(7,1) CHECK (target_kcal_override > 0),
  -- divisão de macros
  split_mode           split_mode NOT NULL DEFAULT 'percent',
  carb_pct             NUMERIC(5,2),
  protein_pct          NUMERIC(5,2),
  fat_pct              NUMERIC(5,2),
  protein_g_per_kg     NUMERIC(4,2),
  fat_g_per_kg         NUMERIC(4,2),
  -- metas auxiliares
  fiber_g              NUMERIC(5,1),
  water_ml             INT,
  -- % da meta por refeição: {"<slot_id>": 25, ...} (opcional)
  slot_distribution    JSONB,
  notes                TEXT,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT goal_periods_dates CHECK (ends_on IS NULL OR ends_on >= starts_on),
  CONSTRAINT goal_periods_percent CHECK (
    split_mode <> 'percent'
    OR (carb_pct IS NOT NULL AND protein_pct IS NOT NULL AND fat_pct IS NOT NULL
        AND carb_pct + protein_pct + fat_pct BETWEEN 99.5 AND 100.5)
  ),
  CONSTRAINT goal_periods_g_per_kg CHECK (
    split_mode <> 'g_per_kg' OR (protein_g_per_kg IS NOT NULL AND fat_g_per_kg IS NOT NULL)
  ),
  CONSTRAINT goal_periods_katch_needs_bf CHECK (bmr_formula <> 'katch' OR body_fat_pct IS NOT NULL),
  -- um período vigente por dia, por pessoa
  EXCLUDE USING gist (user_id WITH =, daterange(starts_on, ends_on, '[]') WITH &&)
);
CREATE INDEX goal_periods_user_idx ON goal_periods (user_id, starts_on DESC);

-- Faixas de refeição da pessoa (café, pré-treino, almoço, lanche, jantar, ceia).
CREATE TABLE meal_slots (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id      UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name         TEXT NOT NULL,
  position     SMALLINT NOT NULL DEFAULT 0,
  default_time TIME,
  archived_at  TIMESTAMPTZ,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (user_id, name)
);

-- ---------------------------------------------------------------------------
-- 5.2 Alimentos, receitas e grupos
-- ---------------------------------------------------------------------------

-- Grupos de substituição (cereais e tubérculos, proteínas magras...). Globais.
CREATE TABLE food_groups (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  slug            TEXT NOT NULL UNIQUE,
  name            TEXT NOT NULL,
  reference_macro macro_kind NOT NULL,
  position        SMALLINT NOT NULL DEFAULT 0
);

-- Três camadas (A4): global (semente TACO/TBCA, só leitura), casa (family) e pessoal (user).
-- Tudo por 100 g (A3).
CREATE TABLE foods (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  scope         food_scope NOT NULL,
  family_id     UUID REFERENCES families(id) ON DELETE CASCADE,
  user_id       UUID REFERENCES users(id) ON DELETE CASCADE,
  source        food_source NOT NULL DEFAULT 'custom',
  external_id   TEXT,                      -- número TACO, código TBCA, barcode OFF...
  name          TEXT NOT NULL,
  name_norm     TEXT GENERATED ALWAYS AS (norm_text(name)) STORED,
  brand         TEXT,
  state         food_state NOT NULL DEFAULT 'other',
  category      TEXT,                      -- categoria da fonte (TACO) ou livre
  group_id      UUID REFERENCES food_groups(id) ON DELETE SET NULL,
  -- por 100 g
  kcal          NUMERIC(10,2) NOT NULL CHECK (kcal >= 0),
  carb_g        NUMERIC(10,2) NOT NULL CHECK (carb_g >= 0),
  protein_g     NUMERIC(10,2) NOT NULL CHECK (protein_g >= 0),
  fat_g         NUMERIC(10,2) NOT NULL CHECK (fat_g >= 0),
  fiber_g       NUMERIC(10,2) CHECK (fiber_g >= 0),
  sodium_mg     NUMERIC(10,2) CHECK (sodium_mg >= 0),
  extra         JSONB NOT NULL DEFAULT '{}'::jsonb,   -- demais nutrientes, por 100 g
  -- cru → cozido (frango 0,667). Multiplica gramas cruas para obter cozidas.
  yield_factor  NUMERIC(6,3) CHECK (yield_factor > 0),
  price_per_kg  NUMERIC(10,2) CHECK (price_per_kg >= 0),
  barcode       TEXT,
  notes         TEXT,
  archived_at   TIMESTAMPTZ,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT foods_scope_owner CHECK (
    (scope = 'global' AND family_id IS NULL AND user_id IS NULL)
    OR (scope = 'family' AND family_id IS NOT NULL AND user_id IS NULL)
    OR (scope = 'user' AND user_id IS NOT NULL AND family_id IS NULL)
  )
);
CREATE INDEX foods_name_norm_idx ON foods (name_norm);
CREATE INDEX foods_family_idx ON foods (family_id) WHERE family_id IS NOT NULL;
CREATE INDEX foods_user_idx ON foods (user_id) WHERE user_id IS NOT NULL;
CREATE UNIQUE INDEX foods_external_key ON foods (source, external_id) WHERE external_id IS NOT NULL;
CREATE INDEX foods_barcode_idx ON foods (barcode) WHERE barcode IS NOT NULL;

-- Porções caseiras são rótulos de conversão ("1 unid. média" = 60 g).
CREATE TABLE food_portions (
  id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  food_id   UUID NOT NULL REFERENCES foods(id) ON DELETE CASCADE,
  label     TEXT NOT NULL,
  grams     NUMERIC(8,2) NOT NULL CHECK (grams > 0),
  position  SMALLINT NOT NULL DEFAULT 0,
  UNIQUE (food_id, label)
);

CREATE TABLE recipes (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  scope        food_scope NOT NULL,
  family_id    UUID REFERENCES families(id) ON DELETE CASCADE,
  user_id      UUID REFERENCES users(id) ON DELETE CASCADE,
  name         TEXT NOT NULL,
  name_norm    TEXT GENERATED ALWAYS AS (norm_text(name)) STORED,
  -- rendimento final em gramas (após cozimento). Se nulo, soma dos itens.
  yield_g      NUMERIC(8,2) CHECK (yield_g > 0),
  servings     NUMERIC(5,1) CHECK (servings > 0),
  instructions TEXT,
  archived_at  TIMESTAMPTZ,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT recipes_scope_owner CHECK (
    scope <> 'global'
    AND ((scope = 'family' AND family_id IS NOT NULL AND user_id IS NULL)
         OR (scope = 'user' AND user_id IS NOT NULL AND family_id IS NULL))
  )
);
CREATE INDEX recipes_name_norm_idx ON recipes (name_norm);

-- Receita dentro de receita (sub_recipe_id). Exatamente um alvo por item.
CREATE TABLE recipe_items (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recipe_id     UUID NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
  food_id       UUID REFERENCES foods(id) ON DELETE RESTRICT,
  sub_recipe_id UUID REFERENCES recipes(id) ON DELETE RESTRICT,
  grams         NUMERIC(8,2) NOT NULL CHECK (grams > 0),
  position      SMALLINT NOT NULL DEFAULT 0,
  CONSTRAINT recipe_items_one_target CHECK ((food_id IS NOT NULL) <> (sub_recipe_id IS NOT NULL)),
  CONSTRAINT recipe_items_no_self CHECK (sub_recipe_id IS DISTINCT FROM recipe_id)
);
CREATE INDEX recipe_items_recipe_idx ON recipe_items (recipe_id);

-- ---------------------------------------------------------------------------
-- 5.3 Plano e diário
-- ---------------------------------------------------------------------------

-- Dia-modelo ("Treino", "Descanso", "Domingo").
CREATE TABLE plan_days (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name        TEXT NOT NULL,
  notes       TEXT,
  archived_at TIMESTAMPTZ,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (id, user_id),
  UNIQUE (user_id, name)
);

CREATE TABLE plan_items (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  plan_day_id UUID NOT NULL,
  user_id     UUID NOT NULL,
  slot_id     UUID NOT NULL REFERENCES meal_slots(id) ON DELETE RESTRICT,
  food_id     UUID REFERENCES foods(id) ON DELETE RESTRICT,
  recipe_id   UUID REFERENCES recipes(id) ON DELETE RESTRICT,
  grams       NUMERIC(8,2) NOT NULL CHECK (grams >= 0),
  position    SMALLINT NOT NULL DEFAULT 0,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY (plan_day_id, user_id) REFERENCES plan_days(id, user_id) ON DELETE CASCADE,
  CONSTRAINT plan_items_one_target CHECK ((food_id IS NOT NULL) <> (recipe_id IS NOT NULL))
);
CREATE INDEX plan_items_day_idx ON plan_items (plan_day_id, slot_id, position);

-- Semana-padrão: qual dia-modelo em cada dia da semana (0 = domingo … 6 = sábado).
CREATE TABLE week_assignments (
  user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  weekday     SMALLINT NOT NULL CHECK (weekday BETWEEN 0 AND 6),
  plan_day_id UUID NOT NULL,
  PRIMARY KEY (user_id, weekday),
  FOREIGN KEY (plan_day_id, user_id) REFERENCES plan_days(id, user_id) ON DELETE CASCADE
);

-- Cada dia do diário congela a meta vigente (A6) em target_snapshot.
CREATE TABLE diary_days (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date            DATE NOT NULL,
  plan_day_id     UUID REFERENCES plan_days(id) ON DELETE SET NULL,
  target_snapshot JSONB NOT NULL,
  notes           TEXT,
  closed_at       TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (user_id, date),
  UNIQUE (id, user_id)
);

-- Planejado e consumido são a mesma tabela, com estado (A5).
CREATE TABLE diary_entries (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  diary_day_id   UUID NOT NULL,
  user_id        UUID NOT NULL,
  slot_id        UUID NOT NULL REFERENCES meal_slots(id) ON DELETE RESTRICT,
  food_id        UUID REFERENCES foods(id) ON DELETE RESTRICT,
  recipe_id      UUID REFERENCES recipes(id) ON DELETE RESTRICT,
  planned_grams  NUMERIC(8,2) CHECK (planned_grams >= 0),
  consumed_grams NUMERIC(8,2) CHECK (consumed_grams >= 0),
  status         diary_status NOT NULL DEFAULT 'planned',
  consumed_at    TIMESTAMPTZ,
  source         entry_source NOT NULL DEFAULT 'screen',
  -- foto sem quantidade: estimativa marcada até a pessoa confirmar
  estimated      BOOLEAN NOT NULL DEFAULT false,
  photo_asset_id UUID,
  note           TEXT,
  position       SMALLINT NOT NULL DEFAULT 0,
  created_by     TEXT NOT NULL DEFAULT app_actor(),
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY (diary_day_id, user_id) REFERENCES diary_days(id, user_id) ON DELETE CASCADE,
  CONSTRAINT diary_entries_one_target CHECK ((food_id IS NOT NULL) <> (recipe_id IS NOT NULL)),
  CONSTRAINT diary_entries_status_grams CHECK (
    CASE status
      WHEN 'planned'          THEN planned_grams IS NOT NULL AND consumed_grams IS NULL
      WHEN 'eaten_as_planned' THEN planned_grams IS NOT NULL AND consumed_grams = planned_grams
      WHEN 'adjusted'         THEN planned_grams IS NOT NULL AND consumed_grams IS NOT NULL
      WHEN 'skipped'          THEN planned_grams IS NOT NULL AND consumed_grams IS NULL
      WHEN 'extra'            THEN planned_grams IS NULL AND consumed_grams IS NOT NULL
    END
  )
);
CREATE INDEX diary_entries_day_idx ON diary_entries (diary_day_id, slot_id, position);
CREATE INDEX diary_entries_user_idx ON diary_entries (user_id, created_at DESC);

CREATE TABLE water_logs (
  id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id   UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date      DATE NOT NULL,
  ml        INT NOT NULL CHECK (ml > 0),
  logged_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX water_logs_user_date_idx ON water_logs (user_id, date);

-- ---------------------------------------------------------------------------
-- 5.4 Corpo
-- ---------------------------------------------------------------------------
CREATE TABLE weight_logs (
  user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date       DATE NOT NULL,
  kg         NUMERIC(5,2) NOT NULL CHECK (kg > 0),
  note       TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, date)
);

CREATE TABLE measurements (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date                DATE NOT NULL,
  neck_cm             NUMERIC(5,1),
  chest_cm            NUMERIC(5,1),
  waist_cm            NUMERIC(5,1),
  abdomen_cm          NUMERIC(5,1),
  hips_cm             NUMERIC(5,1),
  arm_l_cm            NUMERIC(5,1),
  arm_r_cm            NUMERIC(5,1),
  thigh_l_cm          NUMERIC(5,1),
  thigh_r_cm          NUMERIC(5,1),
  calf_cm             NUMERIC(5,1),
  body_fat_pct_manual NUMERIC(4,1),
  note                TEXT,
  created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX measurements_user_date_idx ON measurements (user_id, date DESC);

-- Ativos binários (fotos de progresso, rótulos) ficam em volume; aqui só a referência (A9).
CREATE TABLE assets (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind          asset_kind NOT NULL,
  path          TEXT NOT NULL,
  mime          TEXT NOT NULL,
  bytes         BIGINT NOT NULL CHECK (bytes >= 0),
  sha256        TEXT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX assets_owner_idx ON assets (owner_user_id, created_at DESC);

ALTER TABLE diary_entries
  ADD CONSTRAINT diary_entries_photo_fk FOREIGN KEY (photo_asset_id) REFERENCES assets(id) ON DELETE SET NULL;

CREATE TABLE progress_photos (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date           DATE NOT NULL,
  pose           photo_pose NOT NULL,
  asset_id       UUID NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
  measurement_id UUID REFERENCES measurements(id) ON DELETE SET NULL,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX progress_photos_user_date_idx ON progress_photos (user_id, date DESC);

-- ---------------------------------------------------------------------------
-- 5.5 Treino
-- ---------------------------------------------------------------------------
CREATE TABLE exercises (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  scope        exercise_scope NOT NULL DEFAULT 'user',
  user_id      UUID REFERENCES users(id) ON DELETE CASCADE,
  name         TEXT NOT NULL,
  name_norm    TEXT GENERATED ALWAYS AS (norm_text(name)) STORED,
  muscle_group TEXT,
  equipment    TEXT,
  kind         exercise_kind NOT NULL DEFAULT 'strength',
  archived_at  TIMESTAMPTZ,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT exercises_scope_owner CHECK (
    (scope = 'global' AND user_id IS NULL) OR (scope = 'user' AND user_id IS NOT NULL)
  )
);
CREATE INDEX exercises_name_norm_idx ON exercises (name_norm);

CREATE TABLE routines (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name        TEXT NOT NULL,
  notes       TEXT,
  archived_at TIMESTAMPTZ,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (id, user_id)
);

CREATE TABLE routine_exercises (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  routine_id    UUID NOT NULL REFERENCES routines(id) ON DELETE CASCADE,
  exercise_id   UUID NOT NULL REFERENCES exercises(id) ON DELETE RESTRICT,
  position      SMALLINT NOT NULL DEFAULT 0,
  target_sets   SMALLINT CHECK (target_sets > 0),
  target_reps   SMALLINT CHECK (target_reps > 0),
  target_rest_s SMALLINT CHECK (target_rest_s >= 0),
  notes         TEXT
);
CREATE INDEX routine_exercises_routine_idx ON routine_exercises (routine_id, position);

CREATE TABLE workouts (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date       DATE NOT NULL,
  routine_id UUID REFERENCES routines(id) ON DELETE SET NULL,
  started_at TIMESTAMPTZ,
  ended_at   TIMESTAMPTZ,
  rpe        NUMERIC(3,1) CHECK (rpe BETWEEN 1 AND 10),
  notes      TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (id, user_id),
  CONSTRAINT workouts_times CHECK (ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at)
);
CREATE INDEX workouts_user_date_idx ON workouts (user_id, date DESC);

CREATE TABLE workout_sets (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workout_id  UUID NOT NULL,
  user_id     UUID NOT NULL,
  exercise_id UUID NOT NULL REFERENCES exercises(id) ON DELETE RESTRICT,
  set_no      SMALLINT NOT NULL CHECK (set_no > 0),
  reps        SMALLINT CHECK (reps >= 0),
  load_kg     NUMERIC(6,2) CHECK (load_kg >= 0),
  rpe         NUMERIC(3,1) CHECK (rpe BETWEEN 1 AND 10),
  done        BOOLEAN NOT NULL DEFAULT false,
  is_warmup   BOOLEAN NOT NULL DEFAULT false,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY (workout_id, user_id) REFERENCES workouts(id, user_id) ON DELETE CASCADE,
  UNIQUE (workout_id, exercise_id, set_no)
);

CREATE TABLE cardio_entries (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workout_id    UUID NOT NULL,
  user_id       UUID NOT NULL,
  exercise_id   UUID NOT NULL REFERENCES exercises(id) ON DELETE RESTRICT,
  duration_min  NUMERIC(6,1) CHECK (duration_min >= 0),
  distance_km   NUMERIC(6,2) CHECK (distance_km >= 0),
  kcal_estimate NUMERIC(7,1) CHECK (kcal_estimate >= 0),   -- só informação (A7)
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY (workout_id, user_id) REFERENCES workouts(id, user_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------------
-- 5.6 Preparo e compras
-- ---------------------------------------------------------------------------
CREATE TABLE prep_plans (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,   -- quem gerou
  family_id      UUID REFERENCES families(id) ON DELETE CASCADE,         -- se for da casa
  week_start     DATE NOT NULL,
  generated_from JSONB NOT NULL DEFAULT '{}'::jsonb,   -- pessoas, dias-modelo e dias usados
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE prep_items (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  prep_plan_id UUID NOT NULL REFERENCES prep_plans(id) ON DELETE CASCADE,
  food_id      UUID NOT NULL REFERENCES foods(id) ON DELETE RESTRICT,
  grams_cooked NUMERIC(9,2) NOT NULL CHECK (grams_cooked >= 0),
  grams_raw    NUMERIC(9,2) NOT NULL CHECK (grams_raw >= 0),
  packages     SMALLINT,
  storage      storage_kind NOT NULL DEFAULT 'fridge',
  done         BOOLEAN NOT NULL DEFAULT false
);

CREATE TABLE shopping_items (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  prep_plan_id UUID NOT NULL REFERENCES prep_plans(id) ON DELETE CASCADE,
  food_id      UUID REFERENCES foods(id) ON DELETE SET NULL,
  free_text    TEXT,
  quantity     NUMERIC(9,2),
  unit         TEXT,
  price        NUMERIC(10,2),
  checked      BOOLEAN NOT NULL DEFAULT false,
  CONSTRAINT shopping_items_target CHECK (food_id IS NOT NULL OR free_text IS NOT NULL)
);

-- ---------------------------------------------------------------------------
-- 5.7 Agentes e auditoria
-- ---------------------------------------------------------------------------
CREATE TABLE agent_keys (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id      UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name         TEXT NOT NULL,
  key_hash     TEXT NOT NULL UNIQUE,
  -- read | write:diary | write:body | write:workout
  scopes       TEXT[] NOT NULL DEFAULT '{}',
  rate_limit   INT NOT NULL DEFAULT 60,   -- requisições por minuto
  last_used_at TIMESTAMPTZ,
  revoked_at   TIMESTAMPTZ,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE idempotency_keys (
  key          TEXT NOT NULL,
  agent_key_id UUID NOT NULL REFERENCES agent_keys(id) ON DELETE CASCADE,
  user_id      UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  request_hash TEXT NOT NULL,
  response     JSONB,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (agent_key_id, key)
);

CREATE TABLE audit_log (
  id              BIGSERIAL PRIMARY KEY,
  user_id         UUID,
  actor           TEXT NOT NULL,
  action          TEXT NOT NULL,      -- insert | update | delete | <ação de domínio>
  entity          TEXT NOT NULL,
  entity_id       UUID,
  before          JSONB,
  after           JSONB,
  idempotency_key TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX audit_log_user_idx   ON audit_log (user_id, created_at DESC);
CREATE INDEX audit_log_entity_idx ON audit_log (entity, entity_id);

-- ---------------------------------------------------------------------------
-- Triggers: updated_at e auditoria
-- ---------------------------------------------------------------------------
-- Auditoria genérica. SECURITY DEFINER para gravar em audit_log mesmo quando o
-- ator é um papel sem privilégio direto na tabela (a inserção no log é sempre
-- consequência de uma escrita já autorizada).
CREATE OR REPLACE FUNCTION trg_audit() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
  v_before JSONB;
  v_after  JSONB;
  v_user   UUID;
  v_id     UUID;
BEGIN
  IF TG_OP IN ('UPDATE', 'DELETE') THEN
    v_before := to_jsonb(OLD) - 'password_hash' - 'key_hash' - 'token_hash';
  END IF;
  IF TG_OP IN ('INSERT', 'UPDATE') THEN
    v_after := to_jsonb(NEW) - 'password_hash' - 'key_hash' - 'token_hash';
  END IF;
  v_user := coalesce((v_after ->> 'user_id')::uuid, (v_before ->> 'user_id')::uuid,
                     (v_after ->> 'owner_user_id')::uuid, (v_before ->> 'owner_user_id')::uuid);
  v_id   := coalesce((v_after ->> 'id')::uuid, (v_before ->> 'id')::uuid);
  INSERT INTO audit_log (user_id, actor, action, entity, entity_id, before, after)
  VALUES (v_user, app_actor(), lower(TG_OP), TG_TABLE_NAME, v_id, v_before, v_after);
  RETURN NULL;
END $$;

DO $$
DECLARE
  t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'users', 'families', 'profiles', 'goal_periods', 'meal_slots', 'foods', 'recipes',
    'plan_days', 'plan_items', 'diary_days', 'diary_entries', 'weight_logs', 'measurements',
    'exercises', 'routines', 'workouts', 'workout_sets', 'prep_plans', 'agent_keys'
  ] LOOP
    EXECUTE format(
      'CREATE TRIGGER %I_set_updated_at BEFORE UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION trg_set_updated_at()',
      t, t
    );
  END LOOP;

  FOREACH t IN ARRAY ARRAY[
    'families', 'family_members', 'profiles', 'goal_periods', 'foods', 'recipes',
    'plan_days', 'plan_items', 'diary_days', 'diary_entries', 'weight_logs', 'measurements',
    'progress_photos', 'workouts', 'workout_sets', 'agent_keys', 'db_role_grants'
  ] LOOP
    EXECUTE format(
      'CREATE TRIGGER %I_audit AFTER INSERT OR UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION trg_audit()',
      t, t
    );
  END LOOP;
END $$;
