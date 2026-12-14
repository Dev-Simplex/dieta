"""Cadastro aberto: criar conta, esqueci minha senha, conta só-Google e excluir conta.

Precisa do Postgres de DEV (`docker compose up -d` na raiz). Cada teste usa o próprio IP
(X-Forwarded-For) para não esbarrar no limite por IP, que vive na memória do processo.
"""

from __future__ import annotations

import itertools
import re
import uuid

import asyncpg
import httpx
import pytest

from app.config import get_settings
from app.main import app
from app.routers import auth as auth_router
from app.security import has_usable_password, unusable_password, verify_password

_ips = itertools.count(1)


@pytest.fixture
async def client(monkeypatch):
    sent: list[tuple[str, str, str]] = []

    async def fake_send(to: str, subject: str, body: str) -> bool:
        sent.append((to, subject, body))
        return True

    monkeypatch.setattr(auth_router, "send_mail", fake_send)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        headers = {"X-Forwarded-For": f"10.9.{next(_ips)}.{uuid.uuid4().int % 250 + 1}"}
        async with httpx.AsyncClient(transport=transport, base_url="http://t", headers=headers) as c:
            c.sent = sent  # type: ignore[attr-defined]
            yield c


@pytest.fixture
async def admin():
    conn = await asyncpg.connect(get_settings().admin_database_url)
    try:
        yield conn
    finally:
        await conn.close()


def novo_email() -> str:
    return f"teste-{uuid.uuid4().hex[:10]}@exemplo.com"


async def criar(client, email=None, password="senha-segura-1", name="Maria Teste"):
    email = email or novo_email()
    r = await client.post("/auth/register", json={"name": name, "email": email, "password": password})
    return email, r


