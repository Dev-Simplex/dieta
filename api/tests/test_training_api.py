"""Treino em integração: rotina com progressão, sessão pré-preenchida e as ferramentas de treino do MCP.

Precisa do Postgres de DEV (`docker compose up -d` na raiz), como `test_conector.py`.
"""

from __future__ import annotations

import datetime
import itertools
import uuid

import httpx
import pytest

from app.main import app

from .test_conector import chama, conecta, nova_conta

_ips = itertools.count(100)


@pytest.fixture
async def client():
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        headers = {"X-Forwarded-For": f"10.9.{next(_ips)}.{uuid.uuid4().int % 250 + 1}"}
        async with httpx.AsyncClient(transport=transport, base_url="http://t", headers=headers) as c:
            yield c


async def test_rotina_guarda_progressao_e_sessao_nasce_pela_regra(client):
    _email, _tok, auth = await nova_conta(client)
    supino = (await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth)).json()[0]

    r = await client.post(
        "/training/routines",
        headers=auth,
        json={
            "name": "Treino A",
            "exercises": [
                {
                    "exercise_id": supino["id"],
                    "target_sets": 3,
                    "target_reps": 8,
                    "progression_type": "double",
                    "rep_min": 8,
                    "rep_max": 10,
                    "load_step_kg": 2.5,
                }
            ],
        },
    )
    assert r.status_code == 201, r.text
    rotina = r.json()
    assert rotina["exercises"][0]["progression_type"] == "double"
    assert rotina["exercises"][0]["rep_max"] == 10

    # faixa invertida é recusada
    ruim = await client.post(
        "/training/routines",
        headers=auth,
        json={"name": "X", "exercises": [{"exercise_id": supino["id"], "rep_min": 10, "rep_max": 8}]},
    )
    assert ruim.status_code == 422

    # ontem: fecha 3×10 com 60 kg (teto da faixa) → hoje a sessão nasce em 62,5 kg × 8
    ontem = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    w1 = (await client.post("/training/workouts", headers=auth, json={"routine_id": rotina["id"], "date": ontem})).json()
    assert len(w1["exercises"][0]["sets"]) == 3
    for serie in w1["exercises"][0]["sets"]:
        await client.patch(f"/training/sets/{serie['id']}", headers=auth, json={"reps": 10, "load_kg": 60, "done": True})
    await client.patch(f"/training/workouts/{w1['id']}", headers=auth, json={"ended": True})

    w2 = (await client.post("/training/workouts", headers=auth, json={"routine_id": rotina["id"]})).json()
    bloco = w2["exercises"][0]
    assert bloco["progression"]["action"] == "add_load"
    assert (bloco["progression"]["load_kg"], bloco["progression"]["reps"]) == (62.5, 8)
    assert (bloco["sets"][0]["load_kg"], bloco["sets"][0]["reps"]) == (62.5, 8)
    assert bloco["previous"] is not None


async def test_ferramentas_de_treino_do_mcp(client):
    email, _tok, _auth = await nova_conta(client)
    _, _, _, tok = await conecta(client, email)
    acesso = tok.json()["access_token"]

    err, txt = await chama(client, acesso, "search_exercises", {"query": "supino"})
    assert not err and "Supino" in txt

    err, txt = await chama(
        client,
        acesso,
        "save_routine",
        {
            "name": "Empurrar",
            "exercises": [
                {"exercise": "Supino reto com barra", "sets": 3, "reps": 8, "progression": "triple",
                 "rep_min": 8, "rep_max": 10, "set_min": 3, "set_max": 5},
                {"exercise": "Tríceps corda", "sets": 3, "reps": 12, "progression": "linear"},
            ],
        },
    )
    assert not err and "Rotina criada" in txt

    # mesmo nome troca os exercícios em vez de duplicar
    err, txt = await chama(
        client, acesso, "save_routine", {"name": "empurrar", "exercises": [{"exercise": "Tríceps corda"}]}
    )
    assert not err and "Rotina atualizada" in txt

    # exercício que não existe: nada é gravado e a resposta diz qual faltou
    err, txt = await chama(
        client, acesso, "save_routine", {"name": "Fantasma", "exercises": [{"exercise": "zzzxyzzy"}]}
    )
    assert not err and "zzzxyzzy" in txt and "Não gravei" in txt

    err, txt = await chama(client, acesso, "list_routines", {})
    assert not err and "Empurrar" in txt and "next_target" in txt and "Fantasma" not in txt

    err, _ = await chama(client, acesso, "log_workout", {"text": "tríceps corda 3x12 30"})
    assert not err
    err, txt = await chama(client, acesso, "get_training_progress", {"exercise": "tríceps corda"})
    assert not err and '"found":true' in txt and "next_target" in txt
    # rotina agora é só tríceps com progressão fixa: o texto traz a meta, com a carga de 30 kg
    assert "30" in txt


async def test_semente_de_exercicios_roda_duas_vezes_sem_duplicar(monkeypatch, capsys):
    import asyncpg

    from app.config import get_settings

    from .test_exercise_catalog import seed

    dsn = get_settings().admin_database_url
    monkeypatch.setattr(seed, "DSN", dsn)

    async def contagem() -> tuple[int, int]:
        conn = await asyncpg.connect(dsn)
        try:
            return (
                await conn.fetchval("SELECT count(*) FROM exercises WHERE scope = 'global'"),
                await conn.fetchval("SELECT count(*) FROM exercises WHERE source = 'exercisedb'"),
            )
        finally:
            await conn.close()

    await seed.main()
    depois_da_primeira = await contagem()
    await seed.main()
    assert await contagem() == depois_da_primeira
    assert depois_da_primeira[1] == 1318
    assert "0 novos" in capsys.readouterr().out.splitlines()[-1]


async def test_busca_de_exercicio_acha_por_nome_e_por_musculo(client):
    _email, _tok, auth = await nova_conta(client)

    async def busca(q: str) -> list[str]:
        r = await client.get("/training/exercises", params={"q": q}, headers=auth)
        assert r.status_code == 200, r.text
        return [e["name"] for e in r.json()]

    # os comuns de academia vêm antes das dezenas de variações
    assert set((await busca("supino"))[:4]) == {
        "Supino inclinado com barra",
        "Supino inclinado com halteres",
        "Supino reto com barra",
        "Supino reto com halteres",
    }
    # cada palavra filtra: não precisa estar junta no nome
    assert "Rosca alternada com halteres" in await busca("rosca halter")
    # pelo músculo, mesmo sem a palavra no nome
    assert "Elevação pélvica" in await busca("glúteo")
    assert "Barra fixa" in await busca("dorsal")
    # pelo nome original em inglês
    assert "Supino reto com barra" in await busca("barbell bench press")
    assert len(await busca("")) <= 100
