-- Dieta — catálogo de exercícios vindo de uma base externa (ExerciseDB v1).
--
-- A semente (`etl/seed_exercises.py`) passa a carregar ~1.300 exercícios de
-- `db/seeds/exercisedb/`. Para isso o exercício ganha o mesmo par que os alimentos
-- da TACO já têm: `source` + `external_id`, que é a chave do upsert. O nome não
-- serve de chave: a tradução pode ser corrigida depois sem duplicar o exercício.
--
-- `name_en` guarda o nome original, que também é pesquisável. `primary_muscle` e
-- `secondary_muscles` vêm em português; `muscle_group` continua sendo o grupo
-- largo (peito, costas, pernas...) que o resumo de volume da semana usa.
--
-- `is_common` marca o exercício comum de academia (a lista curta de antes). Com
-- 1.300 nomes, "supino" casa com dezenas: o comum vem primeiro na busca e é o
-- escolhido quando o assistente registra "supino 4x8 60".

ALTER TABLE exercises
  ADD COLUMN IF NOT EXISTS source            TEXT,
  ADD COLUMN IF NOT EXISTS external_id       TEXT,
  ADD COLUMN IF NOT EXISTS name_en           TEXT,
  ADD COLUMN IF NOT EXISTS primary_muscle    TEXT,
  ADD COLUMN IF NOT EXISTS secondary_muscles TEXT[] NOT NULL DEFAULT '{}',
  ADD COLUMN IF NOT EXISTS is_common         BOOLEAN NOT NULL DEFAULT false;

CREATE UNIQUE INDEX IF NOT EXISTS exercises_external_key
  ON exercises (source, external_id)
  WHERE external_id IS NOT NULL;
