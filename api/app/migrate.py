"""Runner de migrations (mesmo desenho do Fluxo V3, com bootstrap de papéis).

Conecta com a URL administrativa (DATABASE_URL), garante os papéis `dieta_app`
e `hermes` com as senhas do ambiente, e aplica em ordem os arquivos .sql de
db/migrations/ ainda não registrados em `schema_migrations`. Cada migration roda
numa transação junto do seu registro. As migrations NÃO contêm BEGIN/COMMIT.

Uso:
    uv run python -m app.migrate
"""

import asyncio

import asyncpg

from .config import get_settings

ROLES = ("dieta_app", "hermes")


async def bootstrap_roles(conn: asyncpg.Connection) -> None:
    s = get_settings()
    passwords = {"dieta_app": s.app_db_password, "hermes": s.hermes_db_password}
    for role in ROLES:
        exists = await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", role)
        if not exists:
            await conn.execute(f'CREATE ROLE "{role}" LOGIN')
        # Senha vem do ambiente; identificador é fixo (não há injeção possível).
        pwd = passwords[role].replace("'", "''")
        await conn.execute(f"ALTER ROLE \"{role}\" WITH LOGIN PASSWORD '{pwd}'")


async def run_migrations(dsn: str | None = None) -> list[str]:
    s = get_settings()
    conn = await asyncpg.connect(dsn or s.admin_database_url)
    try:
        await bootstrap_roles(conn)
        await conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "  filename   TEXT PRIMARY KEY,"
            "  applied_at TIMESTAMPTZ NOT NULL DEFAULT now()"
            ")"
        )
        applied = {r["filename"] for r in await conn.fetch("SELECT filename FROM schema_migrations")}
        ran: list[str] = []
        for f in sorted(s.migrations_dir.glob("*.sql")):
            if f.name in applied:
                continue
            sql = f.read_text(encoding="utf-8")
            async with conn.transaction():
                await conn.execute(sql)
                await conn.execute("INSERT INTO schema_migrations (filename) VALUES ($1)", f.name)
            ran.append(f.name)
        return ran
    finally:
        await conn.close()


def _main() -> None:
    ran = asyncio.run(run_migrations())
    print("Migrations aplicadas:", ", ".join(ran) if ran else "(nenhuma nova)")


if __name__ == "__main__":
    _main()
