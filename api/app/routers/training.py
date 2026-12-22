"""Treino: exercícios, rotinas e a sessão ao vivo.

O motor (`app/motor/training.py`) já calculava volume, 1RM estimado e recordes desde a
F1. Aqui entram a porta HTTP e uma regra que só existe no uso: **o anterior ao lado**.
Na academia, entre séries, a pergunta é "quanto eu fiz da última vez?" — e a resposta
precisa estar na mesma linha, não num histórico separado.

Caloria de treino não entra na meta (decisão A7).
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator

from ..db import row, rows, user_conn
from ..deps import Ctx, get_user_ctx, today_for_user
from ..motor.training import (
    ExerciseMuscles,
    ProgressionKind,
    ProgressionRule,
    ProgressionSuggestion,
    best_sets,
    brzycki_1rm,
    epley_1rm,
    muscle_map_sets,
    session_records,
    session_volume,
    suggest_progression,
    volume_by_muscle,
)
from ..motor.types import WorkoutSet
from ..services.nutrition import num

router = APIRouter(prefix="/training", tags=["treino"])


# ---------------------------------------------------------------- modelos de entrada


class ExerciseIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    muscle_group: str | None = None
    equipment: str | None = None
    kind: Literal["strength", "cardio", "mobility"] = "strength"


class RoutineExerciseIn(BaseModel):
    exercise_id: str
    target_sets: int | None = Field(default=None, gt=0, le=20)
    target_reps: int | None = Field(default=None, gt=0, le=100)
    target_rest_s: int | None = Field(default=None, ge=0, le=900)
    notes: str | None = None
    progression_type: ProgressionKind = "none"
    rep_min: int | None = Field(default=None, gt=0, le=100)
    rep_max: int | None = Field(default=None, gt=0, le=100)
    set_min: int | None = Field(default=None, gt=0, le=20)
    set_max: int | None = Field(default=None, gt=0, le=20)
    load_step_kg: Decimal = Field(default=Decimal("2.5"), gt=0, le=100)

    @model_validator(mode="after")
    def _check_ranges(self) -> RoutineExerciseIn:
        if self.rep_min is not None and self.rep_max is not None and self.rep_max < self.rep_min:
            raise ValueError("rep_max precisa ser maior ou igual a rep_min")
        if self.set_min is not None and self.set_max is not None and self.set_max < self.set_min:
            raise ValueError("set_max precisa ser maior ou igual a set_min")
        return self


class RoutineIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    notes: str | None = None
    exercises: list[RoutineExerciseIn] = Field(default_factory=list)


class RoutinePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    notes: str | None = None
    exercises: list[RoutineExerciseIn] | None = None


class WorkoutIn(BaseModel):
    date: datetime.date | None = None
    routine_id: str | None = None


class WorkoutPatch(BaseModel):
    ended: bool | None = None
    rpe: Decimal | None = Field(default=None, ge=1, le=10)
    notes: str | None = None


class SetIn(BaseModel):
    exercise_id: str
    reps: int | None = Field(default=None, ge=0, le=1000)
    load_kg: Decimal | None = Field(default=None, ge=0, le=1000)
    rpe: Decimal | None = Field(default=None, ge=1, le=10)
    done: bool = True
    is_warmup: bool = False


class SetPatch(BaseModel):
    reps: int | None = Field(default=None, ge=0, le=1000)
    load_kg: Decimal | None = Field(default=None, ge=0, le=1000)
    rpe: Decimal | None = Field(default=None, ge=1, le=10)
    done: bool | None = None
    is_warmup: bool | None = None


# ---------------------------------------------------------------- saída


def exercise_out(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(r["id"]),
        "scope": r["scope"],
        "name": r["name"],
        "muscle_group": r["muscle_group"],
        "equipment": r["equipment"],
        "kind": r["kind"],
        # a chave do catálogo, que a tela liga ao desenho do movimento; a da pessoa não tem
        "external_id": r.get("external_id"),
    }


def _one_rm_out(r: dict[str, Any]) -> tuple[Decimal | None, Decimal | None]:
    """1RM estimado da série (Epley, Brzycki); sem reps ou sem carga positiva, não há estimativa."""
    reps, carga = r["reps"], r["load_kg"]
    if not reps or carga is None or carga <= 0:
        return None, None
    return epley_1rm(carga, reps), brzycki_1rm(carga, reps)


def set_out(r: dict[str, Any]) -> dict[str, Any]:
    epley, brzycki = _one_rm_out(r)
    return {
        "id": str(r["id"]),
        "exercise_id": str(r["exercise_id"]),
        "set_no": r["set_no"],
        "reps": r["reps"],
        "load_kg": num(r["load_kg"]),
        "rpe": num(r["rpe"]),
        "done": r["done"],
        "is_warmup": r["is_warmup"],
        "one_rm_kg": num(epley),
        "one_rm_brzycki_kg": num(brzycki),
    }


def progression_out(p: ProgressionSuggestion | None) -> dict[str, Any] | None:
    if p is None:
        return None
    return {
        "kind": p.kind,
        "action": p.action,
        "sets": p.sets,
        "reps": p.reps,
        "load_kg": num(p.load_kg),
        "reason": p.reason,
    }


def rule_from_row(item: dict[str, Any]) -> ProgressionRule:
    return ProgressionRule(
        kind=item.get("progression_type") or "none",
        target_sets=item.get("target_sets") or 3,
        target_reps=item.get("target_reps") or 10,
        rep_min=item.get("rep_min"),
        rep_max=item.get("rep_max"),
        set_min=item.get("set_min"),
        set_max=item.get("set_max"),
        load_step_kg=item.get("load_step_kg") or Decimal("2.5"),
    )


def _motor_sets(sets: list[dict[str, Any]]) -> list[WorkoutSet]:
    return [
        WorkoutSet(
            exercise_id=str(s["exercise_id"]),
            set_no=s["set_no"],
            reps=s["reps"],
            load_kg=s["load_kg"],
            done=s["done"],
            is_warmup=s["is_warmup"],
        )
        for s in sets
    ]


# ---------------------------------------------------------------- exercícios


# Onde a busca de exercício procura: nome (português e inglês), grupo e músculos.
_ONDE_BUSCAR = (
    "norm_text(concat_ws(' ', name, name_en, muscle_group, primary_muscle,"
    " array_to_string(secondary_muscles, ' ')))"
)
# A base tem ~1.300 exercícios: a lista não manda todos a cada letra digitada.
LIMITE_EXERCICIOS = 100


def busca_exercicios_sql(q: str | None) -> tuple[str, list[str]]:
    """Cada palavra precisa aparecer no nome ou num músculo do exercício.

    "rosca halter" acha a rosca alternada com halteres; "peito" e "glúteo" acham os
    exercícios desses músculos mesmo sem a palavra no nome. Ordem: os meus, depois os
    comuns de academia, depois os que têm a busca inteira no nome.
    """
    palavras = (q or "").split()[:6]
    sql = "SELECT * FROM exercises WHERE archived_at IS NULL"
    for i in range(1, len(palavras) + 1):
        sql += f" AND {_ONDE_BUSCAR} LIKE '%' || norm_text(${i}) || '%'"
    ordem = ["scope DESC", "is_common DESC"]
    args = list(palavras)
    if palavras:
        args.append(" ".join(palavras))
        ordem.append(f"name_norm LIKE '%' || norm_text(${len(args)}) || '%' DESC")
    sql += " ORDER BY " + ", ".join([*ordem, "muscle_group", "name"]) + f" LIMIT {LIMITE_EXERCICIOS}"
    return sql, args


@router.get("/exercises")
async def list_exercises(
    q: str | None = Query(default=None),
    ctx: Ctx = Depends(get_user_ctx),
) -> list[dict[str, Any]]:
    """Os meus primeiro, depois a base — a mesma ordem de camadas dos alimentos."""
    sql, args = busca_exercicios_sql(q)
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        return [exercise_out(r) for r in rows(await conn.fetch(sql, *args))]


@router.post("/exercises", status_code=status.HTTP_201_CREATED)
async def create_exercise(body: ExerciseIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        r = row(
            await conn.fetchrow(
                "INSERT INTO exercises (scope, user_id, name, muscle_group, equipment, kind)"
                " VALUES ('user', $1, $2, $3, $4, $5) RETURNING *",
                ctx.user_id,
                body.name.strip(),
                body.muscle_group,
                body.equipment,
                body.kind,
            )
        )
    return exercise_out(r)


# ---------------------------------------------------------------- rotinas


async def _routine_out(conn, r: dict[str, Any]) -> dict[str, Any]:
    itens = rows(
        await conn.fetch(
            "SELECT re.*, e.name, e.muscle_group, e.kind FROM routine_exercises re"
            " JOIN exercises e ON e.id = re.exercise_id"
            " WHERE re.routine_id = $1 ORDER BY re.position, re.id",
            r["id"],
        )
    )
    return {
        "id": str(r["id"]),
        "name": r["name"],
        "notes": r["notes"],
        "archived_at": r["archived_at"],
        "exercises": [
            {
                "id": str(i["id"]),
                "exercise_id": str(i["exercise_id"]),
                "name": i["name"],
                "muscle_group": i["muscle_group"],
                "kind": i["kind"],
                "target_sets": i["target_sets"],
                "target_reps": i["target_reps"],
                "target_rest_s": i["target_rest_s"],
                "notes": i["notes"],
                "progression_type": i["progression_type"],
                "rep_min": i["rep_min"],
                "rep_max": i["rep_max"],
                "set_min": i["set_min"],
                "set_max": i["set_max"],
                "load_step_kg": num(i["load_step_kg"]),
            }
            for i in itens
        ],
    }


async def _grava_exercicios(conn, routine_id: str, itens: list[RoutineExerciseIn]) -> None:
    await conn.execute("DELETE FROM routine_exercises WHERE routine_id = $1", routine_id)
    for pos, it in enumerate(itens):
        await conn.execute(
            "INSERT INTO routine_exercises (routine_id, exercise_id, position, target_sets, target_reps,"
            " target_rest_s, notes, progression_type, rep_min, rep_max, set_min, set_max, load_step_kg)"
            " VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)",
            routine_id,
            it.exercise_id,
            pos * 10,
            it.target_sets,
            it.target_reps,
            it.target_rest_s,
            it.notes,
            it.progression_type,
            it.rep_min,
            it.rep_max,
            it.set_min,
            it.set_max,
            it.load_step_kg,
        )


@router.get("/routines")
async def list_routines(ctx: Ctx = Depends(get_user_ctx)) -> list[dict[str, Any]]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        achadas = rows(
            await conn.fetch("SELECT * FROM routines WHERE archived_at IS NULL ORDER BY name")
        )
        return [await _routine_out(conn, r) for r in achadas]


@router.post("/routines", status_code=status.HTTP_201_CREATED)
async def create_routine(body: RoutineIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        async with conn.transaction():
            rid = await conn.fetchval(
                "INSERT INTO routines (user_id, name, notes) VALUES ($1, $2, $3) RETURNING id",
                ctx.user_id,
                body.name.strip(),
                body.notes,
            )
            await _grava_exercicios(conn, rid, body.exercises)
        return await _routine_out(conn, row(await conn.fetchrow("SELECT * FROM routines WHERE id = $1", rid)))


@router.patch("/routines/{routine_id}")
async def update_routine(routine_id: str, body: RoutinePatch, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    campos = body.model_dump(exclude_unset=True)
    itens = campos.pop("exercises", None)
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        if await conn.fetchval("SELECT 1 FROM routines WHERE id = $1", routine_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Rotina não encontrada")
        async with conn.transaction():
            if campos:
                sets = ", ".join(f"{c} = ${i + 2}" for i, c in enumerate(campos))
                await conn.execute(
                    f"UPDATE routines SET {sets}, updated_at = now() WHERE id = $1", routine_id, *campos.values()
                )
            if itens is not None:
                await _grava_exercicios(conn, routine_id, [RoutineExerciseIn(**i) for i in itens])
        return await _routine_out(conn, row(await conn.fetchrow("SELECT * FROM routines WHERE id = $1", routine_id)))


@router.delete("/routines/{routine_id}")
async def archive_routine(routine_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Arquiva: as sessões já feitas continuam apontando para ela."""
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        r = await conn.fetchval(
            "UPDATE routines SET archived_at = now(), updated_at = now()"
            " WHERE id = $1 AND archived_at IS NULL RETURNING id",
            routine_id,
        )
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rotina não encontrada ou já arquivada")
    return {"archived": True}


