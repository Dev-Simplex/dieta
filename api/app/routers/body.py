"""Corpo: peso com tendência, medidas e % de gordura.

A tendência é **só leitura**: pesagem não mexe em meta (decisão de 07/09, sem gasto
adaptativo). Quem muda a meta é a pessoa, em Ajustes.
"""

from __future__ import annotations

import datetime
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from ..db import row, rows, user_conn
from ..deps import Ctx, get_user_ctx, today_local
from ..motor.body import ema_trend, navy_body_fat, weekly_change
from ..services.nutrition import num

router = APIRouter(prefix="/body", tags=["corpo"])

MEDIDAS = (
    "neck_cm",
    "chest_cm",
    "waist_cm",
    "abdomen_cm",
    "hips_cm",
    "arm_l_cm",
    "arm_r_cm",
    "thigh_l_cm",
    "thigh_r_cm",
    "calf_cm",
)


class WeightIn(BaseModel):
    # `datetime.date` qualificado de propósito: aqui `date` é o nome do campo e
    # sombrearia o tipo, e o Pydantic não conseguiria avaliar a anotação.
    date: datetime.date | None = None
    kg: Decimal = Field(gt=0, le=Decimal("400"))
    note: str | None = None


class MeasurementIn(BaseModel):
    date: datetime.date | None = None
    neck_cm: Decimal | None = Field(default=None, gt=0, le=Decimal("120"))
    chest_cm: Decimal | None = Field(default=None, gt=0, le=Decimal("250"))
    waist_cm: Decimal | None = Field(default=None, gt=0, le=Decimal("250"))
    abdomen_cm: Decimal | None = Field(default=None, gt=0, le=Decimal("250"))
    hips_cm: Decimal | None = Field(default=None, gt=0, le=Decimal("250"))
    arm_l_cm: Decimal | None = Field(default=None, gt=0, le=Decimal("120"))
    arm_r_cm: Decimal | None = Field(default=None, gt=0, le=Decimal("120"))
    thigh_l_cm: Decimal | None = Field(default=None, gt=0, le=Decimal("150"))
    thigh_r_cm: Decimal | None = Field(default=None, gt=0, le=Decimal("150"))
    calf_cm: Decimal | None = Field(default=None, gt=0, le=Decimal("120"))
    body_fat_pct_manual: Decimal | None = Field(default=None, gt=0, lt=Decimal("70"))
    note: str | None = None


def weight_out(r: dict[str, Any]) -> dict[str, Any]:
    return {"date": r["date"], "kg": num(r["kg"]), "note": r["note"]}


def measurement_out(r: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"id": str(r["id"]), "date": r["date"], "note": r["note"]}
    for c in MEDIDAS:
        out[c] = num(r[c])
    out["body_fat_pct_manual"] = num(r["body_fat_pct_manual"])
    return out


async def _weights(conn, user_id: str, since: date | None = None) -> list[dict[str, Any]]:
    if since:
        return rows(
            await conn.fetch(
                "SELECT * FROM weight_logs WHERE user_id = $1 AND date >= $2 ORDER BY date",
                user_id,
                since,
            )
        )
    return rows(await conn.fetch("SELECT * FROM weight_logs WHERE user_id = $1 ORDER BY date", user_id))


@router.get("/weight")
async def list_weight(
    n: int = Query(default=90, ge=1, le=730),
    ctx: Ctx = Depends(get_user_ctx),
) -> dict[str, Any]:
    """Pesagens do período e a tendência (EMA) calculada sobre a série inteira.

    A tendência usa **todas** as pesagens, não só as do recorte: cortar a série mudaria
    o valor de hoje, e a tendência de uma pessoa não depende de quanto ela está olhando.
    """
    desde = today_local() - timedelta(days=n - 1)
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        todas = await _weights(conn, ctx.user_id)
    pontos = [(r["date"], r["kg"]) for r in todas]
    trend = ema_trend(pontos)
    por_data = {d: t for d, t in trend}
    recorte = [r for r in todas if r["date"] >= desde]
    semana = weekly_change(trend)
    return {
        "days": [{**weight_out(r), "trend_kg": num(por_data.get(r["date"]))} for r in recorte],
        "last": weight_out(todas[-1]) if todas else None,
        "trend_kg": num(trend[-1][1]) if trend else None,
        "weekly_change_kg": num(semana),
        "count": len(todas),
    }