async def test_cadastro_devolve_sessao_e_entra_depois(client):
    email, r = await criar(client)
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["email"] == email and body["user"]["has_password"] is True
    assert "dieta_refresh" in r.cookies
    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    # a conta nova cai no onboarding: ainda não tem perfil nem meta
    setup = await client.get("/setup", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert setup.json()["done"] is False
    # e entra de novo com a senha escolhida
    login = await client.post("/auth/login", json={"email": email.upper(), "password": "senha-segura-1"})
    assert login.status_code == 200


async def test_cadastro_com_email_duplicado_da_409(client):
    email, _ = await criar(client)
    _, r = await criar(client, email=email.upper())
    assert r.status_code == 409
    assert "Já existe" in r.json()["detail"]


async def test_cadastro_valida_senha_e_email(client):
    _, curta = await criar(client, password="1234567")
    assert curta.status_code == 422
    _, ruim = await criar(client, email="sem-arroba")
    assert ruim.status_code == 422


async def test_forgot_nao_revela_se_o_email_existe(client):
    email, _ = await criar(client)
    existe = await client.post("/auth/forgot", json={"email": email})
    nao_existe = await client.post("/auth/forgot", json={"email": novo_email()})
    assert existe.status_code == nao_existe.status_code == 200
    assert existe.json() == nao_existe.json()
    assert len(client.sent) == 1 and client.sent[0][0] == email  # só a conta real recebeu e-mail


def token_do_email(client) -> str:
    m = re.search(r"/redefinir\?token=(\S+)", client.sent[-1][2])
    assert m
    return m.group(1)


async def test_reset_com_token_valido_troca_senha_e_derruba_sessoes(client):
    email, r = await criar(client)
    await client.post("/auth/forgot", json={"email": email})
    token = token_do_email(client)
    ok = await client.post("/auth/reset", json={"token": token, "new_password": "outra-senha-2"})
    assert ok.status_code == 204
    assert (
        await client.post("/auth/login", json={"email": email, "password": "senha-segura-1"})
    ).status_code == 401
    assert (
        await client.post("/auth/login", json={"email": email, "password": "outra-senha-2"})
    ).status_code == 200
    # o refresh emitido no cadastro foi revogado
    client.cookies.clear()
    client.cookies.set("dieta_refresh", r.cookies["dieta_refresh"])
    assert (await client.post("/auth/refresh")).status_code == 401


async def test_reset_com_token_reusado_falha(client):
    email, _ = await criar(client)
    await client.post("/auth/forgot", json={"email": email})
    token = token_do_email(client)
    assert (
        await client.post("/auth/reset", json={"token": token, "new_password": "outra-senha-2"})
    ).status_code == 204
    again = await client.post("/auth/reset", json={"token": token, "new_password": "terceira-senha-3"})
    assert again.status_code == 400


async def test_reset_com_token_expirado_falha(client, admin):
    email, _ = await criar(client)
    await client.post("/auth/forgot", json={"email": email})
    token = token_do_email(client)
    await admin.execute(
        "UPDATE password_reset_tokens SET expires_at = now() - interval '1 minute'"
        " WHERE user_id = (SELECT id FROM users WHERE email = $1)",
        email,
    )
    r = await client.post("/auth/reset", json={"token": token, "new_password": "outra-senha-2"})
    assert r.status_code == 400
    assert (
        await client.post("/auth/reset", json={"token": "lixo-qualquer-1234", "new_password": "x" * 9})
    ).status_code == 400


async def test_pedido_novo_invalida_o_anterior(client):
    email, _ = await criar(client)
    await client.post("/auth/forgot", json={"email": email})
    velho = token_do_email(client)
    await client.post("/auth/forgot", json={"email": email})
    assert (
        await client.post("/auth/reset", json={"token": velho, "new_password": "outra-senha-2"})
    ).status_code == 400
    novo = token_do_email(client)
    assert (
        await client.post("/auth/reset", json={"token": novo, "new_password": "outra-senha-2"})
    ).status_code == 204


async def test_conta_so_google_nao_entra_por_senha(client, admin):
    email = novo_email()
    await admin.execute(
        "INSERT INTO users (email, password_hash, name, google_sub) VALUES ($1, $2, 'Gabi', $3)",
        email,
        unusable_password(),
        "sub-" + uuid.uuid4().hex,
    )
    assert verify_password("qualquer-coisa", unusable_password()) is False
    assert verify_password("", unusable_password()) is False
    assert has_usable_password(unusable_password()) is False
    for senha in ("qualquer-coisa", unusable_password(), "!google"):
        r = await client.post("/auth/login", json={"email": email, "password": senha})
        assert r.status_code == 401


async def test_auth_config_sem_google(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "")
    assert (await client.get("/auth/config")).json() == {"google": False}
    assert (await client.get("/auth/google/start", follow_redirects=False)).status_code == 404
    monkeypatch.setattr(s, "google_client_id", "id")
    monkeypatch.setattr(s, "google_client_secret", "segredo")
    assert (await client.get("/auth/config")).json() == {"google": True}
    start = await client.get("/auth/google/start", follow_redirects=False)
    assert start.status_code == 302 and "accounts.google.com" in start.headers["location"]
    assert "dieta_oauth_state" in start.cookies
    # callback sem o state do cookie não passa
    bad = await client.get("/auth/google/callback?code=x&state=forjado", follow_redirects=False)
    assert bad.status_code == 302 and "erro=google" in bad.headers["location"]


async def test_google_cria_vincula_e_reconhece(client, monkeypatch, admin):
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "id")
    monkeypatch.setattr(s, "google_client_secret", "segredo")
    perfil = {}

    class FakeResp:
        def __init__(self, data):
            self._d = data

        def raise_for_status(self):
            pass

        def json(self):
            return self._d

    class FakeHttp:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, *a, **k):
            return FakeResp({"access_token": "tok"})

        async def get(self, *a, **k):
            return FakeResp(perfil)

    monkeypatch.setattr(auth_router.httpx, "AsyncClient", FakeHttp)

    async def volta():
        st = await client.get("/auth/google/start", follow_redirects=False)
        state = st.cookies["dieta_oauth_state"]
        return await client.get(f"/auth/google/callback?code=abc&state={state}", follow_redirects=False)

    # 1) conta nova a partir do Google
    email = novo_email()
    sub = "sub-" + uuid.uuid4().hex
    perfil.update(sub=sub, email=email, email_verified=True, name="Gi Google")
    r = await volta()
    assert r.status_code == 302 and r.headers["location"] == "/"
    row = await admin.fetchrow("SELECT name, google_sub, password_hash FROM users WHERE email = $1", email)
    assert (
        row["name"] == "Gi Google"
        and row["google_sub"] == sub
        and not has_usable_password(row["password_hash"])
    )
    assert (await client.post("/auth/refresh")).status_code == 200  # o cookie de sessão já veio

    # 2) volta a entrar: acha por google_sub, sem criar outra
    assert (await volta()).headers["location"] == "/"
    assert await admin.fetchval("SELECT count(*) FROM users WHERE google_sub = $1", sub) == 1

    # 3) conta com senha + Google com e-mail verificado: vincula
    email2, _ = await criar(client)
    sub2 = "sub-" + uuid.uuid4().hex
    perfil.update(sub=sub2, email=email2, email_verified=True)
    assert (await volta()).headers["location"] == "/"
    assert await admin.fetchval("SELECT google_sub FROM users WHERE email = $1", email2) == sub2

    # 4) e-mail não verificado pelo Google: não vincula nem cria
    email3, _ = await criar(client)
    perfil.update(sub="sub-" + uuid.uuid4().hex, email=email3, email_verified=False)
    r = await volta()
    assert "erro=google" in r.headers["location"]
    assert await admin.fetchval("SELECT google_sub FROM users WHERE email = $1", email3) is None


