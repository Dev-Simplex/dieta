-- Dieta — RLS, papéis e privilégios.
--
-- Papéis (criados pelo runner com senha do ambiente):
--   dieta_app  — a API. Lê e escreve nas tabelas, sempre sujeita a RLS por app.user_id.
--   hermes     — o agente. Só SELECT (por RLS via db_role_grants) e EXECUTE nas fn_*.
--                INSERT/UPDATE/DELETE direto nas tabelas é NEGADO.
-- O dono do schema (quem roda migrations e sementes) não é restrito por RLS.
--
-- Camadas de alimentos/receitas (A4):
--   global → todo mundo lê, ninguém escreve pela API (semente).
--   family → membros da casa leem e escrevem.
--   user   → só o dono.

-- ---------------------------------------------------------------------------
-- Funções auxiliares (SECURITY DEFINER para não recursar nas políticas)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION my_family_ids() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT family_id FROM family_members WHERE user_id = app_user_id()
$$;

-- Usuários cujos dados o papel corrente pode ler (hermes).
CREATE OR REPLACE FUNCTION role_granted_user_ids() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT user_id FROM db_role_grants WHERE role_name = current_user
$$;

-- Famílias dos usuários que autorizaram o papel corrente.
CREATE OR REPLACE FUNCTION role_granted_family_ids() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT m.family_id FROM family_members m
   WHERE m.user_id IN (SELECT user_id FROM db_role_grants WHERE role_name = current_user)
$$;

-- Membros da casa que abriram o diário para mim.
CREATE OR REPLACE FUNCTION diary_shared_user_ids() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT o.user_id
    FROM family_members o
    JOIN family_members me ON me.family_id = o.family_id AND me.user_id = app_user_id()
   WHERE o.share_diary AND o.user_id <> app_user_id()
$$;

-- O ator corrente pode agir em nome de p_user_id? (usuário logado ou papel autorizado)
CREATE OR REPLACE FUNCTION can_act_for(p_user_id uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT app_user_id() = p_user_id
      OR EXISTS (SELECT 1 FROM db_role_grants WHERE user_id = p_user_id AND role_name = current_user)
$$;

-- ---------------------------------------------------------------------------
-- RLS nas tabelas com user_id: dono faz tudo; papel autorizado lê.
-- ---------------------------------------------------------------------------
DO $$
DECLARE
  t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'profiles', 'goal_periods', 'meal_slots', 'plan_days', 'plan_items', 'week_assignments',
    'diary_days', 'diary_entries', 'water_logs', 'weight_logs', 'measurements', 'progress_photos',
    'routines', 'workouts', 'workout_sets', 'cardio_entries', 'prep_plans',
    'agent_keys', 'idempotency_keys', 'refresh_tokens'
  ] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format(
      'CREATE POLICY %I_owner ON %I USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id())', t, t
    );
    EXECUTE format(
      'CREATE POLICY %I_role_grant ON %I FOR SELECT USING (user_id IN (SELECT role_granted_user_ids()))', t, t
    );
  END LOOP;
END $$;

-- Diário aberto para a casa (decisão 8): leitura pelos membros quando share_diary = true.
CREATE POLICY diary_days_shared_read ON diary_days FOR SELECT
  USING (user_id IN (SELECT diary_shared_user_ids()));
CREATE POLICY diary_entries_shared_read ON diary_entries FOR SELECT
  USING (user_id IN (SELECT diary_shared_user_ids()));
CREATE POLICY weight_logs_shared_read ON weight_logs FOR SELECT
  USING (user_id IN (SELECT diary_shared_user_ids()));

-- Plano de preparo da casa: membros leem e marcam.
CREATE POLICY prep_plans_family ON prep_plans
  USING (family_id IN (SELECT my_family_ids()))
  WITH CHECK (family_id IN (SELECT my_family_ids()));

-- users: eu, os membros das minhas famílias, e (para o hermes) quem me autorizou.
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
CREATE POLICY users_self ON users
  USING (id = app_user_id()) WITH CHECK (id = app_user_id());
CREATE POLICY users_family_read ON users FOR SELECT
  USING (id IN (SELECT user_id FROM family_members WHERE family_id IN (SELECT my_family_ids())));
CREATE POLICY users_role_grant ON users FOR SELECT
  USING (id IN (SELECT role_granted_user_ids()));

-- profiles: a casa vê altura/sexo/nascimento (necessário para preparo e metas da família).
CREATE POLICY profiles_family_read ON profiles FOR SELECT
  USING (user_id IN (SELECT user_id FROM family_members WHERE family_id IN (SELECT my_family_ids())));

