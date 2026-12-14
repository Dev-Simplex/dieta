"""Semente de exercícios (camada global, só leitura).

Lista curta e de academia comum — o que uma casa realmente usa, com o
nome que se fala em português. Exercício próprio entra pela tela, na camada `user`.

Rodar a partir de `api/`:  uv run python ../etl/seed_exercises.py
Idempotente: faz upsert por (scope='global', name).
"""

from __future__ import annotations

import asyncio
import os

import asyncpg

# Igual ao seed_taco: a conexão vem do ambiente. Dentro do contêiner este arquivo é
# montado sozinho em /etl, sem o pacote `app` ao lado — importar a config de lá
# quebraria a semente justamente em produção.
DSN = os.environ.get("ADMIN_DATABASE_URL") or os.environ.get(
    "DATABASE_URL", "postgresql://dieta:dieta_dev@localhost:5442/dieta"
)

# (nome, grupo muscular, equipamento, tipo)
EXERCICIOS: list[tuple[str, str, str, str]] = [
    # peito
    ("Supino reto com barra", "peito", "barra", "strength"),
    ("Supino inclinado com barra", "peito", "barra", "strength"),
    ("Supino reto com halteres", "peito", "halteres", "strength"),
    ("Supino inclinado com halteres", "peito", "halteres", "strength"),
    ("Crucifixo com halteres", "peito", "halteres", "strength"),
    ("Crossover na polia", "peito", "polia", "strength"),
    ("Peck deck", "peito", "máquina", "strength"),
    ("Flexão de braço", "peito", "peso do corpo", "strength"),
    # costas
    ("Barra fixa", "costas", "peso do corpo", "strength"),
    ("Puxada frente na polia", "costas", "polia", "strength"),
    ("Puxada supinada na polia", "costas", "polia", "strength"),
    ("Remada curvada com barra", "costas", "barra", "strength"),
    ("Remada unilateral com halter", "costas", "halteres", "strength"),
    ("Remada baixa na polia", "costas", "polia", "strength"),
    ("Remada cavalinho", "costas", "barra", "strength"),
    ("Pullover na polia", "costas", "polia", "strength"),
    ("Levantamento terra", "costas", "barra", "strength"),
    # pernas
    ("Agachamento livre", "pernas", "barra", "strength"),
    ("Agachamento no Smith", "pernas", "máquina", "strength"),
    ("Leg press 45", "pernas", "máquina", "strength"),
    ("Cadeira extensora", "pernas", "máquina", "strength"),
    ("Mesa flexora", "pernas", "máquina", "strength"),
    ("Cadeira flexora", "pernas", "máquina", "strength"),
    ("Stiff com barra", "pernas", "barra", "strength"),
    ("Afundo com halteres", "pernas", "halteres", "strength"),
    ("Búlgaro com halteres", "pernas", "halteres", "strength"),
    ("Elevação pélvica", "pernas", "barra", "strength"),
    ("Cadeira abdutora", "pernas", "máquina", "strength"),
    ("Cadeira adutora", "pernas", "máquina", "strength"),
    ("Panturrilha em pé", "pernas", "máquina", "strength"),
    ("Panturrilha sentado", "pernas", "máquina", "strength"),
    # ombros
    ("Desenvolvimento com halteres", "ombros", "halteres", "strength"),
    ("Desenvolvimento com barra", "ombros", "barra", "strength"),
    ("Elevação lateral", "ombros", "halteres", "strength"),
    ("Elevação frontal", "ombros", "halteres", "strength"),
    ("Crucifixo inverso", "ombros", "halteres", "strength"),
    ("Encolhimento de ombros", "ombros", "halteres", "strength"),
    ("Face pull na polia", "ombros", "polia", "strength"),
    # braços
    ("Rosca direta com barra", "bíceps", "barra", "strength"),
    ("Rosca alternada com halteres", "bíceps", "halteres", "strength"),
    ("Rosca martelo", "bíceps", "halteres", "strength"),
    ("Rosca scott", "bíceps", "barra", "strength"),
    ("Tríceps na polia com barra", "tríceps", "polia", "strength"),
    ("Tríceps corda", "tríceps", "polia", "strength"),
    ("Tríceps testa", "tríceps", "barra", "strength"),
    ("Mergulho no banco", "tríceps", "peso do corpo", "strength"),
    ("Tríceps francês com halter", "tríceps", "halteres", "strength"),
    # core
    ("Abdominal supra", "abdômen", "peso do corpo", "strength"),
    ("Abdominal infra", "abdômen", "peso do corpo", "strength"),
    ("Prancha", "abdômen", "peso do corpo", "strength"),
    ("Abdominal na polia", "abdômen", "polia", "strength"),
    ("Elevação de pernas suspenso", "abdômen", "peso do corpo", "strength"),
    # cardio
    ("Esteira", "cardio", "esteira", "cardio"),
    ("Bicicleta ergométrica", "cardio", "bicicleta", "cardio"),
    ("Elíptico", "cardio", "elíptico", "cardio"),
    ("Escada", "cardio", "escada", "cardio"),
    ("Corrida na rua", "cardio", "nenhum", "cardio"),
    ("Caminhada", "cardio", "nenhum", "cardio"),
    # mobilidade
    ("Alongamento de posterior", "mobilidade", "nenhum", "mobility"),
    ("Mobilidade de quadril", "mobilidade", "nenhum", "mobility"),
    ("Mobilidade de ombro", "mobilidade", "nenhum", "mobility"),
]


async def main() -> None:
    conn = await asyncpg.connect(DSN)
    await conn.execute("SELECT set_config('app.actor', 'system:seed', false)")
    try:
        novos = 0
        for nome, grupo, equip, tipo in EXERCICIOS:
            r = await conn.fetchval(
                """
                INSERT INTO exercises (scope, user_id, name, muscle_group, equipment, kind)
                VALUES ('global', NULL, $1, $2, $3, $4)
                ON CONFLICT (name_norm) WHERE scope = 'global' DO NOTHING
                RETURNING id
                """,
                nome,
                grupo,
                equip,
                tipo,
            )
            if r:
                novos += 1
            else:
                await conn.execute(
                    "UPDATE exercises SET muscle_group = $2, equipment = $3, kind = $4, updated_at = now()"
                    " WHERE scope = 'global' AND name = $1",
                    nome,
                    grupo,
                    equip,
                    tipo,
                )
        total = await conn.fetchval("SELECT count(*) FROM exercises WHERE scope = 'global'")
        print(f"exercícios globais: {total} (novos nesta rodada: {novos})")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
