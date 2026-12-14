# Sementes (camada global, só leitura)

## TACO — `taco/taco_composicao.csv`

Tabela Brasileira de Composição de Alimentos, 4ª edição (NEPA/UNICAMP, 2011), normalizada pelo
projeto [brolesi/taco](https://github.com/brolesi/taco) (licença MIT, © 2026 Fabio Fogliarini Brolesi).
597 alimentos; todos os valores por **100 g de parte comestível**. Baixado em 2026-09-07 de
`data/processed/taco/taco_composicao.csv` (branch `main`).

Carregar (a partir de `api/`): `uv run python ../etl/seed_taco.py` — idempotente, faz upsert por `(source, external_id)`.

Conversões (ver `etl/seed_taco.py`):

| CSV | `foods` |
|---|---|
| `numero_alimento` | `external_id` (source `taco`) |
| `descricao` | `name` |
| `energia_kcal`, `carboidrato_g`, `proteina_g`, `lipideos_g` | `kcal`, `carb_g`, `protein_g`, `fat_g` (obrigatórios; vazio → 0 e nome em `extra.missing`) |
| `fibra_g`, `sodio_mg` | `fiber_g`, `sodium_mg` (vazio → NULL) |
| `preparo` | `state`: cru → raw; cozido/frito/grelhado/assado/refogado → cooked; torrado → dry; sem preparo → other |
| `categoria` | `category`; também decide `group_id` quando é inequívoco (carnes: ≥ 10 g de gordura → proteínas gordas) |
| demais colunas numéricas | `extra` (por 100 g) |

Valores especiais: `1e-05` é "traço" (fica ~0); vazio é "não analisado" (NULL, nunca zero em silêncio);
carboidrato negativo (calculado por diferença em alguns pescados) é zerado e o original fica em `extra.clamped`.

Resultado da carga de 2026-09-07: 597 alimentos, 537 com grupo, 362 com fibra, 587 com sódio,
15 com algum macro faltando, 4 com valor negativo zerado.

## POF — `taco/pof_medidas_caseiras.csv`

Medidas caseiras em gramas (Tabela de Medidas Referidas, POF 2008-2009/IBGE), do mesmo repositório.
11.801 linhas. **Ainda não carregada**: os códigos de alimento da POF não são os da TACO; ligar exige
casar por nome. Fica para quando `food_portions` da camada global fizer falta.

## Grupos de substituição

Vivem na migration `db/migrations/0003_food_groups.sql` (slugs fixos). Não editar pela API.
