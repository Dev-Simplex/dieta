"""Semente de exercícios (camada global, só leitura).

Carrega o catálogo do ExerciseDB v1 (`db/seeds/exercisedb/exercicios.csv`, licença MIT,
ver `NOTICE.md`) com o nome em português, mais um complemento curto do próprio Dieta com
o que o ExerciseDB não tem (prancha, caminhada, mobilidade). Exercício próprio entra pela
tela, na camada `user`.

Rodar a partir de `api/`:  uv run python ../etl/seed_exercises.py

Idempotente: faz upsert por (source, external_id). Num banco que já tinha a lista curta
antiga, o exercício global de mesmo nome é ligado ao do catálogo na primeira rodada: a
linha é a mesma, então rotinas e histórico continuam apontando para ela.

O CSV traz os campos do ExerciseDB em inglês (parte do corpo, músculo alvo, músculos
secundários, equipamento); a tradução deles é feita aqui, por tabela fixa. Termo novo
sem tradução para a semente antes de gravar qualquer coisa.
"""

from __future__ import annotations

import asyncio
import csv
import os
from pathlib import Path

import asyncpg

# Igual ao seed_taco: a conexão vem do ambiente. Dentro do contêiner este arquivo é
# montado sozinho em /etl, sem o pacote `app` ao lado — importar a config de lá
# quebraria a semente justamente em produção.
DSN = os.environ.get("ADMIN_DATABASE_URL") or os.environ.get(
    "DATABASE_URL", "postgresql://dieta:dieta_dev@localhost:5442/dieta"
)
# Em produção o diretório vem montado no contêiner (SEEDS_DIR=/seeds); no PC é o do repositório.
SEEDS = Path(os.environ.get("SEEDS_DIR") or (Path(__file__).resolve().parents[1] / "db" / "seeds"))
CSV_PATH = SEEDS / "exercisedb" / "exercicios.csv"

FONTE = "exercisedb"

# músculo alvo do ExerciseDB → grupo largo do app (o que o resumo de volume da semana soma)
GRUPO_POR_ALVO: dict[str, str] = {
    "abs": "abdômen",
    "pectorals": "peito",
    "serratus anterior": "peito",
    "biceps": "bíceps",
    "triceps": "tríceps",
    "forearms": "antebraço",
    "delts": "ombros",
    "traps": "ombros",
    "upper back": "costas",
    "lats": "costas",
    "spine": "costas",
    "glutes": "pernas",
    "quads": "pernas",
    "hamstrings": "pernas",
    "calves": "pernas",
    "adductors": "pernas",
    "abductors": "pernas",
    "cardiovascular system": "cardio",
    "levator scapulae": "pescoço",
}

# músculo (alvo ou secundário) → nome em português. "dorsal" no singular, porque é como
# se procura ("treino de dorsal") e "dorsal" não está contido em "dorsais".
MUSCULO: dict[str, str] = {
    "abs": "abdômen",
    "abdominals": "abdômen",
    "lower abs": "abdômen inferior",
    "obliques": "oblíquos",
    "core": "core",
    "pectorals": "peitoral",
    "chest": "peitoral",
    "upper chest": "peitoral superior",
    "serratus anterior": "serrátil anterior",
    "biceps": "bíceps",
    "brachialis": "braquial",
    "triceps": "tríceps",
    "forearms": "antebraços",
    "wrist flexors": "flexores do punho",
    "wrist extensors": "extensores do punho",
    "wrists": "punhos",
    "hands": "mãos",
    "grip muscles": "pegada",
    "delts": "deltoides",
    "deltoids": "deltoides",
    "shoulders": "ombros",
    "rear deltoids": "deltoide posterior",
    "rotator cuff": "manguito rotador",
    "traps": "trapézio",
    "trapezius": "trapézio",
    "upper back": "parte superior das costas",
    "back": "costas",
    "rhomboids": "romboides",
    "lats": "dorsal",
    "latissimus dorsi": "dorsal",
    "spine": "lombar",
    "lower back": "lombar",
    "glutes": "glúteos",
    "hip flexors": "flexores do quadril",
    "groin": "virilha",
    "adductors": "adutores",
    "inner thighs": "parte interna da coxa",
    "abductors": "abdutores",
    "quads": "quadríceps",
    "quadriceps": "quadríceps",
    "hamstrings": "posteriores da coxa",
    "calves": "panturrilhas",
    "soleus": "sóleo",
    "shins": "canelas",
    "ankles": "tornozelos",
    "ankle stabilizers": "estabilizadores do tornozelo",
    "feet": "pés",
    "cardiovascular system": "sistema cardiovascular",
    "levator scapulae": "levantador da escápula",
    "sternocleidomastoid": "esternocleidomastoideo",
}

EQUIPAMENTO: dict[str, str] = {
    "body weight": "peso do corpo",
    "assisted": "assistido",
    "weighted": "peso extra",
    "dumbbell": "halteres",
    "barbell": "barra",
    "ez barbell": "barra W",
    "olympic barbell": "barra olímpica",
    "trap bar": "barra hexagonal",
    "cable": "polia",
    "leverage machine": "máquina",
    "sled machine": "máquina",
    "smith machine": "Smith",
    "kettlebell": "kettlebell",
    "band": "elástico",
    "resistance band": "elástico",
    "stability ball": "bola suíça",
    "bosu ball": "bosu",
    "medicine ball": "medicine ball",
    "rope": "corda",
    "roller": "rolo",
    "wheel roller": "roda abdominal",
    "hammer": "marreta",
    "tire": "pneu",
    "stationary bike": "bicicleta",
    "elliptical machine": "elíptico",
    "stepmill machine": "escada",
    "skierg machine": "SkiErg",
    "upper body ergometer": "ergômetro de braço",
}

