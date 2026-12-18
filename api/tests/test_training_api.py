"""Treino em integração: rotina com progressão, sessão pré-preenchida e as ferramentas de treino do MCP.

Precisa do Postgres de DEV (`docker compose up -d` na raiz), como `test_conector.py`.
"""

from __future__ import annotations

import datetime
import itertools
import uuid

import httpx
import pytest

from app.deps import today_local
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
    supino = (
        await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth)
    ).json()[0]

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
    ontem = (today_local() - datetime.timedelta(days=1)).isoformat()
    w1 = (
        await client.post(
            "/training/workouts", headers=auth, json={"routine_id": rotina["id"], "date": ontem}
        )
    ).json()
    assert len(w1["exercises"][0]["sets"]) == 3
    started_calendar = (
        await client.get(
            "/training/calendar", headers=auth, params={"year": int(ontem[:4]), "month": int(ontem[5:7])}
        )
    ).json()
    started_day = next(day for day in started_calendar["days"] if day["date"] == ontem)
    assert started_day["status"] == "rest" and not started_day["workout"]
    for serie in w1["exercises"][0]["sets"]:
        await client.patch(
            f"/training/sets/{serie['id']}", headers=auth, json={"reps": 10, "load_kg": 60, "done": True}
        )
    active_calendar = (
        await client.get(
            "/training/calendar", headers=auth, params={"year": int(ontem[:4]), "month": int(ontem[5:7])}
        )
    ).json()
    active_day = next(day for day in active_calendar["days"] if day["date"] == ontem)
    assert active_day["status"] == "done" and active_day["workout"]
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
                {
                    "exercise": "Supino reto com barra",
                    "sets": 3,
                    "reps": 8,
                    "progression": "triple",
                    "rep_min": 8,
                    "rep_max": 10,
                    "set_min": 3,
                    "set_max": 5,
                },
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


async def test_calendario_presenca_manual_automatica_e_isolamento(client):
    _email, _token, auth = await nova_conta(client)
    today = today_local()
    tomorrow = today + datetime.timedelta(days=1)
    yesterday = today - datetime.timedelta(days=1)

    schedule = await client.put(
        "/training/calendar/schedule", headers=auth, json={"weekdays": [today.isoweekday()]}
    )
    assert schedule.status_code == 200, schedule.text
    assert schedule.json()["effective_from"] == today.isoformat()
    assert (
        await client.put("/training/calendar/schedule", headers=auth, json={"weekdays": [1, 1]})
    ).status_code == 422

    calendar = (
        await client.get(
            "/training/calendar", headers=auth, params={"year": today.year, "month": today.month}
        )
    ).json()
    current_day = next(day for day in calendar["days"] if day["date"] == today.isoformat())
    assert current_day["status"] == "pending"

    assert (
        await client.put(f"/training/calendar/{tomorrow}/attendance", headers=auth, json={"attended": True})
    ).status_code == 422
    assert (
        await client.put(f"/training/calendar/{yesterday}/planned", headers=auth, json={"planned": True})
    ).status_code == 422

    marked = await client.put(f"/training/calendar/{today}/attendance", headers=auth, json={"attended": True})
    assert marked.status_code == 200 and marked.json() == {"manual": True, "attended": True}
    assert (
        await client.put(f"/training/calendar/{today}/attendance", headers=auth, json={"attended": True})
    ).status_code == 200  # repetir não duplica
    summary = (await client.get("/training/calendar/summary", headers=auth)).json()
    assert summary["week"]["visits"] == 0
    assert summary["month"]["planned_done"] == 0
    assert summary["year"]["visits"] == 0
    current = (
        await client.get(
            "/training/calendar", headers=auth, params={"year": today.year, "month": today.month}
        )
    ).json()
    current_day = next(day for day in current["days"] if day["date"] == today.isoformat())
    assert current_day["status"] == "pending" and current_day["manual"]

    other_email, _, other_auth = await nova_conta(client)
    assert other_email
    other_summary = (await client.get("/training/calendar/summary", headers=other_auth)).json()
    assert other_summary["week"]["visits"] == 0

    workout = await client.post("/training/workouts", headers=auth, json={"date": today.isoformat()})
    assert workout.status_code == 201, workout.text
    finished = await client.patch(
        f"/training/workouts/{workout.json()['id']}", headers=auth, json={"ended": True}
    )
    assert finished.status_code == 200, finished.text
    second = await client.post("/training/workouts", headers=auth, json={"date": today.isoformat()})
    assert second.status_code == 201, second.text
    assert (
        await client.patch(f"/training/workouts/{second.json()['id']}", headers=auth, json={"ended": True})
    ).status_code == 200
    cleared = await client.put(
        f"/training/calendar/{today}/attendance", headers=auth, json={"attended": False}
    )
    assert cleared.status_code == 200 and cleared.json() == {"manual": False, "attended": True}
    assert (await client.get("/training/calendar/summary", headers=auth)).json()["week"]["visits"] == 0
    current = (
        await client.get(
            "/training/calendar", headers=auth, params={"year": today.year, "month": today.month}
        )
    ).json()
    current_day = next(day for day in current["days"] if day["date"] == today.isoformat())
    assert current_day["status"] == "pending" and current_day["workout"]

    changed = await client.put(
        "/training/calendar/schedule", headers=auth, json={"weekdays": [tomorrow.isoweekday()]}
    )
    assert changed.status_code == 200 and changed.json()["effective_from"] == tomorrow.isoformat()
    calendar = (
        await client.get(
            "/training/calendar", headers=auth, params={"year": today.year, "month": today.month}
        )
    ).json()
    assert next(day for day in calendar["days"] if day["date"] == today.isoformat())["planned"]
    override = await client.put(
        f"/training/calendar/{tomorrow}/planned", headers=auth, json={"planned": False}
    )
    assert override.status_code == 200
    future_calendar = (
        await client.get(
            "/training/calendar", headers=auth, params={"year": tomorrow.year, "month": tomorrow.month}
        )
    ).json()
    assert (
        next(day for day in future_calendar["days"] if day["date"] == tomorrow.isoformat())["status"]
        == "rest"
    )
    assert (await client.delete(f"/training/calendar/{tomorrow}/planned", headers=auth)).status_code == 200
    future_calendar = (
        await client.get(
            "/training/calendar", headers=auth, params={"year": tomorrow.year, "month": tomorrow.month}
        )
    ).json()
    assert (
        next(day for day in future_calendar["days"] if day["date"] == tomorrow.isoformat())["status"]
        == "pending"
    )


async def test_fuso_do_calendario_pode_ser_ajustado_pela_pessoa(client):
    _email, _token, auth = await nova_conta(client)
    current = await client.get("/auth/timezone", headers=auth)
    assert current.status_code == 200 and current.json() == {"timezone": "America/Cuiaba"}

    invalid = await client.patch("/auth/timezone", headers=auth, json={"timezone": "fuso-inexistente"})
    assert invalid.status_code == 422
    changed = await client.patch("/auth/timezone", headers=auth, json={"timezone": "Europe/London"})
    assert changed.status_code == 200 and changed.json() == {"timezone": "Europe/London"}
    assert (await client.get("/auth/timezone", headers=auth)).json() == {"timezone": "Europe/London"}

    _other_email, _other_token, other_auth = await nova_conta(client)
    assert (await client.get("/auth/timezone", headers=other_auth)).json() == {"timezone": "America/Cuiaba"}
