"""Conector MCP remoto: OAuth 2.1 (DCR, PKCE, refresh), revogação por Ajustes e ferramentas.

Precisa do Postgres de DEV (`docker compose up -d` na raiz). Cada teste usa o próprio IP
(X-Forwarded-For) para não esbarrar nos limites, que vivem na memória do processo.
"""

from __future__ import annotations

import base64
import hashlib
import itertools
import json
import re
import secrets
import uuid
from urllib.parse import parse_qs, urlparse

import asyncpg
import httpx
import pytest

from app.config import get_settings
from app.main import app

_ips = itertools.count(1)
CALLBACK = "https://claude.ai/api/mcp/auth_callback"
SENHA = "senha-segura-1"


@pytest.fixture
async def client():
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        headers = {"X-Forwarded-For": f"10.8.{next(_ips)}.{uuid.uuid4().int % 250 + 1}"}
        async with httpx.AsyncClient(transport=transport, base_url="http://t", headers=headers) as c:
            yield c


@pytest.fixture
async def admin():
    conn = await asyncpg.connect(get_settings().admin_database_url)
    try:
        yield conn
    finally:
        await conn.close()


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


async def nova_conta(client, limpa=True) -> tuple[str, str, dict]:
    email = f"conector-{uuid.uuid4().hex[:10]}@example.org"
    r = await client.post(
        "/auth/register", json={"name": "Maria Conector", "email": email, "password": SENHA}
    )
    assert r.status_code == 201
    if limpa:
        client.cookies.clear()  # sem sessão de navegador: o fluxo passa pela tela de entrar
    return email, r.json()["access_token"], {"Authorization": f"Bearer {r.json()['access_token']}"}


async def registra(client, redirect=CALLBACK, nome="Claude") -> dict:
    r = await client.post(
        "/register",
        json={
            "client_name": nome,
            "redirect_uris": [redirect],
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def pkce() -> tuple[str, str]:
    verifier = b64(secrets.token_bytes(32))
    return verifier, b64(hashlib.sha256(verifier.encode()).digest())


async def autoriza(client, cliente, email, challenge, decisao="permitir", senha=SENHA, state="xyz"):
    """Roda /authorize, entra na tela, e devolve a resposta final do Permitir/Cancelar."""
    r = await client.get(
        "/authorize",
        params={
            "client_id": cliente["client_id"],
            "redirect_uri": CALLBACK,
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
            "resource": "http://localhost:5173/mcp",
        },
    )
    assert r.status_code == 302, r.text
    assert r.headers["location"].startswith("/oauth/entrar?txn=")
    pagina = await client.get(r.headers["location"])
    assert pagina.status_code == 200 and "Entrar no Dieta" in pagina.text
    txn = parse_qs(urlparse(r.headers["location"]).query)["txn"][0]
    consent = await client.post("/oauth/entrar", data={"txn": txn, "email": email, "password": senha})
    if consent.status_code != 200:
        return consent
    assert "quer acessar sua conta" in consent.text and "Permitir" in consent.text
    grant = re.search(r'name="grant" value="([^"]+)"', consent.text).group(1)
    return await client.post("/oauth/permitir", data={"grant": grant, "decisao": decisao})


async def conecta(client, email, cliente=None):
    """Fluxo inteiro até os tokens. Devolve (cliente, verifier, resposta do /token)."""
    cliente = cliente or await registra(client)
    verifier, challenge = pkce()
    fim = await autoriza(client, cliente, email, challenge)
    assert fim.status_code == 303
    q = parse_qs(urlparse(fim.headers["location"]).query)
    assert q["state"] == ["xyz"]
    tok = await client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": q["code"][0],
            "redirect_uri": CALLBACK,
            "client_id": cliente["client_id"],
            "code_verifier": verifier,
        },
    )
    return cliente, verifier, q["code"][0], tok


async def rpc(client, token, method, params=None, id_=1):
    r = await client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-06-18",
        },
        json={"jsonrpc": "2.0", "id": id_, "method": method, "params": params or {}},
    )
    return r


async def chama(client, token, nome, args):
    r = await rpc(client, token, "tools/call", {"name": nome, "arguments": args})
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    return res.get("isError", res.get("is_error", False)), "".join(c.get("text", "") for c in res["content"])


# ---------------------------------------------------------------- metadados e porta fechada


async def test_metadados_e_401_com_resource_metadata(client):
    pr = (await client.get("/.well-known/oauth-protected-resource/mcp")).json()
    assert pr["resource"].endswith("/mcp") and pr["authorization_servers"]
    meta = (await client.get("/.well-known/oauth-authorization-server")).json()
    assert meta["code_challenge_methods_supported"] == ["S256"]
    assert meta["registration_endpoint"].endswith("/register")
    assert "refresh_token" in meta["grant_types_supported"]
    r = await client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401
    assert "resource_metadata=" in r.headers["www-authenticate"]
    assert "oauth-protected-resource/mcp" in r.headers["www-authenticate"]


