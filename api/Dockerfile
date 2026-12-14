# API do Dieta. Dependências resolvidas pelo uv (uv.lock), sem pip solto.
FROM python:3.11-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    TZ=America/Cuiaba

# tzdata: o motor decide "hoje" no fuso de Cuiabá. Sem isso o dia vira na hora errada
# (e no Windows a rota nem responde). curl: healthcheck.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tzdata curl \
 && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv

WORKDIR /app

# Camada de dependências: só muda quando o lock muda.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY app ./app

# Migrations e sementes ficam fora da imagem (montadas do host): aplicar uma nova
# não exige reconstruir nada.
ENV MIGRATIONS_DIR=/migrations \
    SEEDS_DIR=/seeds

RUN useradd --create-home --uid 10001 dieta && chown -R dieta:dieta /app
USER dieta

EXPOSE 8042
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=5 \
  CMD curl -fsS http://127.0.0.1:8042/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8042", "--proxy-headers", "--forwarded-allow-ips", "*"]