async def test_excluir_conta_pede_senha_e_apaga_tudo(client, admin):
    email, r = await criar(client)
    auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
    uid = r.json()["user"]["id"]
    # um dado de diário, para provar a ordem das FKs (diary_days antes de users)
    dia = await admin.fetchval(
        "INSERT INTO diary_days (user_id, date, target_snapshot) VALUES ($1, current_date, '{}') RETURNING id",
        uid,
    )
    slot = await admin.fetchval(
        "INSERT INTO meal_slots (user_id, name) VALUES ($1, 'Café') RETURNING id", uid
    )
    alimento = await admin.fetchval(
        "INSERT INTO foods (scope, user_id, name, kcal, carb_g, protein_g, fat_g)"
        " VALUES ('user', $1, 'Pão do teste', 250, 50, 8, 3) RETURNING id",
        uid,
    )
    await admin.execute(
        "INSERT INTO diary_entries (diary_day_id, user_id, slot_id, food_id, consumed_grams, status)"
        " VALUES ($1, $2, $3, $4, 50, 'extra')",
        dia,
        uid,
        slot,
        alimento,
    )
    errada = await client.post("/auth/account/delete", json={"password": "errada-errada"}, headers=auth)
    assert errada.status_code == 403
    assert await admin.fetchval("SELECT count(*) FROM users WHERE id = $1", uid) == 1
    ok = await client.post("/auth/account/delete", json={"password": "senha-segura-1"}, headers=auth)
    assert ok.status_code == 204
    for tabela in ("users", "diary_days", "diary_entries", "foods", "meal_slots", "refresh_tokens"):
        col = "id" if tabela == "users" else "user_id"
        assert await admin.fetchval(f"SELECT count(*) FROM {tabela} WHERE {col} = $1", uid) == 0
    assert await admin.fetchval("SELECT count(*) FROM audit_log WHERE user_id = $1", uid) == 0
    assert (
        await client.post("/auth/login", json={"email": email, "password": "senha-segura-1"})
    ).status_code == 401


async def test_excluir_conta_so_google_pede_excluir(client, admin):
    email = novo_email()
    uid = await admin.fetchval(
        "INSERT INTO users (email, password_hash, name, google_sub) VALUES ($1, $2, 'Gabi', $3) RETURNING id",
        email,
        unusable_password(),
        "sub-" + uuid.uuid4().hex,
    )
    from app.security import create_access_token

    auth = {"Authorization": f"Bearer {create_access_token(str(uid), email)}"}
    assert (
        await client.post("/auth/account/delete", json={"confirm": "talvez"}, headers=auth)
    ).status_code == 403
    assert (
        await client.post("/auth/account/delete", json={"confirm": "EXCLUIR"}, headers=auth)
    ).status_code == 204
    assert await admin.fetchval("SELECT count(*) FROM users WHERE id = $1", uid) == 0


async def test_excluir_conta_preserva_a_casa_dos_outros(client, admin):
    """Quem criou a casa sai; a casa fica com os outros e a autoria passa a um membro."""
    e1, r1 = await criar(client)
    e2, r2 = await criar(client)
    u1, u2 = r1.json()["user"]["id"], r2.json()["user"]["id"]
    fam = await admin.fetchval(
        "INSERT INTO families (name, created_by_user_id) VALUES ('Casa', $1) RETURNING id", u1
    )
    await admin.execute(
        "INSERT INTO family_members (family_id, user_id, role) VALUES ($1, $2, 'admin')", fam, u1
    )
    await admin.execute(
        "INSERT INTO family_members (family_id, user_id, role, invited_by_user_id) VALUES ($1, $2, 'member', $3)",
        fam,
        u2,
        u1,
    )
    sozinha = await admin.fetchval(
        "INSERT INTO families (name, created_by_user_id) VALUES ('Só minha', $1) RETURNING id", u1
    )
    await admin.execute(
        "INSERT INTO family_members (family_id, user_id, role) VALUES ($1, $2, 'admin')", sozinha, u1
    )
    auth = {"Authorization": f"Bearer {r1.json()['access_token']}"}
    assert (
        await client.post("/auth/account/delete", json={"password": "senha-segura-1"}, headers=auth)
    ).status_code == 204
    assert await admin.fetchval("SELECT created_by_user_id FROM families WHERE id = $1", fam) == uuid.UUID(u2)
    assert (
        await admin.fetchval("SELECT role FROM family_members WHERE family_id = $1 AND user_id = $2", fam, u2)
        == "admin"
    )
    assert await admin.fetchval("SELECT count(*) FROM families WHERE id = $1", sozinha) == 0