# ---------------------------------------------------------------- registro dinâmico


async def test_registro_aceita_claude_chatgpt_e_localhost(client):
    for uri in (
        CALLBACK,
        "https://claude.com/api/mcp/auth_callback",
        "https://chatgpt.com/connector_platform_oauth_redirect",
        "http://localhost:6274/oauth/callback",
        "http://127.0.0.1:33418/callback",
    ):
        await registra(client, redirect=uri)


@pytest.mark.parametrize(
    "uri",
    [
        "https://evil.example/cb",
        "https://claude.ai.evil.example/api/mcp/auth_callback",
        "https://claude.ai/outra/rota",
        "http://claude.ai/api/mcp/auth_callback",
        "http://evil.example/cb",
        "https://claude.ai/api/mcp/auth_callback#frag",
        "javascript:alert(1)",
    ],
)
async def test_registro_recusa_redirect_de_fora(client, uri):
    r = await client.post(
        "/register",
        json={"client_name": "X", "redirect_uris": [uri], "token_endpoint_auth_method": "none"},
    )
    assert r.status_code == 400


async def test_authorize_recusa_redirect_nao_registrado_e_pkce_ausente(client):
    cli = await registra(client)
    _, challenge = pkce()
    base = {
        "client_id": cli["client_id"],
        "response_type": "code",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    r = await client.get(
        "/authorize", params={**base, "redirect_uri": "https://claude.com/api/mcp/auth_callback"}
    )
    assert r.status_code == 400 and "location" not in r.headers  # nunca redireciona para URI não registrada
    r = await client.get(
        "/authorize",
        params={k: v for k, v in {**base, "redirect_uri": CALLBACK}.items() if k != "code_challenge"},
    )
    assert r.status_code in (302, 400)
    assert "/oauth/entrar" not in r.headers.get("location", "")
    r = await client.get(
        "/authorize", params={**base, "redirect_uri": CALLBACK, "code_challenge_method": "plain"}
    )
    assert "/oauth/entrar" not in r.headers.get("location", "")


# ---------------------------------------------------------------- tela de entrar e permitir


async def test_senha_errada_nao_chega_ao_consentimento(client):
    email, *_ = await nova_conta(client)
    cli = await registra(client)
    _, challenge = pkce()
    r = await autoriza(client, cli, email, challenge, senha="senha-errada-9")
    assert r.status_code == 401 and "incorretos" in r.text and "grant" not in r.text


async def test_txn_adulterado_e_pedido_expirado(client):
    r = await client.get("/oauth/entrar", params={"txn": "lixo"})
    assert r.status_code == 400
    r = await client.post("/oauth/permitir", data={"grant": "lixo", "decisao": "permitir"})
    assert r.status_code == 400


async def test_cancelar_volta_com_access_denied(client):
    email, *_ = await nova_conta(client)
    cli = await registra(client)
    _, challenge = pkce()
    r = await autoriza(client, cli, email, challenge, decisao="cancelar")
    assert r.status_code == 303
    loc = r.headers["location"]
    assert (
        loc.startswith(CALLBACK)
        and "error=access_denied" in loc
        and "state=xyz" in loc
        and "code=" not in loc
    )


async def test_sessao_do_navegador_pula_o_login(client):
    email, *_ = await nova_conta(client, limpa=False)  # o cadastro deixou o cookie de sessão
    cli = await registra(client)
    _, challenge = pkce()
    r = await client.get(
        "/authorize",
        params={
            "client_id": cli["client_id"],
            "redirect_uri": CALLBACK,
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
    )
    pagina = await client.get(r.headers["location"])
    assert "quer acessar sua conta" in pagina.text and email in pagina.text
    outra = await client.get(r.headers["location"] + "&outra=1")
    assert "Entrar no Dieta" in outra.text


# ---------------------------------------------------------------- token, PKCE, refresh


async def test_fluxo_completo_troca_codigo_e_aparece_em_ajustes(client):
    email, _, auth = await nova_conta(client)
    cli, verifier, codigo, tok = await conecta(client, email)
    assert tok.status_code == 200, tok.text
    t = tok.json()
    assert t["token_type"].lower() == "bearer" and t["refresh_token"] and t["expires_in"] == 3600
    chaves = (await client.get("/agent-keys", headers=auth)).json()
    assert len(chaves) == 1 and chaves[0]["name"] == "Claude (conector)"
    assert set(chaves[0]["scopes"]) == {"read", "write:diary", "write:body", "write:workout", "write:foods"}
    # código de uso único
    de_novo = await client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": codigo,
            "redirect_uri": CALLBACK,
            "client_id": cli["client_id"],
            "code_verifier": verifier,
        },
    )
    assert de_novo.status_code == 400


