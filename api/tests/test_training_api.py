"""Treino em integração: rotina com progressão, sessão pré-preenchida e as ferramentas de treino do MCP.

Precisa do Postgres de DEV (`docker compose up -d` na raiz), como `test_conector.py`.
"""

from __future__ import annotations

import datetime
import itertools
import json
import uuid
from zoneinfo import ZoneInfo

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


async def test_serie_que_supera_o_historico_volta_com_records(client):
    _email, _tok, auth = await nova_conta(client)
    supino = (
        await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth)
    ).json()[0]
    ontem = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()

    # sessão 1 (ontem): primeira vez no exercício, então nenhuma série tem selo
    w1 = (await client.post("/training/workouts", headers=auth, json={"date": ontem})).json()
    w1 = (
        await client.post(
            f"/training/workouts/{w1['id']}/sets",
            headers=auth,
            json={"exercise_id": supino["id"], "reps": 8, "load_kg": 80},
        )
    ).json()
    serie_antiga = w1["exercises"][0]["sets"][0]
    assert serie_antiga["records"] == []
    assert serie_antiga["one_rm_kg"] == 101.3  # Epley: 80 × 38 ÷ 30
    assert serie_antiga["one_rm_brzycki_kg"] == 99.3  # Brzycki: 80 × 36 ÷ 29

    # sessão 2 (hoje): a série 1 está só prevista (não feita), a 2 e a 3 superam a marca
    w2 = (await client.post("/training/workouts", headers=auth, json={})).json()
    for reps, carga, feita in [(8, 82.5, False), (8, 82.5, True), (8, 85, True)]:
        w2 = (
            await client.post(
                f"/training/workouts/{w2['id']}/sets",
                headers=auth,
                json={"exercise_id": supino["id"], "reps": reps, "load_kg": carga, "done": feita},
            )
        ).json()
    s1, s2, s3 = w2["exercises"][0]["sets"]
    assert s1["records"] == []  # não feita
    assert s2["records"] == []  # superou, mas a série 3 é melhor
    assert s3["records"] == ["load", "one_rm", "volume"]

    # desmarcar a série 3 tira o selo dela e ele migra para a 2
    w2 = (await client.patch(f"/training/sets/{s3['id']}", headers=auth, json={"done": False})).json()
    _, s2, s3 = w2["exercises"][0]["sets"]
    assert s3["records"] == []
    assert s2["records"] == ["load", "one_rm", "volume"]

    # a sessão antiga continua sem selo: ela só se compara ao que veio antes dela
    w1 = (await client.get(f"/training/workouts/{w1['id']}", headers=auth)).json()
    assert w1["exercises"][0]["sets"][0]["records"] == []

    # marcar a série 1 (igual à 2, set_no menor) leva o selo para ela
    w2 = (await client.patch(f"/training/sets/{s1['id']}", headers=auth, json={"done": True})).json()
    s1, s2, _ = w2["exercises"][0]["sets"]
    assert s1["records"] == ["load", "one_rm", "volume"]
    assert s2["records"] == []


async def _sessao(client, auth, dia, series):
    """Cria a sessão (na ordem da chamada, logo com `created_at` crescente) e devolve ela com as séries."""
    w = (await client.post("/training/workouts", headers=auth, json={"date": dia.isoformat()})).json()
    for exercicio, reps, carga in series:
        w = (
            await client.post(
                f"/training/workouts/{w['id']}/sets",
                headers=auth,
                json={"exercise_id": exercicio, "reps": reps, "load_kg": carga},
            )
        ).json()
    return w


def _records(w, exercicio):
    bloco = next(b for b in w["exercises"] if b["exercise_id"] == exercicio)
    return [s["records"] for s in bloco["sets"]]