# Onde o ExerciseDB pioraria um exercício da lista curta antiga, vale o que já estava:
# a esteira tem equipamento, e o terra continua em costas (senão o volume das semanas
# passadas mudaria de grupo).
AJUSTES: dict[str, dict[str, str]] = {
    "0684": {"equipment": "esteira"},  # Esteira
    "0032": {"muscle_group": "costas"},  # Levantamento terra
}

# Alongamento e mobilidade não têm parte do corpo própria no ExerciseDB: vêm pelo nome.
MARCAS_DE_MOBILIDADE = ("stretch", " pose", "circles")

# O que a lista curta antiga tinha e o ExerciseDB não tem. Fonte "dieta", chave fixa.
# (chave, nome, grupo, músculo principal, equipamento, tipo)
COMPLEMENTO: list[tuple[str, str, str, str | None, str, str]] = [
    ("prancha", "Prancha", "abdômen", "abdômen", "peso do corpo", "strength"),
    ("caminhada", "Caminhada", "cardio", "sistema cardiovascular", "nenhum", "cardio"),
    ("mobilidade-quadril", "Mobilidade de quadril", "mobilidade", None, "nenhum", "mobility"),
    ("mobilidade-ombro", "Mobilidade de ombro", "mobilidade", None, "nenhum", "mobility"),
]


def tipo(body_part: str, name_en: str) -> str:
    if body_part == "cardio":
        return "cardio"
    if any(m in name_en for m in MARCAS_DE_MOBILIDADE):
        return "mobility"
    return "strength"


def _traduz(tabela: dict[str, str], termo: str, campo: str) -> str:
    try:
        return tabela[termo]
    except KeyError:
        raise ValueError(f"{campo} sem tradução: {termo!r} (acrescente em etl/seed_exercises.py)") from None


def exercicio(linha: dict[str, str]) -> dict:
    """Uma linha do CSV → os campos de `exercises`, já em português."""
    principal = _traduz(MUSCULO, linha["target"], "músculo")
    secundarios: list[str] = []
    for m in filter(None, linha["secondary_muscles"].split("|")):
        pt = _traduz(MUSCULO, m, "músculo")
        if pt != principal and pt not in secundarios:
            secundarios.append(pt)
    return {
        "source": FONTE,
        "external_id": linha["external_id"],
        "name": linha["nome"].strip(),
        "name_en": linha["name_en"],
        "muscle_group": _traduz(GRUPO_POR_ALVO, linha["target"], "músculo alvo"),
        "primary_muscle": principal,
        "secondary_muscles": secundarios,
        "equipment": _traduz(EQUIPAMENTO, linha["equipment"], "equipamento"),
        "kind": tipo(linha["body_part"], linha["name_en"]),
        "is_common": linha["comum"] == "1",
    } | AJUSTES.get(linha["external_id"], {})


def complemento() -> list[dict]:
    return [
        {
            "source": "dieta",
            "external_id": chave,
            "name": nome,
            "name_en": None,
            "muscle_group": grupo,
            "primary_muscle": principal,
            "secondary_muscles": [],
            "equipment": equip,
            "kind": kind,
            "is_common": True,
        }
        for chave, nome, grupo, principal, equip, kind in COMPLEMENTO
    ]


def catalogo(path: Path = CSV_PATH) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return [exercicio(linha) for linha in csv.DictReader(f)] + complemento()


CAMPOS = (
    "name = $3, name_en = $4, muscle_group = $5, primary_muscle = $6, secondary_muscles = $7,"
    " equipment = $8, kind = $9, is_common = $10, updated_at = now()"
)


async def main() -> None:
    itens = catalogo()  # traduz tudo antes de abrir o banco: termo sem tradução não grava nada
    conn = await asyncpg.connect(DSN)
    await conn.execute("SELECT set_config('app.actor', 'system:seed', false)")
    try:
        novos = ligados = atualizados = 0
        async with conn.transaction():
            for e in itens:
                valores = (
                    e["source"],
                    e["external_id"],
                    e["name"],
                    e["name_en"],
                    e["muscle_group"],
                    e["primary_muscle"],
                    e["secondary_muscles"],
                    e["equipment"],
                    e["kind"],
                    e["is_common"],
                )
                if await conn.fetchval(
                    f"UPDATE exercises SET {CAMPOS} WHERE source = $1 AND external_id = $2 RETURNING id",
                    *valores,
                ):
                    atualizados += 1
                    continue
                # lista curta antiga: mesmo nome na camada global, ainda sem fonte → vira este
                if await conn.fetchval(
                    f"UPDATE exercises SET source = $1, external_id = $2, {CAMPOS}"
                    " WHERE scope = 'global' AND external_id IS NULL AND name_norm = norm_text($3)"
                    " RETURNING id",
                    *valores,
                ):
                    ligados += 1
                    continue
                await conn.execute(
                    "INSERT INTO exercises (scope, user_id, source, external_id, name, name_en, muscle_group,"
                    " primary_muscle, secondary_muscles, equipment, kind, is_common)"
                    " VALUES ('global', NULL, $1, $2, $3, $4, $5, $6, $7, $8, $9, $10)",
                    *valores,
                )
                novos += 1
        total = await conn.fetchval("SELECT count(*) FROM exercises WHERE scope = 'global'")
        print(
            f"exercícios globais: {total} (nesta rodada: {novos} novos,"
            f" {ligados} ligados à lista antiga, {atualizados} atualizados)"
        )
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