@router.post("/weight", status_code=status.HTTP_201_CREATED)
async def log_weight(body: WeightIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Uma pesagem por dia: repetir o mesmo dia corrige o valor, não empilha."""
    on = body.date or today_local()
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        r = row(
            await conn.fetchrow(
                "INSERT INTO weight_logs (user_id, date, kg, note) VALUES ($1, $2, $3, $4)"
                " ON CONFLICT (user_id, date) DO UPDATE SET kg = EXCLUDED.kg, note = EXCLUDED.note,"
                " updated_at = now() RETURNING *",
                ctx.user_id,
                on,
                body.kg,
                body.note,
            )
        )
    return weight_out(r)


@router.delete("/weight/{on}")
async def delete_weight(on: date, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        apagou = await conn.execute("DELETE FROM weight_logs WHERE user_id = $1 AND date = $2", ctx.user_id, on)
    if apagou.endswith("0"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Não havia pesagem nesse dia")
    return {"deleted": True}


@router.get("/measurements")
async def list_measurements(
    n: int = Query(default=24, ge=1, le=200),
    ctx: Ctx = Depends(get_user_ctx),
) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        medidas = rows(
            await conn.fetch(
                "SELECT * FROM measurements WHERE user_id = $1 ORDER BY date DESC, created_at DESC LIMIT $2",
                ctx.user_id,
                n,
            )
        )
        perfil = row(await conn.fetchrow("SELECT sex, height_cm FROM profiles WHERE user_id = $1", ctx.user_id))
    saida = []
    for m in medidas:
        item = measurement_out(m)
        item["body_fat_pct"] = _gordura(perfil, m)
        saida.append(item)
    return {"items": saida}


@router.post("/measurements", status_code=status.HTTP_201_CREATED)
async def log_measurement(body: MeasurementIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Um conjunto de medidas por dia: repetir o mesmo dia corrige o anterior."""
    dados = body.model_dump()
    on = dados.pop("date") or today_local()
    if not any(v is not None for k, v in dados.items() if k != "note"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Escreva ao menos uma medida")
    colunas = [*MEDIDAS, "body_fat_pct_manual", "note"]
    valores = [dados[c] for c in colunas]
    sets = ", ".join(f"{c} = ${i + 4}" for i, c in enumerate(colunas))
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        antiga = await conn.fetchval(
            "SELECT id FROM measurements WHERE user_id = $1 AND date = $2", ctx.user_id, on
        )
        if antiga:
            r = row(
                await conn.fetchrow(
                    f"UPDATE measurements SET {sets}, updated_at = now()"
                    " WHERE user_id = $1 AND date = $2 AND id = $3 RETURNING *",
                    ctx.user_id,
                    on,
                    antiga,
                    *valores,
                )
            )
        else:
            campos = ", ".join(colunas)
            marcas = ", ".join(f"${i + 3}" for i in range(len(colunas)))
            r = row(
                await conn.fetchrow(
                    f"INSERT INTO measurements (user_id, date, {campos})"
                    f" VALUES ($1, $2, {marcas}) RETURNING *",
                    ctx.user_id,
                    on,
                    *valores,
                )
            )
        perfil = row(await conn.fetchrow("SELECT sex, height_cm FROM profiles WHERE user_id = $1", ctx.user_id))
    item = measurement_out(r)
    item["body_fat_pct"] = _gordura(perfil, r)
    return item


@router.delete("/measurements/{measurement_id}")
async def delete_measurement(measurement_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        apagou = await conn.execute(
            "DELETE FROM measurements WHERE user_id = $1 AND id = $2", ctx.user_id, measurement_id
        )
    if apagou.endswith("0"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Medida não encontrada")
    return {"deleted": True}


def _gordura(perfil: dict[str, Any] | None, m: dict[str, Any]) -> Decimal | float | None:
    """% de gordura pela fórmula da Marinha, quando as medidas que ela exige existem.

    Homem usa a cintura no umbigo (abdômen, com a cintura como alternativa); mulher exige
    o quadril. Medida faltando devolve `null` — nunca um número inventado.
    """
    if not perfil or m["neck_cm"] is None:
        return None
    cintura = m["abdomen_cm"] if perfil["sex"] == "male" else m["waist_cm"]
    cintura = cintura or m["waist_cm"] or m["abdomen_cm"]
    if cintura is None:
        return None
    try:
        return num(
            navy_body_fat(
                perfil["sex"],
                perfil["height_cm"],
                m["neck_cm"],
                cintura,
                m["hips_cm"],
            )
        )
    except ValueError:
        return None


@router.get("/summary")
async def summary(ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """O cabeçalho da tela Corpo: onde o peso está, para onde ele anda e a última medida."""
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        pesos = await _weights(conn, ctx.user_id)
        medida = row(
            await conn.fetchrow(
                "SELECT * FROM measurements WHERE user_id = $1 ORDER BY date DESC, created_at DESC LIMIT 1",
                ctx.user_id,
            )
        )
        perfil = row(await conn.fetchrow("SELECT sex, height_cm FROM profiles WHERE user_id = $1", ctx.user_id))
        meta_peso = await conn.fetchval(
            "SELECT weight_kg FROM goal_periods WHERE user_id = $1 ORDER BY starts_on DESC LIMIT 1",
            ctx.user_id,
        )
    trend = ema_trend([(r["date"], r["kg"]) for r in pesos])
    ultima = None
    if medida:
        ultima = measurement_out(medida)
        ultima["body_fat_pct"] = _gordura(perfil, medida)
    imc = None
    if pesos and perfil and perfil["height_cm"]:
        altura_m = Decimal(perfil["height_cm"]) / 100
        imc = num((Decimal(pesos[-1]["kg"]) / (altura_m * altura_m)).quantize(Decimal("0.1")))
    return {
        "last_weight": weight_out(pesos[-1]) if pesos else None,
        "trend_kg": num(trend[-1][1]) if trend else None,
        "weekly_change_kg": num(weekly_change(trend)),
        "bmi": imc,
        "goal_weight_kg": num(meta_peso),
        "last_measurement": ultima,
        "weighings": len(pesos),
    }