# ---------------------------------------------------------------- sessões


async def _workout_out(conn, w: dict[str, Any], com_anterior: bool = False) -> dict[str, Any]:
    sets = rows(
        await conn.fetch(
            "SELECT s.*, e.name, e.muscle_group, e.kind, e.external_id AS exercise_external_id"
            " FROM workout_sets s JOIN exercises e ON e.id = s.exercise_id"
            " WHERE s.workout_id = $1 ORDER BY e.name, s.set_no",
            w["id"],
        )
    )
    musculo = {str(s["exercise_id"]): (s["muscle_group"] or "outros") for s in sets}
    ms = _motor_sets(sets)

    # agrupa por exercício, preservando a ordem da rotina quando ela existe
    ordem = rows(
        await conn.fetch(
            "SELECT exercise_id FROM routine_exercises WHERE routine_id = $1 ORDER BY position, id",
            w["routine_id"],
        )
    ) if w["routine_id"] else []
    pos = {str(o["exercise_id"]): i for i, o in enumerate(ordem)}

    # recordes: cada série contra o histórico do exercício nas sessões anteriores, calculado na leitura.
    # A listagem não mostra o selo, então não paga a consulta (issue #12): `records` sai [] em toda série.
    recordes: list[tuple[str, ...]] = [() for _ in sets]
    if com_anterior and musculo:
        historico = rows(
            await conn.fetch(
                "SELECT s.* FROM workout_sets s JOIN workouts h ON h.id = s.workout_id"
                " WHERE h.user_id = $1 AND s.exercise_id = ANY($2::uuid[]) AND s.done AND NOT s.is_warmup"
                " AND (h.date, h.created_at) < ($3::date, $4::timestamptz)",
                w["user_id"],
                list(musculo),
                w["date"],
                w["created_at"],
            )
        )
        recordes = list(session_records(_motor_sets(historico), ms))

    por_ex: dict[str, dict[str, Any]] = {}
    for s, bate in zip(sets, recordes, strict=True):
        eid = str(s["exercise_id"])
        alvo = por_ex.setdefault(
            eid,
            {
                "exercise_id": eid,
                "name": s["name"],
                "muscle_group": s["muscle_group"],
                "kind": s["kind"],
                "external_id": s["exercise_external_id"],
                "sets": [],
                "previous": None,
                "progression": None,
            },
        )
        alvo["sets"].append({**set_out(s), "records": list(bate)})

    if com_anterior:
        for eid, bloco in por_ex.items():
            bloco["previous"] = await _anterior(conn, ctx_user_id(w), eid, str(w["id"]))
        # a meta que a rotina dá a este exercício hoje (progressão), para a sessão guiada mostrar o porquê
        if w["routine_id"]:
            plano = rows(
                await conn.fetch(
                    "SELECT * FROM routine_exercises WHERE routine_id = $1 ORDER BY position, id",
                    w["routine_id"],
                )
            )
            for item in plano:
                bloco = por_ex.get(str(item["exercise_id"]))
                if bloco is not None:
                    sug = await sugestao_para(conn, ctx_user_id(w), item, str(w["id"]))
                    bloco["progression"] = progression_out(sug)

    exercicios = sorted(por_ex.values(), key=lambda b: (pos.get(b["exercise_id"], 999), b["name"]))
    return {
        "id": str(w["id"]),
        "date": w["date"],
        "routine_id": None if w["routine_id"] is None else str(w["routine_id"]),
        "started_at": w["started_at"],
        "ended_at": w["ended_at"],
        "rpe": num(w["rpe"]),
        "notes": w["notes"],
        "exercises": exercicios,
        "volume_kg": num(session_volume(ms)),
        "volume_by_muscle": {k: num(v) for k, v in volume_by_muscle(ms, musculo).items()},
        "sets_done": sum(1 for s in sets if s["done"] and not s["is_warmup"]),
    }