-- families / family_members
ALTER TABLE families ENABLE ROW LEVEL SECURITY;
CREATE POLICY families_member ON families FOR SELECT USING (id IN (SELECT my_family_ids()));
CREATE POLICY families_role_grant ON families FOR SELECT USING (id IN (SELECT role_granted_family_ids()));
CREATE POLICY families_create ON families FOR INSERT WITH CHECK (created_by_user_id = app_user_id());
CREATE POLICY families_admin_write ON families FOR UPDATE
  USING (id IN (SELECT family_id FROM family_members WHERE user_id = app_user_id() AND role = 'admin'));
CREATE POLICY families_admin_delete ON families FOR DELETE
  USING (id IN (SELECT family_id FROM family_members WHERE user_id = app_user_id() AND role = 'admin'));

ALTER TABLE family_members ENABLE ROW LEVEL SECURITY;
CREATE POLICY family_members_read ON family_members FOR SELECT
  USING (family_id IN (SELECT my_family_ids()) OR family_id IN (SELECT role_granted_family_ids()));
-- Entro eu mesmo (criador / aceite) ou um admin me adiciona.
CREATE POLICY family_members_insert ON family_members FOR INSERT
  WITH CHECK (
    user_id = app_user_id()
    OR family_id IN (SELECT family_id FROM family_members WHERE user_id = app_user_id() AND role = 'admin')
  );
-- Cada um controla o próprio share_diary; admin ajusta papéis.
CREATE POLICY family_members_update ON family_members FOR UPDATE
  USING (
    user_id = app_user_id()
    OR family_id IN (SELECT family_id FROM family_members WHERE user_id = app_user_id() AND role = 'admin')
  );
CREATE POLICY family_members_delete ON family_members FOR DELETE
  USING (
    user_id = app_user_id()
    OR family_id IN (SELECT family_id FROM family_members WHERE user_id = app_user_id() AND role = 'admin')
  );

-- db_role_grants: o usuário gerencia os seus; o papel enxerga os próprios.
ALTER TABLE db_role_grants ENABLE ROW LEVEL SECURITY;
CREATE POLICY db_role_grants_owner ON db_role_grants
  USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id());
CREATE POLICY db_role_grants_self_role ON db_role_grants FOR SELECT
  USING (role_name = current_user);

-- ---------------------------------------------------------------------------
-- Alimentos, porções, receitas (três camadas)
-- ---------------------------------------------------------------------------
ALTER TABLE food_groups ENABLE ROW LEVEL SECURITY;
CREATE POLICY food_groups_read ON food_groups FOR SELECT USING (true);

ALTER TABLE foods ENABLE ROW LEVEL SECURITY;
CREATE POLICY foods_global_read ON foods FOR SELECT USING (scope = 'global');
CREATE POLICY foods_owner ON foods
  USING (scope = 'user' AND user_id = app_user_id())
  WITH CHECK (scope = 'user' AND user_id = app_user_id());
CREATE POLICY foods_family ON foods
  USING (scope = 'family' AND family_id IN (SELECT my_family_ids()))
  WITH CHECK (scope = 'family' AND family_id IN (SELECT my_family_ids()));
CREATE POLICY foods_role_grant ON foods FOR SELECT
  USING (user_id IN (SELECT role_granted_user_ids()) OR family_id IN (SELECT role_granted_family_ids()));

ALTER TABLE food_portions ENABLE ROW LEVEL SECURITY;
-- vejo porções dos alimentos que vejo; escrevo só nas camadas casa/pessoal
CREATE POLICY food_portions_read ON food_portions FOR SELECT
  USING (food_id IN (SELECT id FROM foods));
CREATE POLICY food_portions_write ON food_portions FOR INSERT
  WITH CHECK (food_id IN (SELECT id FROM foods WHERE scope <> 'global'));
CREATE POLICY food_portions_update ON food_portions FOR UPDATE
  USING (food_id IN (SELECT id FROM foods WHERE scope <> 'global'));
CREATE POLICY food_portions_delete ON food_portions FOR DELETE
  USING (food_id IN (SELECT id FROM foods WHERE scope <> 'global'));

ALTER TABLE recipes ENABLE ROW LEVEL SECURITY;
CREATE POLICY recipes_owner ON recipes
  USING (scope = 'user' AND user_id = app_user_id())
  WITH CHECK (scope = 'user' AND user_id = app_user_id());
CREATE POLICY recipes_family ON recipes
  USING (scope = 'family' AND family_id IN (SELECT my_family_ids()))
  WITH CHECK (scope = 'family' AND family_id IN (SELECT my_family_ids()));
CREATE POLICY recipes_role_grant ON recipes FOR SELECT
  USING (user_id IN (SELECT role_granted_user_ids()) OR family_id IN (SELECT role_granted_family_ids()));

ALTER TABLE recipe_items ENABLE ROW LEVEL SECURITY;
CREATE POLICY recipe_items_all ON recipe_items
  USING (recipe_id IN (SELECT id FROM recipes))
  WITH CHECK (recipe_id IN (SELECT id FROM recipes));

