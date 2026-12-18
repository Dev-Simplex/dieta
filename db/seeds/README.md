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

## ExerciseDB — `exercisedb/exercicios.csv`

Catálogo de exercícios do [ExerciseDB v1](https://github.com/hasaneyldrm/exercises-dataset), dados sob licença MIT
(© 2026 Hasan Emir Yıldırım, aviso em `NOTICE.md`). Gerado por `etl/build_exercisedb.py` a partir de
`data/exercises.json` do commit `7455efa`, baixado em 2026-12-15. São 1.324 registros, e 6 nomes repetidos ficam uma
vez só, com o menor id: **1.318 exercícios**. Imagens, GIFs e instruções **não** entram (as imagens são da Gym visual,
com licença própria).

Carregar (a partir de `api/`): `uv run python ../etl/seed_exercises.py`. A semente é idempotente e faz upsert por
`(source, external_id)`. Ela também carrega 4 exercícios que o ExerciseDB não tem (prancha, caminhada e duas de
mobilidade), com source `dieta`.

| CSV | `exercises` |
|---|---|
| `external_id` | `external_id` (source `exercisedb`) |
| `nome` | `name`: nome em português, **nosso**, traduzido por glossário fixo e revisado no PR |
| `name_en` | `name_en`: nome original, também pesquisável |
| `target` | `primary_muscle` em português e `muscle_group`, o grupo largo (peito, costas, pernas, ombros...) |
| `secondary_muscles` | `secondary_muscles` em português, sem repetir o principal |
| `equipment` | `equipment` em português |
| `body_part` + `name_en` | `kind`: cardio pela parte do corpo; alongamento, pose e círculos → mobility; o resto, strength |
| `comum` | `is_common`, também **nosso**: os 57 da lista curta antiga que têm equivalente |

As tabelas de tradução de músculo e equipamento ficam em `etl/seed_exercises.py`. Um termo novo sem tradução faz a
semente parar antes de gravar qualquer coisa.

Num banco que já tinha a lista curta antiga (61 exercícios), a primeira carga liga cada um ao item do catálogo de
mesmo nome. A linha continua a mesma, então rotinas e histórico não mudam. Esteira e levantamento terra mantêm o
equipamento e o grupo que já tinham.

Versão nova do ExerciseDB: rode `build_exercisedb.py` com o JSON novo. As colunas `nome` e `comum` são preservadas, e
os ids sem nome em português são listados.

## Grupos de substituição

Vivem na migration `db/migrations/0003_food_groups.sql` (slugs fixos). Não editar pela API.
