"""Login com JWT curto no corpo e refresh token opaco em cookie httpOnly (rotacionado a cada uso)."""

from __future__ import annotations

import logging
import re
import secrets
from datetime import UTC, datetime
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import asyncpg
import httpx
from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, field_validator

from ..config import get_settings
from ..db import pool, user_conn
from ..deps import Ctx, get_user_ctx
from ..ratelimit import bate_no_limite, esquece, quanto_falta
from ..security import (
    create_access_token,
    has_usable_password,
    hash_password,
    new_refresh_token,
    new_reset_token,
    sha256,
    split_refresh_token,
    unusable_password,
    verify_password,
)
from ..services.mailer import reset_email, send_mail

log = logging.getLogger("dieta.auth")

router = APIRouter(prefix="/auth", tags=["auth"])

# uma casa erra a senha algumas vezes; um robô erra milhares
JANELA_LOGIN = 300.0  # 5 minutos
LOGIN_POR_IP = 20
LOGIN_POR_CONTA = 8
COOKIE = "dieta_refresh"
STATE_COOKIE = "dieta_oauth_state"

# cadastro e redefinição: portas públicas, cada uma com o seu teto
JANELA_CADASTRO = 3600.0
CADASTRO_POR_IP = 10
JANELA_RESET = 900.0
FORGOT_POR_IP = 6
FORGOT_POR_EMAIL = 3
RESET_POR_IP = 10

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO = "https://openidconnect.googleapis.com/v1/userinfo"


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=200)


class ForgotIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class DeleteAccountIn(BaseModel):
    password: str | None = Field(default=None, max_length=200)
    confirm: str | None = Field(default=None, max_length=20)


def _client_ip(request: Request) -> str:
    return request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (
        request.client.host if request.client else "?"
    )


def _limit(chave: str, limite: int, janela: float) -> None:
    if bate_no_limite(chave, limite, janela):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Tentativas demais. Espere alguns minutos e tente de novo.",
            headers={"Retry-After": str(quanto_falta(chave, janela))},
        )


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1)


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=200)


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    has_password: bool = True


class TimezoneIn(BaseModel):
    timezone: str = Field(min_length=1, max_length=100)

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, timezone: str) -> str:
        try:
            ZoneInfo(timezone)
        except ZoneInfoNotFoundError as error:
            raise ValueError("Escolha um fuso horário válido") from error
        return timezone


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


def _set_cookie(resp: Response, raw: str, expires: datetime) -> None:
    s = get_settings()
    resp.set_cookie(
        COOKIE,
        raw,
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",
        # Caminho na raiz: em produção o navegador chama /api/auth/refresh (o Caddy tira
        # o prefixo antes de repassar). Um cookie preso em /auth não seria enviado ali,
        # e a sessão morreria calada em meia hora.
        path="/",
        expires=expires,
    )


async def _issue(
    resp: Response, user_id: str, email: str, name: str, user_agent: str | None, has_password: bool = True
) -> TokenOut:
    raw, token_hash, expires = new_refresh_token(user_id)
    async with user_conn(user_id) as conn:
        await conn.execute(
            "INSERT INTO refresh_tokens (user_id, token_hash, user_agent, expires_at)"
            " VALUES ($1, $2, $3, $4)",
            user_id,
            token_hash,
            user_agent,
            expires,
        )
    _set_cookie(resp, raw, expires)
    return TokenOut(
        access_token=create_access_token(user_id, email),
        user=UserOut(id=user_id, email=email, name=name, has_password=has_password),
    )


