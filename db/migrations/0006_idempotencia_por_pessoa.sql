-- Dieta — idempotência é de quem chama, não só do agente.
--
-- A tabela nasceu com PRIMARY KEY (agent_key_id, key) e `agent_key_id NOT NULL`.
-- Só que `/agent/*` aceita também a própria pessoa logada (para testar pelo app ou
-- por script), e nesse caminho não há chave de agente: a promessa de que "a mesma
-- mensagem duas vezes não duplica" simplesmente não valia — descoberto ao exercitar
-- o commit duas vezes com o mesmo Idempotency-Key, que gravou duas vezes.
--
-- A chave passa a ser (user_id, key): a garantia é da pessoa dona do registro,
-- independentemente de quem bateu na porta. `agent_key_id` continua gravado quando
-- existir, para a auditoria saber por qual chave o Hermes escreveu.

ALTER TABLE idempotency_keys DROP CONSTRAINT IF EXISTS idempotency_keys_pkey;
ALTER TABLE idempotency_keys ALTER COLUMN agent_key_id DROP NOT NULL;
ALTER TABLE idempotency_keys ADD CONSTRAINT idempotency_keys_pkey PRIMARY KEY (user_id, key);
