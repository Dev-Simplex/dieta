-- Dieta — torna o dump restaurável.
--
-- `norm_text` alimenta as colunas geradas `name_norm` (foods, recipes, exercises) e
-- os índices de busca. Ela chamava `unaccent(...)` sem qualificar o esquema.
--
-- Em uso normal isso funciona, porque o search_path inclui public. Mas o pg_restore
-- roda com `search_path = ''` por segurança: a chamada não resolvia, o CREATE TABLE
-- das três tabelas falhava, e com ele tudo que depende delas. O backup gerava um
-- arquivo íntegro que **não restaurava** — descoberto pelo teste de restauração em
-- banco vazio, em 12/09/2026, antes de existir dado de verdade.
--
-- Qualificar resolve sem mudar o resultado: os valores já gravados continuam iguais,
-- então as colunas geradas não precisam ser recalculadas.
CREATE OR REPLACE FUNCTION norm_text(p text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT lower(public.unaccent('public.unaccent'::regdictionary, coalesce(p, '')))
$$;
