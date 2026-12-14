"""Semente global: TACO 4ª edição (NEPA/UNICAMP) via brolesi/taco, CSV processado.

Carrega db/seeds/taco/taco_composicao.csv em `foods` com scope = global e
source = taco (external_id = numero_alimento). Idempotente: reexecutar atualiza.

Mapeamento (dicionário de dados do repositório):
  energia_kcal → kcal · carboidrato_g → carb_g · proteina_g → protein_g ·
  lipideos_g → fat_g · fibra_g → fiber_g · sodio_mg → sodium_mg · categoria → category ·
  preparo → state (cru → raw; cozido/frito/grelhado/assado/refogado → cooked; torrado → dry).
  Demais colunas numéricas vão para `extra` (por 100 g). "Tr" (traço) vem como 1e-05 e
  fica ~0; vazio é NULL e nunca vira zero em silêncio: os nomes entram em extra.missing.

Grupo de substituição (group_id) é atribuído por categoria + preparo, de forma
conservadora; itens sem correspondência ficam sem grupo (a pessoa define depois).

Uso (a partir de api/):
    uv run python ../etl/seed_taco.py
"""

from __future__ import annotations

import asyncio
import csv
import json
import os
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

import asyncpg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
# Em produção o diretório vem montado no contêiner (SEEDS_DIR=/seeds); no PC é o do repositório.
SEEDS = Path(os.environ.get("SEEDS_DIR") or (ROOT / "db" / "seeds"))
CSV_PATH = SEEDS / "taco" / "taco_composicao.csv"

REQUIRED = {
    "energia_kcal": "kcal",
    "carboidrato_g": "carb_g",
    "proteina_g": "protein_g",
    "lipideos_g": "fat_g",
}
OPTIONAL = {"fibra_g": "fiber_g", "sodio_mg": "sodium_mg"}
META_COLS = {"numero_alimento", "descricao", "base", "preparo", "qualificadores", "categoria"}

STATE_BY_PREP = {
    "cru": "raw",
    "cozido": "cooked",
    "frito": "cooked",
    "grelhado": "cooked",
    "assado": "cooked",
    "refogado": "cooked",
    "torrado": "dry",
}

# categoria TACO → slug do grupo (só quando é inequívoco)
GROUP_BY_CATEGORY = {
    "Cereais e derivados": "cereais-tuberculos",
    "Leguminosas e derivados": "leguminosas",
    "Frutas e derivados": "frutas",
    "Verduras, hortaliças e derivados": "vegetais",
    "Gorduras e óleos": "gorduras",
    "Nozes e sementes": "gorduras",
    "Leite e derivados": "laticinios",
    "Ovos e derivados": "proteinas-magras",
    "Pescados e frutos do mar": "proteinas-magras",
    "Produtos açucarados": "acucares-doces",
}


def to_dec(v: str) -> Decimal | None:
    v = (v or "").strip()
    if not v:
        return None
    try:
        return Decimal(v)
    except InvalidOperation:
        return None


def group_for(row: dict[str, str]) -> str | None:
    cat = row["categoria"]
    if cat == "Carnes e derivados":
        fat = to_dec(row["lipideos_g"])
        return "proteinas-gordas" if fat is not None and fat >= 10 else "proteinas-magras"
    return GROUP_BY_CATEGORY.get(cat)


def parse_rows() -> list[dict]:
    out = []
    with CSV_PATH.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            missing: list[str] = []
            clamped: dict[str, float] = {}
            core: dict[str, Decimal | None] = {}
            for src, dst in REQUIRED.items():
                v = to_dec(row[src])
                if v is None:
                    missing.append(dst)
                    v = Decimal(0)
                elif v < 0:
                    # a TACO calcula carboidrato por diferença; em alguns pescados dá negativo
                    clamped[dst] = float(v)
                    v = Decimal(0)
                core[dst] = v
            for src, dst in OPTIONAL.items():
                v = to_dec(row[src])
                if v is not None and v < 0:
                    clamped[dst] = float(v)
                    v = Decimal(0)
                core[dst] = v
            extra: dict[str, float] = {}
            for col, val in row.items():
                if col in META_COLS or col in REQUIRED or col in OPTIONAL:
                    continue
                v = to_dec(val)
                if v is not None:
                    extra[col] = float(v)
            if missing:
                extra["missing"] = missing
            if clamped:
                extra["clamped"] = clamped
            out.append(
                {
                    "external_id": row["numero_alimento"],
                    "name": row["descricao"],
                    "category": row["categoria"] or None,
                    "state": STATE_BY_PREP.get(row["preparo"], "other"),
                    "group_slug": group_for(row),
                    "extra": extra,
                    **core,
                }
            )
    return out


async def main() -> None:
    rows = parse_rows()
    dsn = os.environ.get("DATABASE_URL", "postgresql://dieta:dieta_dev@localhost:5442/dieta")
    conn = await asyncpg.connect(dsn)
    try:
        await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
        groups = {r["slug"]: r["id"] for r in await conn.fetch("SELECT id, slug FROM food_groups")}
        async with conn.transaction():
            await conn.execute("SELECT set_config('app.actor', 'system:seed_taco', true)")
            n = 0
            for r in rows:
                await conn.execute(
                    """
                    INSERT INTO foods (scope, source, external_id, name, category, state, group_id,
                                       kcal, carb_g, protein_g, fat_g, fiber_g, sodium_mg, extra)
                    VALUES ('global', 'taco', $1, $2, $3, $4::food_state, $5,
                            $6, $7, $8, $9, $10, $11, $12)
                    ON CONFLICT (source, external_id) WHERE external_id IS NOT NULL DO UPDATE SET
                      name = EXCLUDED.name, category = EXCLUDED.category, state = EXCLUDED.state,
                      group_id = coalesce(foods.group_id, EXCLUDED.group_id),
                      kcal = EXCLUDED.kcal, carb_g = EXCLUDED.carb_g, protein_g = EXCLUDED.protein_g,
                      fat_g = EXCLUDED.fat_g, fiber_g = EXCLUDED.fiber_g, sodium_mg = EXCLUDED.sodium_mg,
                      extra = EXCLUDED.extra
                    """,
                    r["external_id"],
                    r["name"],
                    r["category"],
                    r["state"],
                    groups.get(r["group_slug"]) if r["group_slug"] else None,
                    r["kcal"],
                    r["carb_g"],
                    r["protein_g"],
                    r["fat_g"],
                    r["fiber_g"],
                    r["sodium_mg"],
                    r["extra"],
                )
                n += 1
        total = await conn.fetchval("SELECT count(*) FROM foods WHERE scope = 'global' AND source = 'taco'")
        incomplete = sum(1 for r in rows if "missing" in r["extra"])
        clamped = sum(1 for r in rows if "clamped" in r["extra"])
        print(
            f"TACO: {n} linhas processadas; {total} alimentos globais no banco; "
            f"{incomplete} com macro faltando; {clamped} com valor negativo zerado."
        )
    finally:
        await conn.close()


if __name__ == "__main__":
    if not CSV_PATH.exists():
        sys.exit(f"CSV não encontrado: {CSV_PATH}")
    asyncio.run(main())
