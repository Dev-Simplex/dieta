"""Servidor de autorização OAuth 2.1 do conector MCP, sobre a tabela `agent_keys`.

O SDK `mcp` cuida do protocolo (metadados, `/register`, `/authorize`, `/token`, PKCE S256,
`/revoke`); este arquivo é o que o SDK pede ao app: onde guardar cliente e código, e como
emitir o token. O token de acesso **é uma chave de agente**: cada autorização cria uma linha
em `agent_keys` (aparece em Ajustes, Agentes) e revogar lá derruba o acesso e o refresh.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

import jwt
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    RefreshToken,
    RegistrationError,
    TokenError,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl

from ..config import get_settings
from ..db import pool, user_conn
from ..security import sha256

ESCOPOS = ["read", "write:diary", "write:body", "write:workout", "write:foods"]
ACESSO_SEGUNDOS = 3600
REFRESH_DIAS = 90
CODIGO_SEGUNDOS = 600
TXN_MINUTOS = 20
RATE_LIMIT = 120  # requisições por minuto de uma conexão do conector

HOSTS_CLAUDE = {"claude.ai", "claude.com"}
CAMINHO_CLAUDE = "/api/mcp/auth_callback"
HOSTS_OPENAI = {"chatgpt.com", "chat.openai.com", "platform.openai.com"}
HOSTS_LOCAIS = {"localhost", "127.0.0.1", "[::1]", "::1"}


def redirect_permitido(uri: str) -> bool:
    """Só devolvemos o código a quem sabemos quem é: Claude, ChatGPT e a máquina da própria pessoa."""
    try:
        p = urlparse(uri)
        host = (p.hostname or "").lower()
    except ValueError:
        return False
    if p.fragment or p.username or p.password:
        return False
    if p.scheme == "https" and host in HOSTS_CLAUDE:
        return p.path == CAMINHO_CLAUDE and p.port in (None, 443)
    if p.scheme == "https" and host in HOSTS_OPENAI:
        return p.port in (None, 443)
    if p.scheme == "http" and host in HOSTS_LOCAIS:  # Claude Code, Inspector
        return True
    return False


class CodigoDieta(AuthorizationCode):
    user_id: str


class RefreshDieta(RefreshToken):
    key_id: str


def _nome_da_chave(client: OAuthClientInformationFull) -> str:
    bruto = "".join(c for c in (client.client_name or "Conector") if c.isprintable()).strip() or "Conector"
    return f"{bruto[:40]} (conector)"


def assina_txn(dados: dict, kind: str, minutos: int) -> str:
    s = get_settings()
    return jwt.encode(
        {**dados, "kind": kind, "exp": datetime.now(UTC) + timedelta(minutes=minutos)},
        s.jwt_secret,
        algorithm=s.jwt_alg,
    )


def abre_txn(token: str, kind: str) -> dict | None:
    s = get_settings()
    try:
        dados = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_alg])
    except jwt.PyJWTError:
        return None
    return dados if dados.get("kind") == kind else None


class DietaProvider:
    # ------------------------------------------------------------ clientes (RFC 7591)

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        info = await pool().fetchval("SELECT fn_oauth_client_get($1)", client_id)
        return None if info is None else OAuthClientInformationFull.model_validate(info)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        uris = [str(u) for u in client_info.redirect_uris or []]
        if not uris or not all(redirect_permitido(u) for u in uris):
            raise RegistrationError(
                "invalid_redirect_uri",
                "redirect_uri não permitido: só Claude, ChatGPT e localhost podem se conectar",
            )
        await pool().execute(
            "SELECT fn_oauth_client_put($1, $2)",
            client_info.client_id,
            client_info.model_dump(mode="json", exclude_none=True),
        )

    # ------------------------------------------------------------ autorização

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        """Não há código ainda: a pessoa precisa entrar e permitir, na nossa tela."""
        txn = assina_txn(
            {
                "client_id": client.client_id,
                "redirect_uri": str(params.redirect_uri),
                "explicit": params.redirect_uri_provided_explicitly,
                "state": params.state,
                "challenge": params.code_challenge,
                "resource": params.resource,
            },
            "oauth-txn",
            TXN_MINUTOS,
        )
        return f"/oauth/entrar?txn={txn}"

    async def cria_codigo(self, txn: dict, user_id: str) -> str:
        """Chamado pela tela de consentimento depois do Permitir."""
        codigo = secrets.token_urlsafe(32)
        await pool().execute(
            "SELECT fn_oauth_code_put($1, $2, $3, $4, $5, $6, $7, $8)",
            sha256(codigo),
            txn["client_id"],
            user_id,
            txn["redirect_uri"],
            bool(txn["explicit"]),
            txn["challenge"],
            txn.get("resource"),
            datetime.now(UTC) + timedelta(seconds=CODIGO_SEGUNDOS),
        )
        return codigo

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> CodigoDieta | None:
        r = await pool().fetchrow("SELECT * FROM fn_oauth_code_get($1)", sha256(authorization_code))
        if r is None or r["client_id"] != client.client_id:
            return None
        return CodigoDieta(
            code=authorization_code,
            scopes=ESCOPOS,
            expires_at=r["expires_at"].timestamp(),
            client_id=r["client_id"],
            code_challenge=r["code_challenge"],
            redirect_uri=AnyUrl(r["redirect_uri"]),
            redirect_uri_provided_explicitly=r["redirect_uri_provided_explicitly"],
            resource=r["resource"],
            subject=str(r["user_id"]),
            user_id=str(r["user_id"]),
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: CodigoDieta
    ) -> OAuthToken:
        # uso único: se duas trocas correm juntas, só uma consome
        quem = await pool().fetchval("SELECT fn_oauth_code_consume($1)", sha256(authorization_code.code))
        if quem is None:
            raise TokenError("invalid_grant", "código já usado ou expirado")
        user_id = str(quem)
        acesso, acesso_hash = _novo("dto_")
        refresh, refresh_hash = _novo("dtr_")
        nome = _nome_da_chave(client)
        async with user_conn(user_id, f"agent:{nome}") as conn:
            await conn.execute(
                "INSERT INTO agent_keys (user_id, name, key_hash, scopes, rate_limit, oauth_client_id,"
                " expires_at, refresh_hash, refresh_expires_at)"
                " VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
                user_id,
                nome,
                acesso_hash,
                ESCOPOS,
                RATE_LIMIT,
                client.client_id,
                datetime.now(UTC) + timedelta(seconds=ACESSO_SEGUNDOS),
                refresh_hash,
                datetime.now(UTC) + timedelta(days=REFRESH_DIAS),
            )
        return _resposta(acesso, refresh)

    # ------------------------------------------------------------ refresh

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshDieta | None:
        r = await pool().fetchrow("SELECT * FROM fn_oauth_refresh_lookup($1)", sha256(refresh_token))
        if (
            r is None
            or r["revoked_at"] is not None
            or r["oauth_client_id"] != client.client_id
            or r["refresh_expires_at"] is None
            or r["refresh_expires_at"] <= datetime.now(UTC)
        ):
            return None
        return RefreshDieta(
            token=refresh_token,
            client_id=client.client_id,
            scopes=list(r["scopes"] or ()),
            expires_at=int(r["refresh_expires_at"].timestamp()),
            subject=str(r["user_id"]),
            key_id=str(r["id"]),
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshDieta, scopes: list[str]
    ) -> OAuthToken:
        acesso, acesso_hash = _novo("dto_")
        refresh, refresh_hash = _novo("dtr_")
        async with user_conn(refresh_token.subject or "", f"agent:{_nome_da_chave(client)}") as conn:
            # troca condicional: o refresh antigo só vale uma vez, e chave revogada não renova
            ok = await conn.fetchval(
                "UPDATE agent_keys SET key_hash = $1, expires_at = $2, refresh_hash = $3, refresh_expires_at = $4"
                " WHERE id = $5 AND refresh_hash = $6 AND revoked_at IS NULL RETURNING id",
                acesso_hash,
                datetime.now(UTC) + timedelta(seconds=ACESSO_SEGUNDOS),
                refresh_hash,
                datetime.now(UTC) + timedelta(days=REFRESH_DIAS),
                refresh_token.key_id,
                sha256(refresh_token.token),
            )
        if ok is None:
            raise TokenError("invalid_grant", "refresh token inválido ou revogado")
        return _resposta(acesso, refresh)

    # ------------------------------------------------------------ uso e revogação

    async def load_access_token(self, token: str) -> AccessToken | None:
        """Qualquer chave de agente vale no /mcp (a do conector ou uma emitida em Ajustes)."""
        r = await pool().fetchrow("SELECT * FROM fn_agent_key_lookup($1)", sha256(token))
        if r is None or r["revoked_at"] is not None:
            return None
        return AccessToken(
            token=token,
            client_id="chave-de-agente",
            scopes=list(r["scopes"] or ()),
            subject=str(r["user_id"]),
            claims={"key_id": str(r["id"]), "name": r["name"], "rate_limit": r["rate_limit"]},
        )

    async def revoke_token(self, token: AccessToken | RefreshDieta) -> None:
        if isinstance(token, RefreshDieta):
            key_id = token.key_id
        else:
            key_id = (token.claims or {}).get("key_id")
        if not key_id or not token.subject:
            return
        async with user_conn(token.subject, "agent:revogacao") as conn:
            await conn.execute(
                "UPDATE agent_keys SET revoked_at = now() WHERE id = $1 AND revoked_at IS NULL", key_id
            )


def _novo(prefixo: str) -> tuple[str, str]:
    raw = prefixo + secrets.token_urlsafe(36)
    return raw, sha256(raw)


def _resposta(acesso: str, refresh: str) -> OAuthToken:
    return OAuthToken(
        access_token=acesso,
        token_type="Bearer",
        expires_in=ACESSO_SEGUNDOS,
        scope=" ".join(ESCOPOS),
        refresh_token=refresh,
    )


PROVIDER = DietaProvider()