@router.get("/config")
async def auth_config() -> dict[str, bool]:
    """O que a tela de login pode oferecer. O botão do Google só existe com o cliente OAuth."""
    s = get_settings()
    return {"google": bool(s.google_client_id and s.google_client_secret)}


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterIn, request: Request, resp: Response) -> TokenOut:
    _limit(f"register-ip:{_client_ip(request)}", CADASTRO_POR_IP, JANELA_CADASTRO)
    email = body.email.strip().lower()
    name = body.name.strip()
    if not EMAIL_RE.match(email):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Esse e-mail não parece válido")
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Diga como podemos chamar você")
    try:
        row = await pool().fetchrow(
            "SELECT * FROM fn_create_user($1, $2, $3, NULL)", email, hash_password(body.password), name
        )
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            'Já existe uma conta com esse e-mail. Entre, ou use "Esqueci minha senha".',
        ) from None
    return await _issue(resp, str(row["id"]), row["email"], row["name"], request.headers.get("user-agent"))


async def _send_reset(to: str, name: str, raw: str) -> None:
    s = get_settings()
    link = f"{s.public_url}/redefinir?token={raw}"
    subject, text = reset_email(name, link)
    enviado = await send_mail(to, subject, text)
    if not enviado and not s.cookie_secure:
        # só em DEV: em produção o token nunca vai para o log
        log.warning("DEV: link de redefinição para %s: %s", to, link)


@router.post("/forgot")
async def forgot(body: ForgotIn, request: Request, tasks: BackgroundTasks) -> dict[str, bool]:
    """Sempre 200: a resposta não revela se o e-mail tem conta."""
    email = body.email.strip().lower()
    _limit(f"forgot-ip:{_client_ip(request)}", FORGOT_POR_IP, JANELA_RESET)
    _limit(f"forgot-conta:{email}", FORGOT_POR_EMAIL, JANELA_RESET)
    raw, token_hash, expires = new_reset_token()
    row = await pool().fetchrow("SELECT * FROM fn_reset_create($1, $2, $3)", email, token_hash, expires)
    if row is not None:
        tasks.add_task(_send_reset, row["email"], row["name"], raw)
    return {"ok": True}


@router.post("/reset", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def reset(body: ResetIn, request: Request) -> Response:
    _limit(f"reset-ip:{_client_ip(request)}", RESET_POR_IP, JANELA_RESET)
    row = await pool().fetchrow(
        "SELECT * FROM fn_reset_consume($1, $2)", sha256(body.token), hash_password(body.new_password)
    )
    if row is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, 'Esse link não vale mais. Peça um novo em "Esqueci minha senha".'
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _google_redirect_uri() -> str:
    return f"{get_settings().public_url}/api/auth/google/callback"


@router.get("/google/start")
async def google_start() -> RedirectResponse:
    s = get_settings()
    if not (s.google_client_id and s.google_client_secret):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entrar com Google não está ativo")
    state = secrets.token_urlsafe(24)
    qs = urlencode(
        {
            "client_id": s.google_client_id,
            "redirect_uri": _google_redirect_uri(),
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",
        }
    )
    resp = RedirectResponse(f"{GOOGLE_AUTH}?{qs}", status_code=status.HTTP_302_FOUND)
    resp.set_cookie(
        STATE_COOKIE, state, httponly=True, secure=s.cookie_secure, samesite="lax", path="/", max_age=600
    )
    return resp


def _google_fail(reason: str) -> RedirectResponse:
    resp = RedirectResponse(f"/entrar?erro={reason}", status_code=status.HTTP_302_FOUND)
    resp.delete_cookie(STATE_COOKIE, path="/")
    return resp


@router.get("/google/callback")
async def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    dieta_oauth_state: str | None = Cookie(default=None),
) -> RedirectResponse:
    s = get_settings()
    if not (s.google_client_id and s.google_client_secret):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entrar com Google não está ativo")
    # state em cookie contra CSRF: quem não iniciou o fluxo neste navegador não passa
    if (
        error
        or not code
        or not state
        or not dieta_oauth_state
        or not secrets.compare_digest(state, dieta_oauth_state)
    ):
        return _google_fail("google")
    try:
        async with httpx.AsyncClient(timeout=15) as http:
            tok = await http.post(
                GOOGLE_TOKEN,
                data={
                    "code": code,
                    "client_id": s.google_client_id,
                    "client_secret": s.google_client_secret,
                    "redirect_uri": _google_redirect_uri(),
                    "grant_type": "authorization_code",
                },
            )
            tok.raise_for_status()
            info = await http.get(
                GOOGLE_USERINFO, headers={"Authorization": f"Bearer {tok.json()['access_token']}"}
            )
            info.raise_for_status()
            g = info.json()
    except (httpx.HTTPError, KeyError, ValueError):
        log.error("troca de código com o Google falhou")
        return _google_fail("google")
    sub, email = g.get("sub"), (g.get("email") or "").strip().lower()
    if not sub or not email:
        return _google_fail("google")

    row = await pool().fetchrow("SELECT * FROM fn_google_lookup($1, $2)", sub, email)
    if row is not None and row["google_sub"] != sub:
        # conta existente só por e-mail: vincula apenas se o Google garante o e-mail
        if row["google_sub"] is not None or not g.get("email_verified"):
            return _google_fail("google")
        await pool().execute("SELECT fn_link_google($1, $2)", row["id"], sub)
    if row is None:
        if not g.get("email_verified"):
            return _google_fail("google")
        name = (g.get("name") or email.split("@")[0]).strip()[:100]
        try:
            row = await pool().fetchrow(
                "SELECT * FROM fn_create_user($1, $2, $3, $4)", email, unusable_password(), name, sub
            )
        except asyncpg.UniqueViolationError:
            return _google_fail("google")
    redirect = RedirectResponse("/", status_code=status.HTTP_302_FOUND)
    redirect.delete_cookie(STATE_COOKIE, path="/")
    # reaproveita _issue só para gravar o refresh e o cookie; o app pega a sessão em /auth/refresh
    await _issue(
        redirect, str(row["id"]), row["email"], row["name"], request.headers.get("user-agent"), False
    )
    return redirect