async def test_pkce_errado_e_recusado(client):
    email, *_ = await nova_conta(client)
    cli = await registra(client)
    _, challenge = pkce()
    fim = await autoriza(client, cli, email, challenge)
    codigo = parse_qs(urlparse(fim.headers["location"]).query)["code"][0]
    tok = await client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": codigo,
            "redirect_uri": CALLBACK,
            "client_id": cli["client_id"],
            "code_verifier": b64(secrets.token_bytes(32)),
        },
    )
    assert tok.status_code == 400 and tok.json()["error"] == "invalid_grant"


async def test_codigo_de_outro_cliente_ou_outro_redirect_e_recusado(client):
    email, *_ = await nova_conta(client)
    a, b = await registra(client), await registra(client)
    verifier, challenge = pkce()
    fim = await autoriza(client, a, email, challenge)
    codigo = parse_qs(urlparse(fim.headers["location"]).query)["code"][0]
    r = await client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": codigo,
            "redirect_uri": CALLBACK,
            "client_id": b["client_id"],
            "code_verifier": verifier,
        },
    )
    assert r.status_code == 400
    r = await client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": codigo,
            "redirect_uri": "https://claude.com/api/mcp/auth_callback",
            "client_id": a["client_id"],
            "code_verifier": verifier,
        },
    )
    assert r.status_code == 400


async def test_refresh_rotaciona_e_o_antigo_morre(client):
    email, _, auth = await nova_conta(client)
    cli, _, _, tok = await conecta(client, email)
    t = tok.json()
    novo = await client.post(
        "/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": t["refresh_token"],
            "client_id": cli["client_id"],
        },
    )
    assert novo.status_code == 200, novo.text
    n = novo.json()
    assert n["access_token"] != t["access_token"] and n["refresh_token"] != t["refresh_token"]
    # o acesso antigo e o refresh antigo não valem mais; o novo vale; continua uma só chave em Ajustes
    assert (await rpc(client, t["access_token"], "tools/list")).status_code == 401
    assert (await rpc(client, n["access_token"], "tools/list")).status_code == 200
    de_novo = await client.post(
        "/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": t["refresh_token"],
            "client_id": cli["client_id"],
        },
    )
    assert de_novo.status_code == 400
    assert len((await client.get("/agent-keys", headers=auth)).json()) == 1


async def test_token_de_acesso_expirado_nao_vale(client, admin):
    email, *_ = await nova_conta(client)
    _, _, _, tok = await conecta(client, email)
    acesso = tok.json()["access_token"]
    assert (await rpc(client, acesso, "tools/list")).status_code == 200
    await admin.execute(
        "UPDATE agent_keys SET expires_at = now() - interval '1 minute' WHERE oauth_client_id IS NOT NULL"
    )
    assert (await rpc(client, acesso, "tools/list")).status_code == 401


async def test_revogar_em_ajustes_derruba_acesso_e_refresh(client):
    email, _, auth = await nova_conta(client)
    cli, _, _, tok = await conecta(client, email)
    t = tok.json()
    assert (await rpc(client, t["access_token"], "tools/list")).status_code == 200
    chave = (await client.get("/agent-keys", headers=auth)).json()[0]
    assert (await client.delete(f"/agent-keys/{chave['id']}", headers=auth)).status_code == 200
    assert (await rpc(client, t["access_token"], "tools/list")).status_code == 401
    r = await client.post(
        "/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": t["refresh_token"],
            "client_id": cli["client_id"],
        },
    )
    assert r.status_code == 400


# ---------------------------------------------------------------- ferramentas


async def test_tools_list(client):
    email, *_ = await nova_conta(client)
    _, _, _, tok = await conecta(client, email)
    r = await rpc(client, tok.json()["access_token"], "tools/list")
    assert r.status_code == 200, r.text
    nomes = {t["name"] for t in r.json()["result"]["tools"]}
    assert nomes == {
        "get_today",
        "prepare_meal",
        "confirm_meal",
        "open_day",
        "can_i_eat",
        "swap_food",
        "log_weight",
        "log_workout",
        "search_exercises",
        "list_routines",
        "save_routine",
        "get_training_progress",
        "search_product",
        "save_product",
    }
    for t in r.json()["result"]["tools"]:
        assert t["description"] and "annotations" in t