def ctx_user_id(w: dict[str, Any]) -> str:
    return str(w["user_id"])


async def _anterior(
    conn, user_id: str, exercise_id: str, exceto_workout: str | None
) -> dict[str, Any] | None:
    """As séries do mesmo exercício na última sessão anterior — o "quanto fiz da última vez"."""
    anterior = row(
        await conn.fetchrow(
            "SELECT w.id, w.date FROM workouts w JOIN workout_sets s ON s.workout_id = w.id"
            " WHERE w.user_id = $1 AND s.exercise_id = $2 AND w.id IS DISTINCT FROM $3::uuid AND s.done"
            " GROUP BY w.id, w.date ORDER BY w.date DESC, w.created_at DESC LIMIT 1",
            user_id,
            exercise_id,
            exceto_workout,
        )
    )
    if anterior is None:
        return None
    sets = rows(
        await conn.fetch(
            "SELECT * FROM workout_sets WHERE workout_id = $1 AND exercise_id = $2 ORDER BY set_no",
            anterior["id"],
            exercise_id,
        )
    )
    return {"date": anterior["date"], "sets": [set_out(s) for s in sets]}


async def sugestao_para(
    conn, user_id: str, item: dict[str, Any], exceto_workout: str | None
) -> ProgressionSuggestion:
    """A meta da próxima sessão para um exercício da rotina: regra de progressão + última sessão."""
    ultima = await _anterior(conn, user_id, str(item["exercise_id"]), exceto_workout)
    previas = [
        WorkoutSet(
            exercise_id=str(item["exercise_id"]),
            set_no=s["set_no"],
            reps=s["reps"],
            load_kg=None if s["load_kg"] is None else Decimal(str(s["load_kg"])),
            done=s["done"],
            is_warmup=s["is_warmup"],
        )
        for s in (ultima["sets"] if ultima else [])
    ]
    return suggest_progression(rule_from_row(item), previas)