@router.post("/account/delete", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def delete_account(body: DeleteAccountIn, ctx: Ctx = Depends(get_user_ctx)) -> Response:
    """Apaga a conta e tudo da pessoa. Exige a senha (ou, em conta só-Google, a palavra EXCLUIR)."""
    if ctx.is_agent:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só a própria pessoa exclui a conta")
    _limit(f"delete-conta:{ctx.user_id}", 5, JANELA_RESET)
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        pw = await conn.fetchval("SELECT password_hash FROM users WHERE id = $1", ctx.user_id)
        if pw is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário não encontrado")
        if has_usable_password(pw):
            if not body.password or not verify_password(body.password, pw):
                raise HTTPException(status.HTTP_403_FORBIDDEN, "A senha não confere")
        elif (body.confirm or "").strip().upper() != "EXCLUIR":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Digite EXCLUIR para confirmar")
        await conn.execute("SELECT fn_delete_account($1)", ctx.user_id)
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    resp.delete_cookie(COOKIE, path="/")
    return resp


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, request: Request, resp: Response) -> TokenOut:
    # Porta pública sem credencial: sem limite, é convite a força bruta. Conta por IP
    # e por e-mail, porque mil IPs numa conta e um IP em mil contas são ataques
    # diferentes. Acertar a senha zera a contagem daquele e-mail.
    ip = _client_ip(request)
    alvo = body.email.strip().lower()
    for chave, limite in ((f"login-ip:{ip}", LOGIN_POR_IP), (f"login-conta:{alvo}", LOGIN_POR_CONTA)):
        if bate_no_limite(chave, limite, JANELA_LOGIN):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Tentativas demais. Espere alguns minutos e tente de novo.",
                headers={"Retry-After": str(quanto_falta(chave, JANELA_LOGIN))},
            )
    row = await pool().fetchrow("SELECT * FROM fn_auth_lookup($1)", body.email)
    if row is None or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha incorretos")
    esquece(f"login-conta:{alvo}")
    return await _issue(resp, str(row["id"]), row["email"], row["name"], request.headers.get("user-agent"))