async def test_corte_do_historico_e_por_data_e_criacao(client):
    _email, _tok, auth = await nova_conta(client)
    supino = (
        await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth)
    ).json()[0]["id"]
    remada = (
        await client.get("/training/exercises", params={"q": "Remada curvada com barra"}, headers=auth)
    ).json()[0]["id"]
    agacho = (
        await client.get("/training/exercises", params={"q": "Agachamento livre"}, headers=auth)
    ).json()[0]["id"]
    hoje = datetime.date.today()
    ontem = hoje - datetime.timedelta(days=1)
    anteontem = hoje - datetime.timedelta(days=2)

    # (a) mesma data: a criada depois enxerga a criada antes, e não o contrário
    # (agachamento, para não misturar com o histórico do (b))
    a1 = await _sessao(client, auth, anteontem, [(agacho, 8, 80)])
    a2 = await _sessao(client, auth, anteontem, [(agacho, 8, 82.5)])
    assert _records(a2, agacho) == [["load", "one_rm", "volume"]]
    a1 = (await client.get(f"/training/workouts/{a1['id']}", headers=auth)).json()
    assert _records(a1, agacho) == [[]]

    # (b) criada depois, mas datada antes: a de data antiga não vê a de data nova como histórico;
    # a de data nova vê a antiga. Supino: a antiga é mais pesada; remada: a antiga é mais leve.
    nova = await _sessao(client, auth, hoje, [(supino, 8, 80), (remada, 8, 80)])
    antiga = await _sessao(client, auth, ontem, [(supino, 8, 90), (remada, 8, 70)])
    assert _records(antiga, supino) == [[]]  # os 80 kg de hoje não contam como histórico (dado antes)
    assert _records(antiga, remada) == [[]]  # primeira vez até ontem
    nova = (await client.get(f"/training/workouts/{nova['id']}", headers=auth)).json()
    assert _records(nova, supino) == [[]]  # 80 não supera os 90 de ontem
    assert _records(nova, remada) == [["load", "one_rm", "volume"]]  # 80 supera os 70 de ontem, criada depois


async def test_serie_sem_carga_ou_fora_do_brzycki_volta_com_1rm_nulo(client):
    _email, _tok, auth = await nova_conta(client)
    supino = (
        await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth)
    ).json()[0]["id"]
    w = await _sessao(
        client, auth, datetime.date.today(), [(supino, 10, 0), (supino, 40, 20), (supino, 10, 100)]
    )
    sem_carga, muitas_reps, normal = w["exercises"][0]["sets"]
    assert sem_carga["one_rm_kg"] is None and sem_carga["one_rm_brzycki_kg"] is None
    assert muitas_reps["one_rm_kg"] is None  # 40 reps: acima do teto de 12, sem 1RM em nenhum método
    assert muitas_reps["one_rm_brzycki_kg"] is None  # 40 reps: fora do domínio do Brzycki
    assert normal["one_rm_kg"] == 133.3 and normal["one_rm_brzycki_kg"] == 133.3  # 100×10 pelos dois


async def test_selo_de_uma_conta_nao_depende_das_cargas_de_outra(client):
    _email, _tok, auth_a = await nova_conta(client)
    _email, _tok, auth_b = await nova_conta(client)
    supino = (
        await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth_a)
    ).json()[0]["id"]
    hoje = datetime.date.today()
    ontem = hoje - datetime.timedelta(days=1)

    # B tem cargas bem maiores no mesmo exercício, antes e depois da sessão de A
    await _sessao(client, auth_b, ontem, [(supino, 5, 200)])
    await _sessao(client, auth_a, ontem, [(supino, 8, 80)])
    a_hoje = await _sessao(client, auth_a, hoje, [(supino, 8, 82.5)])
    await _sessao(client, auth_b, hoje, [(supino, 5, 300)])
    assert _records(a_hoje, supino) == [["load", "one_rm", "volume"]]
    a_hoje = (await client.get(f"/training/workouts/{a_hoje['id']}", headers=auth_a)).json()
    assert _records(a_hoje, supino) == [["load", "one_rm", "volume"]]


