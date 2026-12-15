-- Dieta — treino: progressão configurável por exercício na rotina (nenhuma, linear, dupla e tripla).
-- Compatível com o schema anterior: tudo com default, rotinas existentes seguem como "nenhuma".

ALTER TABLE routine_exercises
  ADD COLUMN IF NOT EXISTS progression_type TEXT NOT NULL DEFAULT 'none',
  ADD COLUMN IF NOT EXISTS rep_min          SMALLINT,
  ADD COLUMN IF NOT EXISTS rep_max          SMALLINT,
  ADD COLUMN IF NOT EXISTS set_min          SMALLINT,
  ADD COLUMN IF NOT EXISTS set_max          SMALLINT,
  ADD COLUMN IF NOT EXISTS load_step_kg     NUMERIC(5,2) NOT NULL DEFAULT 2.5;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'routine_exercises_progression_chk') THEN
    ALTER TABLE routine_exercises
      ADD CONSTRAINT routine_exercises_progression_chk
        CHECK (progression_type IN ('none', 'linear', 'double', 'triple'));
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'routine_exercises_rep_range_chk') THEN
    ALTER TABLE routine_exercises
      ADD CONSTRAINT routine_exercises_rep_range_chk
        CHECK (
          (rep_min IS NULL OR rep_min > 0)
          AND (rep_max IS NULL OR rep_max > 0)
          AND (rep_min IS NULL OR rep_max IS NULL OR rep_max >= rep_min)
        );
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'routine_exercises_set_range_chk') THEN
    ALTER TABLE routine_exercises
      ADD CONSTRAINT routine_exercises_set_range_chk
        CHECK (
          (set_min IS NULL OR set_min > 0)
          AND (set_max IS NULL OR set_max > 0)
          AND (set_min IS NULL OR set_max IS NULL OR set_max >= set_min)
        );
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'routine_exercises_load_step_chk') THEN
    ALTER TABLE routine_exercises
      ADD CONSTRAINT routine_exercises_load_step_chk
        CHECK (load_step_kg > 0);
  END IF;
END $$;