@router.post("/refresh", response_model=TokenOut)
async def refresh(
    request: Request, resp: Response, dieta_refresh: str | None = Cookie(default=None)
) -> TokenOut:
    parts = split_refresh_token(dieta_refresh or "")
    if parts is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão expirada; entre de novo")
    user_id, token_hash = parts
    async with user_conn(user_id) as conn:
        row = await conn.fetchrow(
            "SELECT t.id, u.email, u.name, u.password_hash"
            " FROM refresh_tokens t JOIN users u ON u.id = t.user_id"
            " WHERE t.token_hash = $1 AND t.revoked_at IS NULL AND t.expires_at > now()",
            token_hash,
        )
        if row is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão expirada; entre de novo")
        await conn.execute("UPDATE refresh_tokens SET revoked_at = now() WHERE id = $1", row["id"])
    return await _issue(
        resp,
        user_id,
        row["email"],
        row["name"],
        request.headers.get("user-agent"),
        has_usable_password(row["password_hash"]),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def logout(dieta_refresh: str | None = Cookie(default=None)) -> Response:
    parts = split_refresh_token(dieta_refresh or "")
    if parts is not None:
        user_id, token_hash = parts
        async with user_conn(user_id) as conn:
            await conn.execute(
                "UPDATE refresh_tokens SET revoked_at = now() WHERE token_hash = $1 AND revoked_at IS NULL",
                token_hash,
            )
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    resp.delete_cookie(COOKIE, path="/")
    return resp


@router.post("/password", response_model=TokenOut)
async def change_password(
    body: PasswordIn,
    request: Request,
    resp: Response,
    ctx: Ctx = Depends(get_user_ctx),
) -> TokenOut:
    """Troca a senha. Exige a atual, derruba as sessões abertas e devolve uma nova aqui."""
    if body.new_password == body.current_password:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "A senha nova é igual à atual")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        row = await conn.fetchrow("SELECT email, name, password_hash FROM users WHERE id = $1", ctx.user_id)
        if row is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário não encontrado")
        if not verify_password(body.current_password, row["password_hash"]):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "A senha atual não confere")
        await conn.execute(
            "UPDATE users SET password_hash = $2 WHERE id = $1",
            ctx.user_id,
            hash_password(body.new_password),
        )
        # Trocar a senha derruba o que estava aberto em outro lugar; este aparelho segue
        # logado com um refresh novo, logo abaixo.
        await conn.execute(
            "UPDATE refresh_tokens SET revoked_at = now() WHERE user_id = $1 AND revoked_at IS NULL",
            ctx.user_id,
        )
    return await _issue(resp, ctx.user_id, row["email"], row["name"], request.headers.get("user-agent"))


@router.get("/me", response_model=UserOut)
async def me(ctx: Ctx = Depends(get_user_ctx)) -> UserOut:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        row = await conn.fetchrow(
            "SELECT id, email, name, password_hash FROM users WHERE id = $1", ctx.user_id
        )
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário não encontrado")
    return UserOut(
        id=str(row["id"]),
        email=row["email"],
        name=row["name"],
        has_password=has_usable_password(row["password_hash"]),
    )


@router.get("/timezone")
async def get_timezone(ctx: Ctx = Depends(get_user_ctx)) -> dict[str, str]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        timezone = await conn.fetchval("SELECT timezone FROM users WHERE id = $1", ctx.user_id)
    if timezone is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário não encontrado")
    return {"timezone": timezone}


@router.patch("/timezone")
async def set_timezone(body: TimezoneIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, str]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        updated = await conn.fetchval(
            "UPDATE users SET timezone = $2, updated_at = now() WHERE id = $1 RETURNING timezone",
            ctx.user_id,
            body.timezone,
        )
    if updated is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário não encontrado")
    return {"timezone": updated}


def now_utc() -> datetime:
    return datetime.now(UTC)