async def test_peso_grava_na_conta_certa_e_nao_na_de_outra_pessoa(client, admin):
    email_a, *_ = await nova_conta(client)
    email_b, _, auth_b = await nova_conta(client)
    _, _, _, tok_a = await conecta(client, email_a)
    erro, texto = await chama(client, tok_a.json()["access_token"], "log_weight", {"kg": 81.4})
    assert not erro and "81,4" in texto.replace(".", ",") or "81.4" in texto
    linhas = await admin.fetch(
        "SELECT u.email, w.kg FROM weight_logs w JOIN users u ON u.id = w.user_id WHERE u.email = ANY($1)",
        [email_a, email_b],
    )
    assert [(r["email"], float(r["kg"])) for r in linhas] == [(email_a, 81.4)]
    # "última vez que usou" em Ajustes
    usado = await admin.fetchval(
        "SELECT k.last_used_at FROM agent_keys k JOIN users u ON u.id = k.user_id WHERE u.email = $1", email_a
    )
    assert usado is not None


async def _onboarding(client, auth):
    assert (
        await client.put(
            "/profile", headers=auth, json={"sex": "male", "birth_date": "1990-01-01", "height_cm": 178}
        )
    ).status_code == 200
    assert (
        await client.post("/plan/slots", headers=auth, json={"name": "Almoço", "position": 1})
    ).status_code == 201
    r = await client.post(
        "/goals",
        headers=auth,
        json={
            "starts_on": "2020-01-01",
            "weight_kg": 80,
            "activity_factor": 1.4,
            "split_mode": "percent",
            "carb_pct": 50,
            "protein_pct": 25,
            "fat_pct": 25,
        },
    )
    assert r.status_code == 201, r.text


async def test_registrar_comida_em_dois_passos_pelo_conector(client, admin):
    email, _, auth = await nova_conta(client)
    await _onboarding(client, auth)
    uid = await admin.fetchval("SELECT id FROM users WHERE email = $1", email)
    food_id = await admin.fetchval(
        "INSERT INTO foods (scope, user_id, source, name, state, kcal, carb_g, protein_g, fat_g)"
        " VALUES ('user', $1, 'custom', 'Ovo inteiro', 'cooked', 143, 0.7, 13, 9.5) RETURNING id",
        uid,
    )
    await admin.execute(
        "INSERT INTO food_portions (food_id, label, grams, position) VALUES ($1, 'unidade', 50, 0)", food_id
    )
    _, _, _, tok = await conecta(client, email)
    acesso = tok.json()["access_token"]

    # dia fechado: o prepare avisa e não entrega token
    erro, texto = await chama(client, acesso, "prepare_meal", {"text": "2 ovos"})
    assert not erro and "não está aberto" in texto
    erro, texto = await chama(client, acesso, "open_day", {})
    assert not erro and "aberto" in texto

    erro, texto = await chama(client, acesso, "prepare_meal", {"text": "almoço: 2 ovos"})
    assert not erro and "Ovo inteiro" in texto and "100 g" in texto and "PRONTO PARA CONFIRMAR" in texto
    prep = json.loads(texto[texto.index("\n{") + 1 :])
    assert prep["ready"] and prep["token"]
    # preparar não grava
    assert (
        await admin.fetchval(
            "SELECT count(*) FROM diary_entries WHERE user_id = $1 AND status = 'extra'", uid
        )
        == 0
    )

    erro, texto = await chama(client, acesso, "confirm_meal", {"token": prep["token"]})
    assert not erro and "Registrado: 1" in texto
    assert (
        await admin.fetchval(
            "SELECT count(*) FROM diary_entries WHERE user_id = $1 AND status = 'extra'", uid
        )
        == 1
    )
    # confirmar de novo não duplica
    erro, texto = await chama(client, acesso, "confirm_meal", {"token": prep["token"]})
    assert not erro and "Já estava registrado" in texto
    assert (
        await admin.fetchval(
            "SELECT count(*) FROM diary_entries WHERE user_id = $1 AND status = 'extra'", uid
        )
        == 1
    )

    erro, texto = await chama(client, acesso, "get_today", {})
    assert not erro and "Já comido" in texto and "143" in texto


async def test_token_de_outra_pessoa_nao_confirma(client):
    email_a, _, auth_a = await nova_conta(client)
    email_b, *_ = await nova_conta(client)
    await _onboarding(client, auth_a)
    _, _, _, tok_a = await conecta(client, email_a)
    _, _, _, tok_b = await conecta(client, email_b)
    # o token assinado do prepare carrega o dono; B não o usa
    from app.routers import agent

    falso = agent._assina(
        {
            "user_id": "00000000-0000-0000-0000-000000000000",
            "date": "2026-01-01",
            "slot_id": "x",
            "source": "agent",
            "items": [],
        }
    )
    erro, texto = await chama(client, tok_b.json()["access_token"], "confirm_meal", {"token": falso})
    assert erro and "outra pessoa" in texto