-- ---------------------------------------------------------------------------
-- Exercícios (global + próprios) e filhos de rotinas / planos de preparo
-- ---------------------------------------------------------------------------
ALTER TABLE exercises ENABLE ROW LEVEL SECURITY;
CREATE POLICY exercises_global_read ON exercises FOR SELECT USING (scope = 'global');
CREATE POLICY exercises_owner ON exercises
  USING (scope = 'user' AND user_id = app_user_id())
  WITH CHECK (scope = 'user' AND user_id = app_user_id());
CREATE POLICY exercises_role_grant ON exercises FOR SELECT
  USING (user_id IN (SELECT role_granted_user_ids()));

ALTER TABLE routine_exercises ENABLE ROW LEVEL SECURITY;
CREATE POLICY routine_exercises_all ON routine_exercises
  USING (routine_id IN (SELECT id FROM routines))
  WITH CHECK (routine_id IN (SELECT id FROM routines));

ALTER TABLE prep_items ENABLE ROW LEVEL SECURITY;
CREATE POLICY prep_items_all ON prep_items
  USING (prep_plan_id IN (SELECT id FROM prep_plans))
  WITH CHECK (prep_plan_id IN (SELECT id FROM prep_plans));

ALTER TABLE shopping_items ENABLE ROW LEVEL SECURITY;
CREATE POLICY shopping_items_all ON shopping_items
  USING (prep_plan_id IN (SELECT id FROM prep_plans))
  WITH CHECK (prep_plan_id IN (SELECT id FROM prep_plans));

-- assets: dono. (Fotos nunca saem por listagem da casa.)
ALTER TABLE assets ENABLE ROW LEVEL SECURITY;
CREATE POLICY assets_owner ON assets
  USING (owner_user_id = app_user_id()) WITH CHECK (owner_user_id = app_user_id());

-- audit_log: leitura do dono (e do papel autorizado); escrita da API em nome do usuário.
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
CREATE POLICY audit_log_read ON audit_log FOR SELECT
  USING (user_id = app_user_id() OR user_id IN (SELECT role_granted_user_ids()));
CREATE POLICY audit_log_insert ON audit_log FOR INSERT
  WITH CHECK (user_id = app_user_id());

-- ---------------------------------------------------------------------------
-- Autenticação: consultas que acontecem ANTES de existir contexto de usuário.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_auth_lookup(p_email text)
RETURNS TABLE (id uuid, email text, password_hash text, name text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT id, email, password_hash, name FROM users WHERE lower(email) = lower(p_email)
$$;

CREATE OR REPLACE FUNCTION fn_agent_key_lookup(p_key_hash text)
RETURNS TABLE (id uuid, user_id uuid, name text, scopes text[], rate_limit int, revoked_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT id, user_id, name, scopes, rate_limit, revoked_at FROM agent_keys WHERE key_hash = p_key_hash
$$;

-- ---------------------------------------------------------------------------
-- Privilégios
-- ---------------------------------------------------------------------------
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO dieta_app, hermes;

-- API: tudo nas tabelas de domínio (RLS decide as linhas).
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO dieta_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO dieta_app;
REVOKE ALL ON schema_migrations FROM dieta_app;
-- Camada global é semente: a API não escreve nela (defesa em profundidade além da RLS).
REVOKE INSERT, UPDATE, DELETE ON food_groups FROM dieta_app;

-- Hermes: leitura nas tabelas de domínio (RLS via db_role_grants). Nunca escrita direta.
GRANT SELECT ON profiles, goal_periods, meal_slots, food_groups, foods, food_portions, recipes,
                recipe_items, plan_days, plan_items, week_assignments, diary_days, diary_entries,
                water_logs, weight_logs, measurements, exercises, routines, routine_exercises,
                workouts, workout_sets, cardio_entries, prep_plans, prep_items, shopping_items,
                audit_log, families, family_members, db_role_grants TO hermes;
GRANT SELECT (id, name, email, timezone, settings) ON users TO hermes;

-- Funções de contexto e auth: quem precisa chama.
GRANT EXECUTE ON FUNCTION app_user_id(), app_actor(), norm_text(text), my_family_ids(),
                          role_granted_user_ids(), role_granted_family_ids(), diary_shared_user_ids(),
                          can_act_for(uuid) TO dieta_app, hermes;
GRANT EXECUTE ON FUNCTION fn_auth_lookup(text), fn_agent_key_lookup(text) TO dieta_app;
REVOKE EXECUTE ON FUNCTION fn_auth_lookup(text), fn_agent_key_lookup(text) FROM PUBLIC, hermes;

-- Objetos criados em migrations futuras herdam os mesmos privilégios.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO dieta_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO dieta_app;
