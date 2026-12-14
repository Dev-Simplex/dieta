"""Senhas (bcrypt), JWT de acesso curto e refresh tokens opacos."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from .config import get_settings


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


# Conta criada só pelo Google não tem senha: o hash é este valor, que não é bcrypt e
# portanto nunca confere com nada.
UNUSABLE_PASSWORD = "!google"


def unusable_password() -> str:
    return UNUSABLE_PASSWORD


def has_usable_password(hashed: str) -> bool:
    return not hashed.startswith("!")


def verify_password(plain: str, hashed: str) -> bool:
    if not has_usable_password(hashed):
        return False
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: str, email: str) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "email": email,
        "iat": now,
        "exp": now + timedelta(minutes=s.access_token_minutes),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_alg)


def decode_access_token(token: str) -> dict:
    s = get_settings()
    return jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_alg])


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_refresh_token(user_id: str) -> tuple[str, str, datetime]:
    """(token em claro para o cookie, hash para o banco, expiração).
    O token carrega o user_id para a API aplicar o contexto RLS antes de consultar."""
    secret = secrets.token_urlsafe(32)
    raw = f"{user_id}.{secret}"
    expires = datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days)
    return raw, sha256(raw), expires


def split_refresh_token(raw: str) -> tuple[str, str] | None:
    if "." not in raw:
        return None
    user_id, _ = raw.split(".", 1)
    return user_id, sha256(raw)


def new_reset_token() -> tuple[str, str, datetime]:
    """(token em claro para o link do e-mail, hash para o banco, expiração em 30 min)."""
    raw = secrets.token_urlsafe(32)
    return raw, sha256(raw), datetime.now(UTC) + timedelta(minutes=30)


def new_agent_key() -> tuple[str, str]:
    """(chave em claro, hash). Formato: dt_<48 chars>."""
    raw = "dt_" + secrets.token_urlsafe(36)
    return raw, sha256(raw)
