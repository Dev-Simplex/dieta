"""Configuração lida de variáveis de ambiente.

Em DEV os defaults funcionam contra o docker-compose (Postgres em localhost:5442).
Em PROD tudo vem por variável de ambiente; nunca commitar credenciais.
"""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

# .env na raiz do repo (um nível acima de api/), se existir.
ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


class Settings:
    def __init__(self) -> None:
        # Conexão administrativa: dona do schema, roda migrations, sementes e bootstrap de papéis.
        self.admin_database_url: str = os.environ.get(
            "DATABASE_URL", "postgresql://dieta:dieta_dev@localhost:5442/dieta"
        )
        # Conexão da API: papel dieta_app, sujeito a RLS.
        self.app_database_url: str = os.environ.get(
            "APP_DATABASE_URL", "postgresql://dieta_app:dieta_app_dev@localhost:5442/dieta"
        )
        self.app_db_password: str = os.environ.get("APP_DB_PASSWORD", "dieta_app_dev")
        self.hermes_db_password: str = os.environ.get("HERMES_DB_PASSWORD", "hermes_dev")

        self.jwt_secret: str = os.environ.get("JWT_SECRET", "dev-secret-trocar-em-prod")
        self.jwt_alg: str = "HS256"
        self.access_token_minutes: int = int(os.environ.get("ACCESS_TOKEN_MINUTES", "30"))
        self.refresh_token_days: int = int(os.environ.get("REFRESH_TOKEN_DAYS", "30"))
        self.cookie_secure: bool = os.environ.get("COOKIE_SECURE", "false").lower() == "true"

        # Cadastro aberto: e-mail (esqueci minha senha) e Google. Tudo opcional: sem SMTP o
        # pedido de redefinição só registra o aviso; sem cliente Google o botão não aparece.
        self.public_url: str = os.environ.get("PUBLIC_URL", "http://localhost:5173").rstrip("/")
        self.smtp_host: str = os.environ.get("SMTP_HOST", "")
        self.smtp_port: int = int(os.environ.get("SMTP_PORT") or "587")
        self.smtp_user: str = os.environ.get("SMTP_USER", "")
        self.smtp_password: str = os.environ.get("SMTP_PASSWORD", "")
        self.smtp_from: str = os.environ.get("SMTP_FROM", "")
        self.google_client_id: str = os.environ.get("GOOGLE_CLIENT_ID", "")
        self.google_client_secret: str = os.environ.get("GOOGLE_CLIENT_SECRET", "")

        self.cors_origins: list[str] = [
            o.strip()
            for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://localhost:4173").split(",")
            if o.strip()
        ]
        self.timezone: str = "America/Cuiaba"
        self.migrations_dir: Path = Path(os.environ.get("MIGRATIONS_DIR") or (ROOT / "db" / "migrations"))
        self.seeds_dir: Path = Path(os.environ.get("SEEDS_DIR") or (ROOT / "db" / "seeds"))
        self.assets_dir: Path = Path(os.environ.get("ASSETS_DIR") or (ROOT / "assets"))


@lru_cache
def get_settings() -> Settings:
    return Settings()
