-- Dieta — um exercício global por nome.
--
-- A semente (`etl/seed_exercises.py`) faz upsert, e upsert precisa de uma trava:
-- sem índice único, `ON CONFLICT DO NOTHING` nunca conflita e rodar a semente duas
-- vezes duplicaria os 61 exercícios da camada global.
--
-- A comparação é por `name_norm` (minúsculas, sem acento), que é como a pessoa
-- procura: "Supino Reto" e "supino reto" são o mesmo exercício.
--
-- Só vale para a camada global. Exercício próprio pode repetir nome entre pessoas
-- diferentes — e a mesma pessoa pode ter um "Supino reto" seu ao lado do da base.

CREATE UNIQUE INDEX IF NOT EXISTS exercises_global_name_uniq
  ON exercises (name_norm)
  WHERE scope = 'global';
