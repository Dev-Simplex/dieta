"""Conta de demonstração com dados fictícios, para ver o Copiloto cheio. Só para DEV local.

    uv run python demo_copiloto.py             # hoje você se superou
    uv run python demo_copiloto.py abaixo      # hoje rendeu menos
    uv run python demo_copiloto.py folga       # hoje é descanso
    uv run python demo_copiloto.py faltou      # ontem tinha treino e não foi
    uv run python demo_copiloto.py sumido      # faz mais de uma semana sem treinar
    uv run python demo_copiloto.py apagar      # remove a conta de demonstração

Mexe apenas na conta demo@example.com; as outras contas ficam como estão.
"""

from __future__ import annotations

import asyncio
import secrets
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import asyncpg

from app.config import get_settings
from app.db import _init_conn
from app.deps import today_for_user
from app.routers.diary import abre_dia
from app.security import hash_password

EMAIL = "demo@example.com"
MODOS = ("superou", "abaixo", "folga", "faltou", "sumido", "apagar")
DIAS = [1, 3, 5]  # segunda, quarta e sexta
# nome no catálogo, carga no começo e carga agora
EXERCICIOS = [
    ("Supino reto com barra", 40, 60),
    ("Agachamento livre", 50, 90),
    ("Remada curvada com barra", 35, 55),
]


@dataclass(frozen=True)
class Sessao:
    dia: date
    cargas: tuple[Decimal, ...]
    reps: int


def sessoes(hoje: date, modo: str) -> list[Sessao]:
    """Treinos fictícios desde janeiro do ano passado, com a carga subindo aos poucos."""
    inicio = date(hoje.year - 1, 1, 1)
    segunda = hoje - timedelta(days=hoje.weekday())
    dias = []
    for n in range((hoje - inicio).days):
        dia = inicio + timedelta(days=n)
        if dia.isoweekday() not in DIAS:
            continue
        semana = dia.toordinal() // 7
        if dia == segunda - timedelta(days=7):
            continue  # a semana passada começou com uma falta
        if dia.year < hoje.year and semana % 2 == 0 and dia.isoweekday() == 5:
            continue  # no ano passado treinava menos
        if dia < hoje - timedelta(days=30) and semana % 3 == 0 and dia.isoweekday() == 3:
            continue
        if modo == "sumido" and dia > hoje - timedelta(days=10):
            continue
        if modo == "faltou" and dia == hoje - timedelta(days=1):
            continue
        dias.append(dia)

    total = (hoje - inicio).days or 1
    saida = []
    for dia in dias:
        parte = Decimal((dia - inicio).days) / total
        cargas = tuple((Decimal(de) + (ate - de) * parte).quantize(Decimal("1")) for _, de, ate in EXERCICIOS)
        saida.append(Sessao(dia, cargas, 10))
    if modo == "superou":
        saida.append(Sessao(hoje, tuple(Decimal(ate) + 5 for _, _, ate in EXERCICIOS), 10))
    elif modo == "abaixo":
        saida.append(Sessao(hoje, tuple(Decimal(ate) - 10 for _, _, ate in EXERCICIOS), 8))
    return saida


async def cria_conta(conn: asyncpg.Connection) -> tuple[str, str]:
    senha = f"demo-{secrets.token_hex(4)}"
    uid = await conn.fetchval(
        "INSERT INTO users (email, password_hash, name) VALUES ($1, $2, 'Demonstração') RETURNING id",
        EMAIL,
        hash_password(senha),
    )
    await conn.execute(
        "INSERT INTO profiles (user_id, sex, birth_date, height_cm) VALUES ($1, 'female', '1995-01-01', 170)",
        uid,
    )
    await conn.execute(
        "INSERT INTO goal_periods (user_id, starts_on, weight_kg, carb_pct, protein_pct, fat_pct)"
        " VALUES ($1, '2020-01-01', 70, 45, 30, 25)",
        uid,
    )
    await conn.execute(
        "INSERT INTO meal_slots (user_id, name, position, default_time)"
        " VALUES ($1, 'Café da manhã', 0, '07:00'), ($1, 'Almoço', 1, '12:00'), ($1, 'Jantar', 2, '19:30')",
        uid,
    )
    return uid, senha