async def test_listagem_de_sessoes_nao_calcula_selo_e_a_leitura_da_sessao_sim(client):
    _email, _tok, auth = await nova_conta(client)
    supino = (
        await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth)
    ).json()[0]["id"]
    hoje = datetime.date.today()
    await _sessao(client, auth, hoje - datetime.timedelta(days=1), [(supino, 8, 80)])
    w = await _sessao(client, auth, hoje, [(supino, 8, 85)])
    assert _records(w, supino) == [["load", "one_rm", "volume"]]

    lista = (await client.get("/training/workouts", headers=auth)).json()
    assert len(lista) == 2
    for sessao in lista:
        for bloco in sessao["exercises"]:
            assert all(serie["records"] == [] for serie in bloco["sets"])
    unica = (await client.get(f"/training/workouts/{w['id']}", headers=auth)).json()
    assert _records(unica, supino) == [["load", "one_rm", "volume"]]


async def test_serie_acima_do_teto_nao_da_selo_de_1rm_na_api_nem_entra_nos_recordes(client):
    _email, _tok, auth = await nova_conta(client)
    supino = (
        await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth)
    ).json()[0]["id"]
    remada = (
        await client.get("/training/exercises", params={"q": "Remada curvada com barra"}, headers=auth)
    ).json()[0]["id"]
    hoje = datetime.date.today()
    await _sessao(client, auth, hoje - datetime.timedelta(days=1), [(supino, 5, 80)])
    w = await _sessao(client, auth, hoje, [(supino, 27, 50), (remada, 15, 30)])
    assert _records(w, supino) == [["volume"]]  # 1RM de 50×27 não existe; o volume (1350 > 400) vale

    resumo = (await client.get("/training/summary", headers=auth)).json()
    ids = [r["exercise_id"] for r in resumo["records"]]
    assert supino in ids and remada not in ids  # remada só tem série de 15 reps: fora da lista
    registro_supino = next(r for r in resumo["records"] if r["exercise_id"] == supino)
    assert registro_supino["one_rm_kg"] == 93.3  # 80×5 de ontem