@router.get("/workouts")
async def list_workouts(
    n: int = Query(default=20, ge=1, le=200),
    ctx: Ctx = Depends(get_user_ctx),
) -> list[dict[str, Any]]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        achadas = rows(
            await conn.fetch(
                "SELECT w.*, r.name AS routine_name FROM workouts w"
                " LEFT JOIN routines r ON r.id = w.routine_id"
                " WHERE w.user_id = $1 ORDER BY w.date DESC, w.created_at DESC LIMIT $2",
                ctx.user_id,
                n,
            )
        )
        saida = []
        for w in achadas:
            out = await _workout_out(conn, w)
            out["routine_name"] = w["routine_name"]
            saida.append(out)
        return saida


@router.get("/workouts/{workout_id}")
async def get_workout(workout_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        w = row(await conn.fetchrow("SELECT * FROM workouts WHERE id = $1", workout_id))
        if w is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Sessão não encontrada")
        return await _workout_out(conn, w, com_anterior=True)


@router.post("/workouts", status_code=status.HTTP_201_CREATED)
async def start_workout(body: WorkoutIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Começa a sessão. Com rotina, já deixa as séries previstas na tela — com a carga
    da última vez, que é o palpite certo em 90% dos dias."""
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        on = body.date or await today_for_user(conn, ctx.user_id)
        async with conn.transaction():
            wid = await conn.fetchval(
                "INSERT INTO workouts (user_id, date, routine_id, started_at)"
                " VALUES ($1, $2, $3, now()) RETURNING id",
                ctx.user_id,
                on,
                body.routine_id,
            )
            if body.routine_id:
                plano = rows(
                    await conn.fetch(
                        "SELECT * FROM routine_exercises WHERE routine_id = $1 ORDER BY position, id",
                        body.routine_id,
                    )
                )
                for item in plano:
                    eid = str(item["exercise_id"])
                    sug = await sugestao_para(conn, ctx.user_id, item, str(wid))
                    for n_serie in range(1, sug.sets + 1):
                        await conn.execute(
                            "INSERT INTO workout_sets (workout_id, user_id, exercise_id, set_no, reps, load_kg, done)"
                            " VALUES ($1, $2, $3, $4, $5, $6, false)",
                            wid,
                            ctx.user_id,
                            eid,
                            n_serie,
                            sug.reps,
                            sug.load_kg,
                        )
        w = row(await conn.fetchrow("SELECT * FROM workouts WHERE id = $1", wid))
        return await _workout_out(conn, w, com_anterior=True)


@router.patch("/workouts/{workout_id}")
async def update_workout(workout_id: str, body: WorkoutPatch, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    campos = body.model_dump(exclude_unset=True)
    terminar = campos.pop("ended", None)
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        if await conn.fetchval("SELECT 1 FROM workouts WHERE id = $1", workout_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Sessão não encontrada")
        if campos:
            sets = ", ".join(f"{c} = ${i + 2}" for i, c in enumerate(campos))
            await conn.execute(
                f"UPDATE workouts SET {sets}, updated_at = now() WHERE id = $1", workout_id, *campos.values()
            )
        if terminar is not None:
            await conn.execute(
                "UPDATE workouts SET ended_at = CASE WHEN $2 THEN now() ELSE NULL END, updated_at = now()"
                " WHERE id = $1",
                workout_id,
                terminar,
            )
        w = row(await conn.fetchrow("SELECT * FROM workouts WHERE id = $1", workout_id))
        return await _workout_out(conn, w, com_anterior=True)


@router.delete("/workouts/{workout_id}")
async def delete_workout(workout_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        apagou = await conn.execute("DELETE FROM workouts WHERE id = $1", workout_id)
    if apagou.endswith("0"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sessão não encontrada")
    return {"deleted": True}


@router.post("/workouts/{workout_id}/sets", status_code=status.HTTP_201_CREATED)
async def add_set(workout_id: str, body: SetIn, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        w = row(await conn.fetchrow("SELECT * FROM workouts WHERE id = $1", workout_id))
        if w is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Sessão não encontrada")
        proximo = await conn.fetchval(
            "SELECT coalesce(max(set_no), 0) + 1 FROM workout_sets WHERE workout_id = $1 AND exercise_id = $2",
            workout_id,
            body.exercise_id,
        )
        await conn.execute(
            "INSERT INTO workout_sets (workout_id, user_id, exercise_id, set_no, reps, load_kg, rpe, done, is_warmup)"
            " VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
            workout_id,
            ctx.user_id,
            body.exercise_id,
            proximo,
            body.reps,
            body.load_kg,
            body.rpe,
            body.done,
            body.is_warmup,
        )
        return await _workout_out(conn, w, com_anterior=True)


@router.patch("/sets/{set_id}")
async def update_set(set_id: str, body: SetPatch, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    campos = body.model_dump(exclude_unset=True)
    if not campos:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Nada para mudar")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        s = row(await conn.fetchrow("SELECT workout_id FROM workout_sets WHERE id = $1", set_id))
        if s is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Série não encontrada")
        sets = ", ".join(f"{c} = ${i + 2}" for i, c in enumerate(campos))
        await conn.execute(
            f"UPDATE workout_sets SET {sets}, updated_at = now() WHERE id = $1", set_id, *campos.values()
        )
        w = row(await conn.fetchrow("SELECT * FROM workouts WHERE id = $1", s["workout_id"]))
        return await _workout_out(conn, w, com_anterior=True)


@router.delete("/sets/{set_id}")
async def delete_set(set_id: str, ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        s = row(await conn.fetchrow("SELECT workout_id FROM workout_sets WHERE id = $1", set_id))
        if s is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Série não encontrada")
        await conn.execute("DELETE FROM workout_sets WHERE id = $1", set_id)
        w = row(await conn.fetchrow("SELECT * FROM workouts WHERE id = $1", s["workout_id"]))
        return await _workout_out(conn, w, com_anterior=True)


# ---------------------------------------------------------------- leitura de resultado


@router.get("/summary")
async def summary(ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Volume da semana, sessões do mês e os recordes por exercício (1RM estimado)."""
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        hoje = await today_for_user(conn, ctx.user_id)
        inicio_semana = hoje - datetime.timedelta(days=hoje.weekday())
        sets_semana = rows(
            await conn.fetch(
                "SELECT s.*, e.muscle_group FROM workout_sets s"
                " JOIN workouts w ON w.id = s.workout_id JOIN exercises e ON e.id = s.exercise_id"
                " WHERE w.user_id = $1 AND w.date >= $2",
                ctx.user_id,
                inicio_semana,
            )
        )
        sessoes_semana = await conn.fetchval(
            "SELECT count(*) FROM workouts WHERE user_id = $1 AND date >= $2", ctx.user_id, inicio_semana
        )
        todos = rows(
            await conn.fetch(
                "SELECT s.*, e.name FROM workout_sets s JOIN workouts w ON w.id = s.workout_id"
                " JOIN exercises e ON e.id = s.exercise_id WHERE w.user_id = $1 AND s.done",
                ctx.user_id,
            )
        )
        em_andamento = row(
            await conn.fetchrow(
                "SELECT id, date FROM workouts WHERE user_id = $1 AND ended_at IS NULL"
                " ORDER BY date DESC, created_at DESC LIMIT 1",
                ctx.user_id,
            )
        )
    ms = _motor_sets(sets_semana)
    musculo = {str(s["exercise_id"]): (s["muscle_group"] or "outros") for s in sets_semana}
    nomes = {str(s["exercise_id"]): s["name"] for s in todos}
    recordes = [
        {
            "exercise_id": eid,
            "name": nomes.get(eid, "—"),
            "reps": s.reps,
            "load_kg": num(s.load_kg),
            "one_rm_kg": num(rm),
        }
        for eid, (s, rm) in best_sets(_motor_sets(todos)).items()
    ]
    recordes.sort(key=lambda r: r["one_rm_kg"] or 0, reverse=True)
    return {
        "week_start": inicio_semana,
        "week_volume_kg": num(session_volume(ms)),
        "week_volume_by_muscle": {k: num(v) for k, v in volume_by_muscle(ms, musculo).items()},
        "week_workouts": sessoes_semana,
        "records": recordes[:12],
        "open_workout": None if em_andamento is None else {"id": str(em_andamento["id"]), "date": em_andamento["date"]},
    }


@router.get("/muscle-map")
async def muscle_map(ctx: Ctx = Depends(get_user_ctx)) -> dict[str, Any]:
    """Séries por região do boneco nos últimos 7 dias (hoje e os 6 dias antes, no fuso da pessoa).

    Toda série feita e sem aquecimento conta, com ou sem carga: 1 para o músculo principal e 0,4 para
    cada secundário. Só voltam as regiões com valor, com uma casa. `unmapped_sets` são as séries cujo
    músculo principal não tem região no boneco. `sex` escolhe o desenho (sem perfil, o masculino).
    """
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        hoje = await today_for_user(conn, ctx.user_id)
        inicio = hoje - datetime.timedelta(days=6)
        sets = rows(
            await conn.fetch(
                "SELECT s.exercise_id, s.set_no, s.reps, s.load_kg, s.done, s.is_warmup,"
                " e.primary_muscle, e.secondary_muscles, e.muscle_group FROM workout_sets s"
                " JOIN workouts w ON w.id = s.workout_id JOIN exercises e ON e.id = s.exercise_id"
                " WHERE w.user_id = $1 AND w.date BETWEEN $2 AND $3 AND s.done AND NOT s.is_warmup",
                ctx.user_id,
                inicio,
                hoje,
            )
        )
        perfil = row(await conn.fetchrow("SELECT sex FROM profiles WHERE user_id = $1", ctx.user_id))
    musculos = {
        str(s["exercise_id"]): ExerciseMuscles(
            primary=s["primary_muscle"],
            secondary=tuple(s["secondary_muscles"] or ()),
            group=s["muscle_group"],
        )
        for s in sets
    }
    regioes, fora = muscle_map_sets(_motor_sets(sets), musculos)
    return {
        "from": inicio,
        "to": hoje,
        "sex": perfil["sex"] if perfil else "male",
        "regions": {k: num(v) for k, v in sorted(regioes.items()) if v > 0},
        "unmapped_sets": fora,
    }


@router.get("/exercises/{exercise_id}/history")
async def exercise_history(
    exercise_id: str,
    n: int = Query(default=10, ge=1, le=60),
    ctx: Ctx = Depends(get_user_ctx),
) -> dict[str, Any]:
    """As últimas sessões deste exercício, com o 1RM estimado de cada uma."""
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        sessoes = rows(
            await conn.fetch(
                "SELECT w.id, w.date FROM workouts w JOIN workout_sets s ON s.workout_id = w.id"
                " WHERE w.user_id = $1 AND s.exercise_id = $2"
                " GROUP BY w.id, w.date ORDER BY w.date DESC LIMIT $3",
                ctx.user_id,
                exercise_id,
                n,
            )
        )
        saida = []
        for sessao in sessoes:
            sets = rows(
                await conn.fetch(
                    "SELECT * FROM workout_sets WHERE workout_id = $1 AND exercise_id = $2 ORDER BY set_no",
                    sessao["id"],
                    exercise_id,
                )
            )
            validas = [s for s in sets if s["done"] and not s["is_warmup"] and s["reps"] and s["load_kg"] is not None]
            estimativas = (epley_1rm(s["load_kg"], s["reps"]) for s in validas)
            rm = max((e for e in estimativas if e is not None), default=None)
            saida.append(
                {
                    "date": sessao["date"],
                    "sets": [set_out(s) for s in sets],
                    "volume_kg": num(session_volume(_motor_sets(sets))),
                    "one_rm_kg": num(rm),
                }
            )
    return {"sessions": saida}
