"""Perfil e períodos de meta. A pessoa define; o app calcula e mostra (fórmula sempre visível)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator

from ..db import row, rows, user_conn
from ..deps import Ctx, get_user_ctx, today_local
from ..motor import Goal, Profile, compute_targets
from ..services.nutrition import current_targets, num, targets_out

router = APIRouter(tags=["metas"])


class ProfileIn(BaseModel):
    sex: Literal["male", "female"]
    birth_date: date
    height_cm: Decimal = Field(gt=0)


class GoalParams(BaseModel):
    """O que entra no cálculo da meta. A pessoa define; o motor calcula."""

    weight_kg: Decimal = Field(gt=0)
    bmr_formula: Literal["mifflin", "harris", "katch"] = "mifflin"
    activity_factor: Decimal = Field(default=Decimal("1.2"), ge=1, le=3)
    body_fat_pct: Decimal | None = None
    adjustment_kcal: int = 0
    adjustment_pct: Decimal = Decimal("0")
    target_kcal_override: Decimal | None = Field(default=None, gt=0)
    split_mode: Literal["percent", "g_per_kg"] = "percent"
    carb_pct: Decimal | None = None
    protein_pct: Decimal | None = None
    fat_pct: Decimal | None = None
    protein_g_per_kg: Decimal | None = None
    fat_g_per_kg: Decimal | None = None
    fiber_g: Decimal | None = None
    water_ml: int | None = None

    @model_validator(mode="after")
    def check_split(self) -> GoalParams:
        """As mesmas regras do banco, ditas em português antes de gravar (e também na prévia)."""
        if self.split_mode == "percent":
            faltando = [
                nome
                for nome, valor in (
                    ("carboidrato", self.carb_pct),
                    ("proteína", self.protein_pct),
                    ("gordura", self.fat_pct),
                )
                if valor is None
            ]
            if faltando:
                raise ValueError(f"divisão por percentual exige {', '.join(faltando)}")
            total = self.carb_pct + self.protein_pct + self.fat_pct  # type: ignore[operator]
            if abs(total - 100) > Decimal("0.5"):
                raise ValueError(f"os percentuais somam {total}; precisam fechar 100")
        elif self.protein_g_per_kg is None or self.fat_g_per_kg is None:
            raise ValueError("divisão por g/kg exige proteína e gordura em g por kg")
        if self.bmr_formula == "katch" and self.body_fat_pct is None:
            raise ValueError("a fórmula Katch-McArdle exige o % de gordura")
        return self


class GoalPeriodIn(GoalParams):
    starts_on: date
    notes: str | None = None


def _period_out(p: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in p.items() if k not in {"user_id", "created_at", "updated_at"}}
    out["id"] = str(out["id"])
    for k in (
        "weight_kg",
        "activity_factor",
        "body_fat_pct",
        "adjustment_pct",
        "target_kcal_override",
        "carb_pct",
        "protein_pct",
        "fat_pct",
        "protein_g_per_kg",
        "fat_g_per_kg",
        "fiber_g",
    ):
        out[k] = num(out[k], Decimal("0.01"))
    return out


@router.get("/setup")
async def setup_state(ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """O que a pessoa já preencheu. O web usa isto para levar à sessão inicial quando falta base."""
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        r = row(
            await conn.fetchrow(
                """
                SELECT EXISTS (SELECT 1 FROM profiles WHERE user_id = $1) AS has_profile,
                       EXISTS (SELECT 1 FROM meal_slots
                                WHERE user_id = $1 AND archived_at IS NULL) AS has_slots,
                       EXISTS (SELECT 1 FROM goal_periods WHERE user_id = $1) AS has_goal,
                       EXISTS (SELECT 1 FROM plan_days
                                WHERE user_id = $1 AND archived_at IS NULL) AS has_plan
                """,
                ctx.user_id,
            )
        )
    assert r is not None
    return {**r, "done": r["has_profile"] and r["has_slots"] and r["has_goal"]}


@router.get("/profile")
async def get_profile(ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        r = row(
            await conn.fetchrow(
                "SELECT sex, birth_date, height_cm FROM profiles WHERE user_id = $1", ctx.user_id
            )
        )
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Perfil ainda não preenchido")
    r["height_cm"] = num(r["height_cm"])
    return r


@router.put("/profile")
async def put_profile(body: ProfileIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        await conn.execute(
            "INSERT INTO profiles (user_id, sex, birth_date, height_cm) VALUES ($1, $2::sex_kind, $3, $4)"
            " ON CONFLICT (user_id) DO UPDATE SET sex = EXCLUDED.sex, birth_date = EXCLUDED.birth_date,"
            " height_cm = EXCLUDED.height_cm",
            ctx.user_id,
            body.sex,
            body.birth_date,
            body.height_cm,
        )
    return {"sex": body.sex, "birth_date": body.birth_date, "height_cm": num(body.height_cm)}


@router.get("/goals")
async def list_goals(ctx: Ctx = Depends(get_user_ctx)) -> list[dict[str, Any]]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        periods = rows(
            await conn.fetch(
                "SELECT * FROM goal_periods WHERE user_id = $1 ORDER BY starts_on DESC", ctx.user_id
            )
        )
    return [_period_out(p) for p in periods]


@router.get("/goals/current")
async def current_goal(
    on: date | None = Query(default=None), ctx: Ctx = Depends(get_user_ctx)
) -> dict[str, Any]:
    on = on or today_local()
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        found = await current_targets(conn, ctx.user_id, on)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sem perfil ou sem período de meta para essa data")
    targets, period = found
    return {"on": on, "period": _period_out(period), "targets": targets_out(targets)}


@router.post("/goals/preview")
async def preview_goal(
    body: GoalParams,
    on: date | None = Query(default=None),
    ctx: Ctx = Depends(get_user_ctx),
) -> dict[str, Any]:
    """O que a fórmula dá com estes parâmetros, sem gravar nada.

    É como a tela mostra o cálculo enquanto a pessoa escolhe: o app calcula, ela decide.
    """
    on = on or today_local()
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        prof = row(
            await conn.fetchrow(
                "SELECT sex, birth_date, height_cm FROM profiles WHERE user_id = $1", ctx.user_id
            )
        )
    if prof is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Preencha o perfil antes de calcular a meta"
        )
    profile = Profile(sex=prof["sex"], height_cm=prof["height_cm"], birth_date=prof["birth_date"])
    try:
        targets = compute_targets(Goal(**body.model_dump()), profile, on)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e)) from e
    return {"on": on, "targets": targets_out(targets)}


@router.post("/goals", status_code=status.HTTP_201_CREATED)
async def create_goal(body: GoalPeriodIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        # Fecha o período aberto anterior na véspera (histórico preservado, A6).
        await conn.execute(
            "UPDATE goal_periods SET ends_on = $2 WHERE user_id = $1 AND ends_on IS NULL AND starts_on < $3",
            ctx.user_id,
            body.starts_on - timedelta(days=1),
            body.starts_on,
        )
        try:
            r = await conn.fetchrow(
                """
                INSERT INTO goal_periods (user_id, starts_on, weight_kg, bmr_formula, activity_factor,
                    body_fat_pct,
                    adjustment_kcal, adjustment_pct, target_kcal_override, split_mode, carb_pct, protein_pct,
                    fat_pct, protein_g_per_kg, fat_g_per_kg, fiber_g, water_ml, notes)
                VALUES ($1, $2, $3, $4::bmr_formula, $5, $6, $7, $8, $9, $10::split_mode,
                        $11, $12, $13, $14, $15,
                        $16, $17, $18)
                RETURNING *
                """,
                ctx.user_id,
                body.starts_on,
                body.weight_kg,
                body.bmr_formula,
                body.activity_factor,
                body.body_fat_pct,
                body.adjustment_kcal,
                body.adjustment_pct,
                body.target_kcal_override,
                body.split_mode,
                body.carb_pct,
                body.protein_pct,
                body.fat_pct,
                body.protein_g_per_kg,
                body.fat_g_per_kg,
                body.fiber_g,
                body.water_ml,
                body.notes,
            )
        except Exception as e:  # violação de CHECK/EXCLUDE vira 422 com a mensagem do banco
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e).splitlines()[0]) from e
        found = await current_targets(conn, ctx.user_id, body.starts_on)
    out = {"period": _period_out(dict(r))}
    if found is not None:
        out["targets"] = targets_out(found[0])
    return out
