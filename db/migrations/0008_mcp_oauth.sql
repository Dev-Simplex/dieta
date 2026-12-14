-- Dieta — conector MCP remoto (claude.ai, ChatGPT, Claude Code): OAuth 2.1 sobre agent_keys.
--
-- O token de acesso do conector É uma chave de agente (tabela agent_keys), para aparecer em
-- Ajustes, Agentes e ser revogada por lá. Revogou, o token e o refresh param de valer.
-- Clientes registrados (RFC 7591) e códigos de autorização ficam em tabelas com RLS ligado e
-- sem política: o papel da API só chega nelas pelas funções SECURITY DEFINER abaixo.

ALTER TABLE agent_keys
  ADD COLUMN oauth_client_id    TEXT,
  ADD COLUMN expires_at         TIMESTAMPTZ,   -- validade do token de acesso (só chaves do conector)
  ADD COLUMN refresh_hash       TEXT UNIQUE,
  ADD COLUMN refresh_expires_at TIMESTAMPTZ;

CREATE TABLE oauth_clients (
  client_id  TEXT PRIMARY KEY,
  info       JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE oauth_clients ENABLE ROW LEVEL SECURITY;

CREATE TABLE oauth_codes (
  code_hash                        TEXT PRIMARY KEY,
  client_id                        TEXT NOT NULL,
  user_id                          UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  redirect_uri                     TEXT NOT NULL,
  redirect_uri_provided_explicitly BOOLEAN NOT NULL,
  code_challenge                   TEXT NOT NULL,
  resource                         TEXT,
  expires_at                       TIMESTAMPTZ NOT NULL,
  used_at                          TIMESTAMPTZ,
  created_at                       TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE oauth_codes ENABLE ROW LEVEL SECURITY;

-- Token de acesso expirado deixa de existir para quem consulta pela chave (vale também
-- para /agent/* com X-Agent-Key). Mesma assinatura: só o corpo muda.
CREATE OR REPLACE FUNCTION fn_agent_key_lookup(p_key_hash text)
RETURNS TABLE (id uuid, user_id uuid, name text, scopes text[], rate_limit int, revoked_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT id, user_id, name, scopes, rate_limit, revoked_at FROM agent_keys
   WHERE key_hash = p_key_hash AND (expires_at IS NULL OR expires_at > now())
$$;

CREATE OR REPLACE FUNCTION fn_oauth_client_put(p_id text, p_info jsonb) RETURNS void
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public AS $$
BEGIN
  -- registro é porta pública: cliente que nunca foi usado some em um dia
  DELETE FROM oauth_clients c
   WHERE c.created_at < now() - interval '1 day'
     AND NOT EXISTS (SELECT 1 FROM agent_keys k WHERE k.oauth_client_id = c.client_id)
     AND NOT EXISTS (SELECT 1 FROM oauth_codes o WHERE o.client_id = c.client_id);
  INSERT INTO oauth_clients (client_id, info) VALUES (p_id, p_info);
END $$;

CREATE OR REPLACE FUNCTION fn_oauth_client_get(p_id text) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT info FROM oauth_clients WHERE client_id = p_id
$$;

CREATE OR REPLACE FUNCTION fn_oauth_code_put(
  p_hash text, p_client text, p_user uuid, p_redirect text, p_explicit boolean,
  p_challenge text, p_resource text, p_expires timestamptz
) RETURNS void
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public AS $$
BEGIN
  DELETE FROM oauth_codes WHERE expires_at < now() - interval '1 day';
  INSERT INTO oauth_codes (code_hash, client_id, user_id, redirect_uri, redirect_uri_provided_explicitly,
                           code_challenge, resource, expires_at)
  VALUES (p_hash, p_client, p_user, p_redirect, p_explicit, p_challenge, p_resource, p_expires);
END $$;

-- Lê sem consumir (o SDK confere PKCE e cliente antes de trocar).
CREATE OR REPLACE FUNCTION fn_oauth_code_get(p_hash text)
RETURNS TABLE (client_id text, user_id uuid, redirect_uri text, redirect_uri_provided_explicitly boolean,
               code_challenge text, resource text, expires_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT client_id, user_id, redirect_uri, redirect_uri_provided_explicitly, code_challenge, resource, expires_at
    FROM oauth_codes WHERE code_hash = p_hash AND used_at IS NULL AND expires_at > now()
$$;

-- Consome de verdade: uso único, atômico. Devolve a pessoa, ou nada se já foi usado.
CREATE OR REPLACE FUNCTION fn_oauth_code_consume(p_hash text) RETURNS uuid
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = public AS $$
  UPDATE oauth_codes SET used_at = now()
   WHERE code_hash = p_hash AND used_at IS NULL AND expires_at > now()
  RETURNING user_id
$$;

CREATE OR REPLACE FUNCTION fn_oauth_refresh_lookup(p_hash text)
RETURNS TABLE (id uuid, user_id uuid, name text, scopes text[], oauth_client_id text,
               revoked_at timestamptz, refresh_expires_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT id, user_id, name, scopes, oauth_client_id, revoked_at, refresh_expires_at
    FROM agent_keys WHERE refresh_hash = p_hash
$$;

REVOKE EXECUTE ON FUNCTION fn_oauth_client_put(text, jsonb), fn_oauth_client_get(text),
  fn_oauth_code_put(text, text, uuid, text, boolean, text, text, timestamptz), fn_oauth_code_get(text),
  fn_oauth_code_consume(text), fn_oauth_refresh_lookup(text) FROM PUBLIC, hermes;
GRANT EXECUTE ON FUNCTION fn_oauth_client_put(text, jsonb), fn_oauth_client_get(text),
  fn_oauth_code_put(text, text, uuid, text, boolean, text, text, timestamptz), fn_oauth_code_get(text),
  fn_oauth_code_consume(text), fn_oauth_refresh_lookup(text) TO dieta_app;
