-- Plano semanal versionado e presenças manuais do treino.
-- A presença vinda de uma sessão concluída continua em workouts; não é copiada.

CREATE TABLE training_schedule_versions (
  user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  starts_on  DATE NOT NULL,
  weekdays   SMALLINT[] NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, starts_on),
  CONSTRAINT training_schedule_weekdays_chk CHECK (
    weekdays <@ ARRAY[1, 2, 3, 4, 5, 6, 7]::smallint[]
    AND cardinality(weekdays) <= 7
  )
);

CREATE TABLE training_day_overrides (
  user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date       DATE NOT NULL,
  planned    BOOLEAN NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, date)
);

CREATE TABLE training_attendance (
  user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  date       DATE NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, date)
);

ALTER TABLE training_schedule_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE training_day_overrides ENABLE ROW LEVEL SECURITY;
ALTER TABLE training_attendance ENABLE ROW LEVEL SECURITY;

CREATE POLICY training_schedule_versions_owner ON training_schedule_versions
  USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id());
CREATE POLICY training_day_overrides_owner ON training_day_overrides
  USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id());
CREATE POLICY training_attendance_owner ON training_attendance
  USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id());

CREATE TRIGGER training_schedule_versions_audit AFTER INSERT OR UPDATE OR DELETE
  ON training_schedule_versions FOR EACH ROW EXECUTE FUNCTION trg_audit();
CREATE TRIGGER training_day_overrides_audit AFTER INSERT OR UPDATE OR DELETE
  ON training_day_overrides FOR EACH ROW EXECUTE FUNCTION trg_audit();
CREATE TRIGGER training_attendance_audit AFTER INSERT OR UPDATE OR DELETE
  ON training_attendance FOR EACH ROW EXECUTE FUNCTION trg_audit();

GRANT SELECT, INSERT, UPDATE, DELETE ON training_schedule_versions, training_day_overrides,
  training_attendance TO dieta_app;