async def preenche(conn: asyncpg.Connection, uid: str, modo: str) -> int:
    hoje = await today_for_user(conn, uid)
    ids = []
    for nome, _, _ in EXERCICIOS:
        eid = await conn.fetchval(
            "SELECT id FROM exercises WHERE scope = 'global' AND name = $1 AND archived_at IS NULL LIMIT 1",
            nome,
        )
        if eid is None:
            raise SystemExit(
                f"Exercício não encontrado no catálogo: {nome}. Rode etl/seed_exercises.py antes."
            )
        ids.append(eid)

    for tabela in (
        "workouts",
        "diary_days",
        "training_schedule_versions",
        "training_day_overrides",
        "training_attendance",
    ):
        await conn.execute(f"DELETE FROM {tabela} WHERE user_id = $1", uid)

    await conn.execute(
        "INSERT INTO training_schedule_versions (user_id, starts_on, weekdays) VALUES ($1, $2, $3)",
        uid,
        hoje - timedelta(days=60),
        DIAS,
    )
    if modo == "folga":
        await conn.execute(
            "INSERT INTO training_day_overrides (user_id, date, planned) VALUES ($1, $2, false)", uid, hoje
        )

    if modo == "faltou":
        await conn.execute(
            "INSERT INTO training_day_overrides (user_id, date, planned) VALUES ($1, $2, true)",
            uid,
            hoje - timedelta(days=1),
        )

    fuso = ZoneInfo(get_settings().timezone)
    lista = sessoes(hoje, modo)
    for s in lista:
        fim = datetime.now(fuso) if s.dia == hoje else datetime.combine(s.dia, time(19, 25), fuso)
        wid = await conn.fetchval(
            "INSERT INTO workouts (user_id, date, started_at, ended_at) VALUES ($1, $2, $3, $4) RETURNING id",
            uid,
            s.dia,
            fim - timedelta(minutes=55),
            fim,
        )
        await conn.executemany(
            "INSERT INTO workout_sets (workout_id, user_id, exercise_id, set_no, reps, load_kg, done)"
            " VALUES ($1, $2, $3, $4, $5, $6, true)",
            [
                (wid, uid, eid, n, s.reps, carga)
                for eid, carga in zip(ids, s.cargas, strict=True)
                for n in (1, 2, 3)
            ],
        )

    comida = await conn.fetchval("SELECT id FROM foods WHERE scope = 'global' ORDER BY name LIMIT 1")
    slot = await conn.fetchval("SELECT id FROM meal_slots WHERE user_id = $1 ORDER BY position LIMIT 1", uid)
    if comida is not None:
        for n in range(60):
            dia = hoje - timedelta(days=n)
            if n % 5 == 4:
                continue
            aberto = await abre_dia(conn, uid, dia, "")
            await conn.execute(
                "INSERT INTO diary_entries (diary_day_id, user_id, slot_id, food_id, consumed_grams, status)"
                " VALUES ($1, $2, $3, $4, 100, 'extra')",
                aberto["id"],
                uid,
                slot,
                comida,
            )
    return len(lista)


async def main(modo: str) -> None:
    dsn = get_settings().admin_database_url
    if urlsplit(dsn).hostname not in ("localhost", "127.0.0.1"):
        raise SystemExit("Só roda no banco local (localhost).")
    conn = await asyncpg.connect(dsn)
    try:
        await _init_conn(conn)
        async with conn.transaction():
            await conn.execute("SELECT set_config('app.actor', 'system:demo', true)")
            uid = await conn.fetchval("SELECT id FROM users WHERE lower(email) = $1", EMAIL)
            if modo == "apagar":
                if uid is not None:
                    await conn.execute("SELECT fn_delete_account($1)", uid)
                resultado = "Conta de demonstração removida."
            else:
                senha = None
                if uid is None:
                    uid, senha = await cria_conta(conn)
                total = await preenche(conn, uid, modo)
                resultado = f"Pronto: {total} treinos fictícios, modo '{modo}'.\nE-mail: {EMAIL}\n"
                resultado += f"Senha:  {senha}" if senha else "Senha:  a mesma de antes"
    finally:
        await conn.close()
    print(resultado)


if __name__ == "__main__":
    escolhido = sys.argv[1] if len(sys.argv) > 1 else "superou"
    if escolhido not in MODOS:
        raise SystemExit(f"Use um destes: {', '.join(MODOS)}")
    asyncio.run(main(escolhido))
