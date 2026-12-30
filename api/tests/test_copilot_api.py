"""Copiloto HTTP integration; run on a PC with the development database."""

from __future__ import annotations

import itertools
import uuid
from datetime import timedelta

import httpx
import pytest

from app.deps import today_local
from app.main import app

from .test_conector import nova_conta

_ips = itertools.count(150)


@pytest.fixture
async def client():
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        headers = {"X-Forwarded-For": f"10.10.{next(_ips)}.{uuid.uuid4().int % 250 + 1}"}
        async with httpx.AsyncClient(transport=transport, base_url="http://t", headers=headers) as c:
            yield c


async def _done_set(client, auth, exercise_id, day, load):
    workout = await client.post("/training/workouts", headers=auth, json={"date": day.isoformat()})
    assert workout.status_code == 201, workout.text
    created = await client.post(
        f"/training/workouts/{workout.json()['id']}/sets",
        headers=auth,
        json={"exercise_id": exercise_id, "reps": 8, "load_kg": load, "done": True},
    )
    assert created.status_code == 201, created.text
    finished = await client.patch(
        f"/training/workouts/{workout.json()['id']}", headers=auth, json={"ended": True}
    )
    assert finished.status_code == 200, finished.text


async def test_summary_is_authenticated_and_isolated_by_person(client):
    _, _, auth_a = await nova_conta(client)
    _, _, auth_b = await nova_conta(client)
    exercise = (
        await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth_a)
    ).json()[0]
    today = today_local()
    yesterday = today - timedelta(days=1)

    await _done_set(client, auth_a, exercise["id"], yesterday, 50)
    await _done_set(client, auth_a, exercise["id"], today, 60)
    await _done_set(client, auth_b, exercise["id"], today, 100)

    a = await client.get("/copilot/summary", headers=auth_a)
    b = await client.get("/copilot/summary", headers=auth_b)
    assert a.status_code == b.status_code == 200
    assert a.json()["day"]["message"]["kind"] == "improved"
    assert set(a.json()["day"]["quote"]) == {"text", "author", "source"}
    assert all(a.json()["day"]["quote"].values())
    assert a.json()["day"]["current"]["volume_kg"] == 480
    assert a.json()["day"]["previous"]["volume_kg"] == 400
    assert b.json()["day"]["message"]["kind"] == "done"
    assert b.json()["day"]["current"]["volume_kg"] == 800
    assert b.json()["day"]["previous"]["training_days"] == 0
    assert (await client.get("/copilot/summary")).status_code == 401
