"""Comandos administrativos (sem cadastro aberto: usuários nascem por aqui).

Roda com a conexão administrativa (dona do schema, fora da RLS).

    uv run python -m app.cli create-user --email p@exemplo.com --name "Ana"
    uv run python -m app.cli create-family --name "Casa" --admin p@exemplo.com --member g@exemplo.com
    uv run python -m app.cli add-member --family "Casa" --email g@exemplo.com
    uv run python -m app.cli grant-hermes --email p@exemplo.com
    uv run python -m app.cli create-agent-key --email p@exemplo.com --name hermes --scopes read,write:diary
"""

from __future__ import annotations

import argparse
import asyncio
import getpass

import asyncpg

from .config import get_settings
from .security import hash_password, new_agent_key


async def _conn() -> asyncpg.Connection:
    conn = await asyncpg.connect(get_settings().admin_database_url)
    await conn.execute("SELECT set_config('app.actor', 'system:cli', false)")
    return conn


async def _user_id(conn: asyncpg.Connection, email: str) -> str:
    uid = await conn.fetchval("SELECT id FROM users WHERE lower(email) = lower($1)", email)
    if uid is None:
        raise SystemExit(f"usuário não encontrado: {email}")
    return str(uid)


async def create_user(args: argparse.Namespace) -> None:
    password = args.password or getpass.getpass("Senha: ")
    if len(password) < 8:
        raise SystemExit("senha com pelo menos 8 caracteres")
    conn = await _conn()
    try:
        uid = await conn.fetchval(
            "INSERT INTO users (email, password_hash, name) VALUES ($1, $2, $3) RETURNING id",
            args.email,
            hash_password(password),
            args.name,
        )
        print(f"usuário criado: {uid} ({args.email})")
    finally:
        await conn.close()


async def create_family(args: argparse.Namespace) -> None:
    conn = await _conn()
    try:
        admin_id = await _user_id(conn, args.admin)
        async with conn.transaction():
            fid = await conn.fetchval(
                "INSERT INTO families (name, created_by_user_id) VALUES ($1, $2) RETURNING id",
                args.name,
                admin_id,
            )
            await conn.execute(
                "INSERT INTO family_members (family_id, user_id, role) VALUES ($1, $2, 'admin')",
                fid,
                admin_id,
            )
            for email in args.member or []:
                mid = await _user_id(conn, email)
                await conn.execute(
                    "INSERT INTO family_members (family_id, user_id, role, invited_by_user_id)"
                    " VALUES ($1, $2, 'member', $3)",
                    fid,
                    mid,
                    admin_id,
                )
        print(f"família criada: {fid} ({args.name})")
    finally:
        await conn.close()


async def add_member(args: argparse.Namespace) -> None:
    """Põe alguém numa família que já existe — o caso de quem chega depois."""
    conn = await _conn()
    try:
        fid = await conn.fetchval("SELECT id FROM families WHERE name = $1", args.family)
        if fid is None:
            raise SystemExit(f"família não encontrada: {args.family}")
        uid = await _user_id(conn, args.email)
        ja = await conn.fetchval(
            "SELECT role FROM family_members WHERE family_id = $1 AND user_id = $2", fid, uid
        )
        if ja:
            print(f"{args.email} já está em {args.family} como {ja}")
            return
        await conn.execute(
            "INSERT INTO family_members (family_id, user_id, role) VALUES ($1, $2, $3)",
            fid,
            uid,
            args.role,
        )
        print(f"{args.email} entrou em {args.family} como {args.role}")
    finally:
        await conn.close()


async def grant_hermes(args: argparse.Namespace) -> None:
    conn = await _conn()
    try:
        uid = await _user_id(conn, args.email)
        await conn.execute(
            "INSERT INTO db_role_grants (user_id, role_name) VALUES ($1, 'hermes') ON CONFLICT DO NOTHING",
            uid,
        )
        print(f"papel hermes autorizado a ler os dados de {args.email}")
    finally:
        await conn.close()


async def create_agent_key(args: argparse.Namespace) -> None:
    conn = await _conn()
    try:
        uid = await _user_id(conn, args.email)
        raw, key_hash = new_agent_key()
        scopes = [s.strip() for s in args.scopes.split(",") if s.strip()]
        await conn.execute(
            "INSERT INTO agent_keys (user_id, name, key_hash, scopes) VALUES ($1, $2, $3, $4)",
            uid,
            args.name,
            key_hash,
            scopes,
        )
        print("chave criada (guarde agora; não é mostrada de novo):")
        print(raw)
    finally:
        await conn.close()


def main() -> None:
    p = argparse.ArgumentParser(prog="app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("create-user")
    c.add_argument("--email", required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--password", help="se omitido, pergunta sem ecoar")
    c.set_defaults(fn=create_user)

    f = sub.add_parser("create-family")
    f.add_argument("--name", required=True)
    f.add_argument("--admin", required=True, help="e-mail de quem administra")
    f.add_argument("--member", action="append", help="e-mail de membro (repetível)")
    f.set_defaults(fn=create_family)

    g = sub.add_parser("grant-hermes")
    g.add_argument("--email", required=True)
    g.set_defaults(fn=grant_hermes)

    m = sub.add_parser("add-member")
    m.add_argument("--family", required=True)
    m.add_argument("--email", required=True)
    m.add_argument("--role", default="member", choices=["admin", "member"])
    m.set_defaults(fn=add_member)

    k = sub.add_parser("create-agent-key")
    k.add_argument("--email", required=True)
    k.add_argument("--name", required=True)
    k.add_argument("--scopes", default="read", help="read,write:diary,write:body,write:workout")
    k.set_defaults(fn=create_agent_key)

    args = p.parse_args()
    asyncio.run(args.fn(args))


if __name__ == "__main__":
    main()