async def test_historico_do_exercicio_ignora_serie_sem_1rm(client):
    _email, _tok, auth = await nova_conta(client)
    supino = (
        await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth)
    ).json()[0]["id"]
    remada = (
        await client.get("/training/exercises", params={"q": "Remada curvada com barra"}, headers=auth)
    ).json()[0]["id"]
    await _sessao(client, auth, datetime.date.today(), [(supino, 15, 60), (supino, 8, 80), (remada, 27, 30)])

    r = await client.get(f"/training/exercises/{supino}/history", headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["sessions"][0]["one_rm_kg"] == 101.3  # só o 80×8 tem 1RM; o 60×15 fica fora do max

    r = await client.get(f"/training/exercises/{remada}/history", headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["sessions"][0]["one_rm_kg"] is None  # só 27 reps: sem 1RM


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


async def test_progresso_do_mcp_sem_1rm_acima_do_teto(client):
    email, _tok, auth = await nova_conta(client)
    _, _, _, tok = await conecta(client, email)
    acesso = tok.json()["access_token"]
    supino = (
        await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth)
    ).json()[0]["id"]
    await _sessao(client, auth, datetime.date.today(), [(supino, 36, 100), (supino, 8, 80)])

    err, txt = await chama(client, acesso, "get_training_progress", {"exercise": "supino reto com barra"})
    assert not err
    sessao = json.loads(txt)["sessions"][0]
    assert sessao["one_rm_kg"] == 101.3  # só o 80×8 tem 1RM; o 36×100 não entra no max
    serie = sessao["sets"][0]
    assert serie["one_rm_kg"] is None and serie["one_rm_brzycki_kg"] is None  # não 3.600 kg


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
    assert summary["week"]["visits"] == 1
    assert summary["week"]["planned_elapsed"] == 1
    assert summary["month"]["planned_done"] == 1
    assert summary["year"]["visits"] == 1
    current = (
        await client.get(
            "/training/calendar", headers=auth, params={"year": today.year, "month": today.month}
        )
    ).json()
    current_day = next(day for day in current["days"] if day["date"] == today.isoformat())
    assert current_day["status"] == "done" and current_day["manual"] and current_day["attended"]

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
    assert (await client.get("/training/calendar/summary", headers=auth)).json()["week"]["visits"] == 1
    current = (
        await client.get(
            "/training/calendar", headers=auth, params={"year": today.year, "month": today.month}
        )
    ).json()
    current_day = next(day for day in current["days"] if day["date"] == today.isoformat())
    assert current_day["status"] == "done" and current_day["workout"] and current_day["attended"]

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


async def test_atalho_do_agente_registra_a_sessao_no_dia_da_pessoa(client):
    """O registro rápido ("supino 3x8 60") usa o fuso da pessoa, como o calendário de presença."""
    _email, _token, auth = await nova_conta(client)
    fuso = "Pacific/Kiritimati"  # UTC+14: o dia civil difere do de Cuiabá em 18 das 24 horas
    assert (await client.patch("/auth/timezone", headers=auth, json={"timezone": fuso})).status_code == 200

    r = await client.post("/agent/workout", headers=auth, json={"text": "Supino reto com barra 3x8 60"})
    assert r.status_code == 201, r.text
    assert r.json()["found"]
    w = (await client.get(f"/training/workouts/{r.json()['workout_id']}", headers=auth)).json()
    assert w["date"] == datetime.datetime.now(ZoneInfo(fuso)).date().isoformat()


async def test_calendario_de_outra_conta_nao_ve_a_presenca_de_ontem(client):
    """Isolamento com dado que conta: ontem já fechou, então a sessão encerrada vira "done"."""
    _email, _token, auth = await nova_conta(client)
    ontem = today_local() - datetime.timedelta(days=1)
    w = await client.post("/training/workouts", headers=auth, json={"date": ontem.isoformat()})
    assert w.status_code == 201, w.text
    fim = await client.patch(f"/training/workouts/{w.json()['id']}", headers=auth, json={"ended": True})
    assert fim.status_code == 200, fim.text

    async def dia(cabecalho):
        mes = {"year": ontem.year, "month": ontem.month}
        cal = (await client.get("/training/calendar", headers=cabecalho, params=mes)).json()
        return next(d for d in cal["days"] if d["date"] == ontem.isoformat())

    meu = await dia(auth)
    assert meu["status"] == "done" and meu["attended"]
    _outro_email, _outro_token, outro_auth = await nova_conta(client)
    do_outro = await dia(outro_auth)
    assert do_outro["status"] != "done" and not do_outro["attended"]
    assert (await client.get("/training/calendar/summary", headers=outro_auth)).json()["year"]["visits"] == 0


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


async def test_exercicio_leva_a_chave_do_catalogo_ate_o_desenho(client):
    """A tela liga o desenho do movimento pelo `external_id`: ele vem na lista e no bloco da sessão
    para o exercício do catálogo, e vem nulo para o exercício que a pessoa criou."""
    _email, _tok, auth = await nova_conta(client)
    supino = (
        await client.get("/training/exercises", params={"q": "Supino reto com barra"}, headers=auth)
    ).json()[0]
    assert supino["name"] == "Supino reto com barra"
    assert supino["external_id"] == "0025"

    r = await client.post(
        "/training/exercises", headers=auth, json={"name": "Supino caseiro no banco de madeira"}
    )
    assert r.status_code == 201, r.text
    meu = r.json()
    assert meu["external_id"] is None
    na_lista = (await client.get("/training/exercises", params={"q": "supino caseiro"}, headers=auth)).json()
    assert [(e["id"], e["external_id"]) for e in na_lista if e["id"] == meu["id"]] == [(meu["id"], None)]

    w = await _sessao(client, auth, datetime.date.today(), [(supino["id"], 8, 60), (meu["id"], 10, 20)])
    chaves = {b["exercise_id"]: b["external_id"] for b in w["exercises"]}
    assert chaves == {supino["id"]: "0025", meu["id"]: None}


async def _exercicio(client, auth, busca):
    return (await client.get("/training/exercises", params={"q": busca}, headers=auth)).json()[0]["id"]


async def test_mapa_muscular_conta_a_janela_de_7_dias_e_as_series_fora_do_boneco(client):
    _email, _tok, auth = await nova_conta(client)
    vazio = (await client.get("/training/muscle-map", headers=auth)).json()
    assert vazio["regions"] == {} and vazio["unmapped_sets"] == 0  # semana vazia

    supino = await _exercicio(client, auth, "Supino reto com barra")
    meu = (
        await client.post(
            "/training/exercises",
            headers=auth,
            json={"name": "Treino de perna caseiro", "muscle_group": "pernas"},
        )
    ).json()["id"]
    hoje = today_local()
    # hoje−6 é o primeiro dia da janela; hoje−7 já ficou de fora
    await _sessao(client, auth, hoje - datetime.timedelta(days=6), [(supino, 8, 60)])
    await _sessao(client, auth, hoje - datetime.timedelta(days=7), [(supino, 8, 60), (supino, 8, 60)])
    w = await _sessao(client, auth, hoje, [(meu, 10, 20)])
    # aquecimento e série não feita não contam
    for corpo in ({"is_warmup": True}, {"done": False}):
        r = await client.post(
            f"/training/workouts/{w['id']}/sets",
            headers=auth,
            json={"exercise_id": supino, "reps": 5} | corpo,
        )
        assert r.status_code == 201, r.text

    r = await client.get("/training/muscle-map", headers=auth)
    assert r.status_code == 200, r.text
    mapa = r.json()
    assert mapa["from"] == (hoje - datetime.timedelta(days=6)).isoformat()
    assert mapa["to"] == hoje.isoformat()
    assert mapa["regions"]["chest"] == 1.0
    # o supino 0025 tem tríceps e ombros como secundários: 0,4 cada, vindos do JOIN com `exercises`
    assert mapa["regions"]["triceps"] == 0.4
    assert mapa["regions"]["deltoids"] == 0.4
    assert all(v > 0 for v in mapa["regions"].values())
    assert mapa["unmapped_sets"] == 1  # o exercício da pessoa, de pernas, sem músculo principal


async def test_mapa_muscular_nao_mistura_contas(client):
    _a, _ta, auth_a = await nova_conta(client)
    _b, _tb, auth_b = await nova_conta(client)
    supino = await _exercicio(client, auth_a, "Supino reto com barra")
    await _sessao(client, auth_a, today_local(), [(supino, 8, 60), (supino, 8, 60)])

    de_a = (await client.get("/training/muscle-map", headers=auth_a)).json()
    de_b = (await client.get("/training/muscle-map", headers=auth_b)).json()
    assert de_a["regions"]["chest"] == 2.0
    assert de_a["regions"]["triceps"] == 0.8
    assert de_b["regions"] == {} and de_b["unmapped_sets"] == 0


async def test_mapa_muscular_escolhe_o_boneco_pelo_sexo_do_perfil(client):
    _email, _tok, auth = await nova_conta(client)
    assert (await client.get("/training/muscle-map", headers=auth)).json()["sex"] == "male"  # sem perfil
    for sexo in ("female", "male"):
        r = await client.put(
            "/profile", headers=auth, json={"sex": sexo, "birth_date": "1990-01-01", "height_cm": 170}
        )
        assert r.status_code == 200, r.text
        assert (await client.get("/training/muscle-map", headers=auth)).json()["sex"] == sexo


async def test_mapa_muscular_usa_o_dia_e_o_fuso_da_pessoa(client):
    _email, _tok, auth = await nova_conta(client)
    fuso = "Pacific/Kiritimati"  # UTC+14: o dia civil difere do de Cuiabá em 18 das 24 horas
    assert (await client.patch("/auth/timezone", headers=auth, json={"timezone": fuso})).status_code == 200

    mapa = (await client.get("/training/muscle-map", headers=auth)).json()
    hoje = datetime.datetime.now(ZoneInfo(fuso)).date()
    assert mapa["to"] == hoje.isoformat()
    assert mapa["from"] == (hoje - datetime.timedelta(days=6)).isoformat()
