-- Dieta — cadastro aberto: criar conta, esqueci minha senha, Google e excluir conta.
--
-- A API roda como `dieta_app`, sob RLS, e antes do login não há contexto de usuário.
-- Por isso criar conta, achar conta pelo Google e consumir token de redefinição são
-- funções SECURITY DEFINER no estilo de `fn_auth_lookup`, com GRANT só para `dieta_app`.

ALTER TABLE users ADD COLUMN google_sub TEXT;
CREATE UNIQUE INDEX users_google_sub_key ON users (google_sub) WHERE google_sub IS NOT NULL;

-- Tokens de redefinição de senha: só o hash fica guardado; uso único; 30 minutos.
-- RLS ligado e sem política: o papel da API nunca lê a tabela direto, só pelas funções.
CREATE TABLE password_reset_tokens (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  expires_at TIMESTAMPTZ NOT NULL,
  used_at    TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX password_reset_tokens_user_idx ON password_reset_tokens (user_id);
ALTER TABLE password_reset_tokens ENABLE ROW LEVEL SECURITY;

-- Cria a pessoa. E-mail repetido estoura unique_violation (a API devolve 409).
CREATE OR REPLACE FUNCTION fn_create_user(p_email text, p_password_hash text, p_name text, p_google_sub text DEFAULT NULL)
RETURNS TABLE (id uuid, email text, name text)
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = public AS $$
  INSERT INTO users (email, password_hash, name, google_sub)
  VALUES (lower(trim(p_email)), p_password_hash, trim(p_name), p_google_sub)
  RETURNING id, email, name
$$;

-- Entrar com Google: acha por google_sub; senão por e-mail (a API decide se vincula).
CREATE OR REPLACE FUNCTION fn_google_lookup(p_sub text, p_email text)
RETURNS TABLE (id uuid, email text, name text, google_sub text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT id, email, name, google_sub FROM users
   WHERE google_sub = p_sub OR lower(email) = lower(p_email)
   ORDER BY (google_sub = p_sub) DESC NULLS LAST
   LIMIT 1
$$;

CREATE OR REPLACE FUNCTION fn_link_google(p_user_id uuid, p_sub text) RETURNS void
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = public AS $$
  UPDATE users SET google_sub = p_sub WHERE id = p_user_id AND google_sub IS NULL
$$;

-- Esqueci minha senha: grava o token da conta com esse e-mail e devolve quem é, para o
-- envio. Sem conta, devolve zero linhas (a API responde 200 do mesmo jeito).
CREATE OR REPLACE FUNCTION fn_reset_create(p_email text, p_token_hash text, p_expires timestamptz)
RETURNS TABLE (id uuid, email text, name text)
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public AS $$
DECLARE
  u users%ROWTYPE;
BEGIN
  SELECT * INTO u FROM users WHERE lower(users.email) = lower(trim(p_email));
  IF NOT FOUND THEN
    RETURN;
  END IF;
  -- um pedido novo invalida os anteriores ainda abertos
  UPDATE password_reset_tokens SET used_at = now() WHERE user_id = u.id AND used_at IS NULL;
  INSERT INTO password_reset_tokens (user_id, token_hash, expires_at) VALUES (u.id, p_token_hash, p_expires);
  RETURN QUERY SELECT u.id, u.email, u.name;
END $$;

-- Troca a senha com o token (uso único, não expirado) e derruba todas as sessões.
-- Devolve o id da pessoa, ou nenhuma linha se o token não vale.
CREATE OR REPLACE FUNCTION fn_reset_consume(p_token_hash text, p_new_password_hash text)
RETURNS TABLE (id uuid)
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public AS $$
DECLARE
  v_user uuid;
BEGIN
  UPDATE password_reset_tokens t SET used_at = now()
   WHERE t.token_hash = p_token_hash AND t.used_at IS NULL AND t.expires_at > now()
  RETURNING t.user_id INTO v_user;
  IF v_user IS NULL THEN
    RETURN;
  END IF;
  UPDATE users SET password_hash = p_new_password_hash WHERE users.id = v_user;
  UPDATE refresh_tokens SET revoked_at = now() WHERE user_id = v_user AND revoked_at IS NULL;
  RETURN QUERY SELECT v_user;
END $$;

-- Excluir conta. Caminho seguro com a casa:
--   * a casa onde a pessoa é a única membra some junto (era só dela);
--   * a casa com outros membros continua: se a pessoa a criou, a autoria passa a outro
--     membro (um admin, ou o membro mais antigo, que vira admin se não houver admin);
--     a lista de preparo que ela gerou para a casa passa para esse membro também;
--   * os alimentos e receitas da casa têm user_id nulo, então não são dela e ficam.
-- As FKs sem CASCADE (families.created_by_user_id, family_members.invited_by_user_id)
-- são tratadas aqui; as que protegem refeições (RESTRICT) pedem a ordem explícita.
CREATE OR REPLACE FUNCTION fn_delete_account(p_user_id uuid) RETURNS void
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public AS $$
DECLARE
  f record;
  v_succ uuid;
BEGIN
  FOR f IN SELECT fm.family_id, fa.created_by_user_id
             FROM family_members fm JOIN families fa ON fa.id = fm.family_id
            WHERE fm.user_id = p_user_id
  LOOP
    SELECT user_id INTO v_succ FROM family_members
     WHERE family_id = f.family_id AND user_id <> p_user_id
     ORDER BY (role = 'admin') DESC, joined_at ASC LIMIT 1;
    IF v_succ IS NULL THEN
      DELETE FROM families WHERE id = f.family_id;   -- só ela: a casa vai junto
    ELSE
      IF NOT EXISTS (SELECT 1 FROM family_members
                      WHERE family_id = f.family_id AND user_id <> p_user_id AND role = 'admin') THEN
        UPDATE family_members SET role = 'admin' WHERE family_id = f.family_id AND user_id = v_succ;
      END IF;
      IF f.created_by_user_id = p_user_id THEN
        UPDATE families SET created_by_user_id = v_succ WHERE id = f.family_id;
      END IF;
      UPDATE prep_plans SET user_id = v_succ WHERE user_id = p_user_id AND family_id = f.family_id;
    END IF;
  END LOOP;

  UPDATE family_members SET invited_by_user_id = NULL WHERE invited_by_user_id = p_user_id;

  -- refeições protegem alimentos e receitas (RESTRICT): primeiro quem as referencia
  DELETE FROM diary_days WHERE user_id = p_user_id;
  DELETE FROM plan_days WHERE user_id = p_user_id;
  DELETE FROM prep_plans WHERE user_id = p_user_id;
  DELETE FROM recipes WHERE user_id = p_user_id;
  DELETE FROM users WHERE id = p_user_id;          -- o resto cai em cascata

  -- a auditoria guarda cópias dos dados da pessoa; sai junto
  DELETE FROM audit_log WHERE user_id = p_user_id;
END $$;

REVOKE EXECUTE ON FUNCTION fn_create_user(text, text, text, text), fn_google_lookup(text, text),
  fn_link_google(uuid, text), fn_reset_create(text, text, timestamptz), fn_reset_consume(text, text),
  fn_delete_account(uuid) FROM PUBLIC, hermes;
GRANT EXECUTE ON FUNCTION fn_create_user(text, text, text, text), fn_google_lookup(text, text),
  fn_link_google(uuid, text), fn_reset_create(text, text, timestamptz), fn_reset_consume(text, text),
  fn_delete_account(uuid) TO dieta_app;
