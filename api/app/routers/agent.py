"""Superfície do Hermes: `/agent/*`.

Três regras que governam este arquivo inteiro:

1. **A IA interpreta; o cálculo é determinístico.** O Hermes pode mandar o texto cru
   ("almoço: arroz 200, frango 150") ou os itens já resolvidos por ele. Em qualquer
   caso, quem faz a conta é o motor, não o modelo.
2. **Nada grava sem passar duas vezes.** `prepare` devolve a interpretação e o saldo
   resultante, num token assinado que expira; `commit` grava. Assim o Hermes mostra
   no Telegram o que entendeu antes de escrever no diário.
3. **A mesma mensagem duas vezes não duplica.** `commit` exige `Idempotency-Key`; a
   segunda chamada com a mesma chave devolve a mesma resposta, sem gravar de novo.

O agente nunca altera meta: não há rota para isso aqui, de propósito.
"""

from __future__ import annotations

import datetime
import json
import re
from datetime import UTC, datetime as dt, timedelta
from decimal import Decimal
from typing import Any

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator

from ..config import get_settings
from ..db import row, rows, user_conn
from ..deps import Ctx, get_agent_ctx, today_for_user, today_local
from ..motor import Entry, Nutrients, day_balance, entry_nutrients, equivalent_grams
from ..motor.training import ProgressionKind, epley_1rm
from ..security import sha256
from ..services import produtos as off
from ..services.nutrition import build_resolver, food_from_row, num, nutrients_out, targets_from_snapshot
from .diary import abre_dia
from .foods import FOOD_COLS
from .training import (
    _routine_out,
    progression_out,
    set_out,
    sugestao_para,
)

router = APIRouter(prefix="/agent", tags=["hermes"])

PREPARE_MINUTOS = 15


# ---------------------------------------------------------------- entrada


class ItemIn(BaseModel):
    """Um item já resolvido pelo Hermes, ou um nome para o app resolver."""

    food_id: str | None = None
    recipe_id: str | None = None
    query: str | None = None
    grams: Decimal | None = Field(default=None, gt=0)
    # "3 ovos" não é grama: é contagem de porção. `qty` conta, `portion` nomeia a
    # medida ("fatia", "colher de sopa"); sem nome, vale a porção padrão do alimento.
    qty: Decimal | None = Field(default=None, gt=0)
    portion: str | None = None
    estimated: bool = False


class PrepareIn(BaseModel):
    date: datetime.date | None = None
    slot: str | None = None
    text: str | None = None
    items: list[ItemIn] = Field(default_factory=list)
    source: str = "agent"


class CommitIn(BaseModel):
    token: str


class WeightIn(BaseModel):
    date: datetime.date | None = None
    kg: Decimal = Field(gt=0, le=Decimal("400"))


class WorkoutIn(BaseModel):
    date: datetime.date | None = None
    text: str | None = None
    exercise: str | None = None
    sets: int | None = Field(default=None, gt=0, le=20)
    reps: int | None = Field(default=None, gt=0, le=100)
    load_kg: Decimal | None = Field(default=None, ge=0)


class RoutineItemIn(BaseModel):
    exercise: str = Field(min_length=1, description="Nome do exercício, como a pessoa diz.")
    sets: int = Field(default=3, gt=0, le=20)
    reps: int = Field(default=10, gt=0, le=100)
    progression: ProgressionKind = "none"
    rep_min: int | None = Field(default=None, gt=0, le=100)
    rep_max: int | None = Field(default=None, gt=0, le=100)
    set_min: int | None = Field(default=None, gt=0, le=20)
    set_max: int | None = Field(default=None, gt=0, le=20)
    load_step_kg: Decimal = Field(default=Decimal("2.5"), gt=0, le=100)

    @model_validator(mode="after")
    def _faixas(self) -> RoutineItemIn:
        if self.rep_min and self.rep_max and self.rep_max < self.rep_min:
            raise ValueError("rep_max precisa ser maior ou igual a rep_min")
        if self.set_min and self.set_max and self.set_max < self.set_min:
            raise ValueError("set_max precisa ser maior ou igual a set_min")
        return self


class RoutineSaveIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    notes: str | None = None
    exercises: list[RoutineItemIn] = Field(min_length=1, max_length=30)


class SubstituteIn(BaseModel):
    food: str
    grams: Decimal = Field(gt=0)
    by: str


# ---------------------------------------------------------------- texto → itens

# "arroz 200", "arroz 200g", "200 g de arroz", "arroz 200 gramas"
# "arroz 200": número DEPOIS do nome é sempre grama — ninguém escreve "ovos 3".
_DEPOIS = re.compile(r"^(?P<nome>.+?)\s+(?P<g>\d+(?:[.,]\d+)?)\s*(?:g|gr|gramas?)?$", re.I)
# "200 g de arroz": número ANTES do nome só é grama com a unidade dita.
_ANTES = re.compile(r"^(?P<g>\d+(?:[.,]\d+)?)\s*(?:g|gr|gramas?)\b\s*(?:de\s+)?(?P<nome>.+)$", re.I)
# "3 ovos", "2 fatias de pão", "1 colher de sopa de azeite": contagem de porção.
_MEDIDAS = (
    r"fatias?|unidades?|pedaços?|colher(?:es)?(?:\s+(?:de\s+)?(?:sopa|ch[áa]|caf[ée]))?"
    r"|copos?|x[íi]caras?|conchas?|potes?|dentes?|fil[ée]s?|postas?|bifes?|latas?|p[ãa]es?"
)
_CONTAGEM = re.compile(
    rf"^(?P<q>\d+(?:[.,]\d+)?)\s+(?:(?P<medida>{_MEDIDAS})\s+(?:de\s+)?)?(?P<nome>.+)$", re.I
)


def _parse_texto(texto: str) -> tuple[str | None, list[ItemIn]]:
    """Parser deliberadamente burro: separa refeição e itens, não adivinha alimento.

    Resolver o nome é trabalho da busca do banco (que conhece as três camadas), e
    decidir o que uma frase torta quer dizer é trabalho do Hermes, não deste regex.
    """
    slot = None
    corpo = texto.strip()
    if ":" in corpo:
        cabeca, resto = corpo.split(":", 1)
        if len(cabeca.split()) <= 3:
            slot, corpo = cabeca.strip(), resto
    itens: list[ItemIn] = []
    for parte in re.split(r"[,;\n]+|\se\s", corpo):
        parte = parte.strip(" .")
        if not parte:
            continue
        m = _DEPOIS.match(parte) or _ANTES.match(parte)
        if m:
            itens.append(
                ItemIn(query=m.group("nome").strip(), grams=Decimal(m.group("g").replace(",", ".")))
            )
            continue
        c = _CONTAGEM.match(parte)
        if c:
            itens.append(
                ItemIn(
                    query=c.group("nome").strip(),
                    qty=Decimal(c.group("q").replace(",", ".")),
                    portion=(c.group("medida") or "").strip().lower() or None,
                )
            )
            continue
        itens.append(ItemIn(query=parte))
    return slot, itens


SQL_BUSCA = """
SELECT id, name, scope,
       CASE WHEN name_norm IN (norm_text($1), norm_text($2)) THEN 0
            WHEN name_norm LIKE norm_text($1) || '%' OR name_norm LIKE norm_text($2) || '%' THEN 1
            ELSE 2 END AS posto
  FROM foods
 WHERE archived_at IS NULL
   AND (name_norm LIKE '%' || norm_text($1) || '%' OR name_norm LIKE '%' || norm_text($2) || '%')
 ORDER BY posto, CASE scope WHEN 'user' THEN 0 WHEN 'family' THEN 1 ELSE 2 END, length(name)
 LIMIT 5
"""


def singular(termo: str) -> str:
    """"ovos" → "ovo". A base guarda "Ovo inteiro" e a pessoa escreve "3 ovos"."""
    magro = termo.strip()
    for sufixo, troca in (("ões", "ão"), ("ães", "ão"), ("ns", "m"), ("es", ""), ("s", "")):
        if magro.lower().endswith(sufixo) and len(magro) > len(sufixo) + 1:
            return magro[: -len(sufixo)] + troca
    return magro


async def _busca_alimento(conn, termo: str) -> list[dict[str, Any]]:
    """Acha o alimento pelo nome, em ordem de quão bem o nome casa.

    O plural entra junto da forma original, não como segunda tentativa: "ovos" acha
    "Macarrão, trigo, cru, com ovos" na TACO por substring, então procurar só quando
    nada vem devolveria o macarrão e nunca o ovo. O posto resolve — nome igual vence
    nome que começa com, que vence nome que contém; escopo e tamanho desempatam.

    Se a frase inteira não casar, tenta por palavras soltas incluindo a marca: a
    pessoa diz "pão nutri nature", e o produto está cadastrado como "Pão 14 grãos
    Nutri Nature" — nenhuma substring da frase existe no nome.
    """
    achados = rows(await conn.fetch(SQL_BUSCA, termo, singular(termo)))
    if achados:
        return achados
    palavras = [p for p in re.split(r"\s+", termo.strip()) if len(p) > 2]
    if len(palavras) < 2:
        return []
    # cada palavra precisa aparecer no nome ou na marca, em qualquer ordem
    onde = " AND ".join(
        f"(name_norm LIKE '%' || norm_text(${i + 1}) || '%'"
        f" OR norm_text(coalesce(brand, '')) LIKE '%' || norm_text(${i + 1}) || '%')"
        for i in range(len(palavras))
    )
    return rows(
        await conn.fetch(
            "SELECT id, name, scope FROM foods WHERE archived_at IS NULL AND "
            + onde
            + " ORDER BY CASE scope WHEN 'user' THEN 0 WHEN 'family' THEN 1 ELSE 2 END,"
            " length(name) LIMIT 5",
            *palavras,
        )
    )


async def _porcao_em_gramas(
    conn, food_id: str, qty: Decimal, rotulo: str | None
) -> tuple[Decimal | None, str | None]:
    """Converte "3 ovos" em gramas pela porção cadastrada do alimento.

    Devolve (gramas, descrição) ou (None, None) quando o alimento não tem porção —
    aí a pessoa precisa dizer o peso, e é melhor dizer isso do que inventar uma
    unidade média que não é a dela.
    """
    porcoes = rows(
        await conn.fetch(
            "SELECT label, grams FROM food_portions WHERE food_id = $1 ORDER BY position, label",
            food_id,
        )
    )
    if not porcoes:
        return None, None
    escolhida = porcoes[0]
    if rotulo:
        pedido = rotulo.rstrip("s")
        for cand in porcoes:
            if pedido in cand["label"].lower() or cand["label"].lower().rstrip("s") in rotulo:
                escolhida = cand
                break
    gramas = (qty * escolhida["grams"]).quantize(Decimal("0.01"))

    def enxuto(v: Decimal) -> str:
        """3 em vez de 3.0: a descrição é para a pessoa ler no Telegram."""
        inteiro = v.to_integral_value()
        return str(inteiro) if v == inteiro else str(v.normalize())

    return gramas, f"{enxuto(qty)} × {escolhida['label']} de {enxuto(escolhida['grams'])} g"


async def _resolve_item(conn, it: ItemIn) -> dict[str, Any]:
    """Acha o alimento/receita do item e devolve o que o Hermes precisa confirmar."""
    if it.food_id or it.recipe_id:
        nome = await conn.fetchval(
            "SELECT name FROM foods WHERE id = $1 UNION ALL SELECT name FROM recipes WHERE id = $2",
            it.food_id,
            it.recipe_id,
        )
        return {
            "food_id": it.food_id,
            "recipe_id": it.recipe_id,
            "name": nome,
            "grams": it.grams,
            "estimated": it.estimated,
            "matched_by": "id",
        }
    if not it.query:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "item sem alimento nem texto")

    receita = row(
        await conn.fetchrow(
            "SELECT id, name FROM recipes WHERE archived_at IS NULL"
            " AND name_norm LIKE '%' || norm_text($1) || '%' ORDER BY length(name) LIMIT 1",
            it.query,
        )
    )
    if receita:
        return {
            "food_id": None,
            "recipe_id": str(receita["id"]),
            "name": receita["name"],
            "grams": it.grams,
            "estimated": it.estimated,
            "matched_by": "receita",
        }
    achados = await _busca_alimento(conn, it.query)
    if not achados:
        return {
            "food_id": None,
            "recipe_id": None,
            "name": it.query,
            "grams": it.grams,
            "estimated": it.estimated,
            "matched_by": None,
            "candidates": [],
        }
    escolhido = achados[0]
    gramas, porcao = it.grams, None
    if gramas is None and it.qty is not None:
        gramas, porcao = await _porcao_em_gramas(conn, str(escolhido["id"]), it.qty, it.portion)
    return {
        "food_id": str(escolhido["id"]),
        "recipe_id": None,
        "name": escolhido["name"],
        "grams": gramas,
        # o que o Hermes mostra antes de gravar: "3 × unidade de 50 g"
        "portion": porcao,
        # contou mas o alimento não tem porção: a pessoa precisa dizer o peso
        "needs_portion": gramas is None and it.qty is not None,
        "estimated": it.estimated,
        "matched_by": escolhido["scope"],
        "candidates": [{"id": str(a["id"]), "name": a["name"]} for a in achados[1:]],
    }


async def _slot_id(conn, user_id: str, nome: str | None) -> tuple[str, str]:
    """A faixa pelo nome; sem nome, a mais próxima do horário de agora."""
    faixas = rows(
        await conn.fetch(
            "SELECT id, name, default_time FROM meal_slots WHERE user_id = $1 AND archived_at IS NULL"
            " ORDER BY position, name",
            user_id,
        )
    )
    if not faixas:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Você ainda não tem refeições cadastradas")
    if nome:
        alvo = await conn.fetchval(
            "SELECT id FROM meal_slots WHERE user_id = $1 AND archived_at IS NULL"
            " AND norm_text(name) LIKE '%' || norm_text($2) || '%' LIMIT 1",
            user_id,
            nome,
        )
        if alvo:
            escolhida = next(f for f in faixas if str(f["id"]) == str(alvo))
            return str(escolhida["id"]), escolhida["name"]
    agora = dt.now(UTC).time()
    com_hora = [f for f in faixas if f["default_time"]]
    if com_hora:
        perto = min(com_hora, key=lambda f: abs(_minutos(f["default_time"]) - _minutos(agora)))
        return str(perto["id"]), perto["name"]
    return str(faixas[0]["id"]), faixas[0]["name"]


def _minutos(t: Any) -> int:
    return t.hour * 60 + t.minute


# ---------------------------------------------------------------- token do prepare


def _assina(payload: dict[str, Any], kind: str = "prepare") -> str:
    s = get_settings()
    dados = {**payload, "exp": dt.now(UTC) + timedelta(minutes=PREPARE_MINUTOS), "kind": kind}
    return jwt.encode(dados, s.jwt_secret, algorithm=s.jwt_alg)


def _abre(token: str, kind: str = "prepare") -> dict[str, Any]:
    s = get_settings()
    try:
        dados = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_alg])
    except jwt.ExpiredSignatureError as e:
        raise HTTPException(status.HTTP_410_GONE, "Essa interpretação expirou; peça de novo") from e
    except jwt.PyJWTError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Token inválido") from e
    if dados.get("kind") != kind:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Token não é desse tipo de operação")
    return dados


# ---------------------------------------------------------------- diário


@router.post("/diary:prepare")
async def diary_prepare(body: PrepareIn, ctx: Ctx = Depends(get_agent_ctx)) -> dict[str, Any]:
    """Interpreta e devolve o que aconteceria — sem gravar nada."""
    ctx.require_scope("write:diary")
    slot_nome = body.slot
    itens = list(body.items)
    if body.text:
        do_texto, achados = _parse_texto(body.text)
        slot_nome = slot_nome or do_texto
        itens.extend(achados)
    if not itens:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Nada para registrar")

    on = body.date or today_local()
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        slot_id, slot_label = await _slot_id(conn, ctx.user_id, slot_nome)
        resolvidos = [await _resolve_item(conn, i) for i in itens]
        faltando = [r["name"] for r in resolvidos if r["food_id"] is None and r["recipe_id"] is None]
        sem_gramas = [r["name"] for r in resolvidos if r["grams"] is None]
        # contou unidades de algo que não tem porção cadastrada: pedir o peso é
        # diferente de "faltou dizer a quantidade" — a pessoa disse, nós não sabemos
        sem_porcao = [r["name"] for r in resolvidos if r.get("needs_portion")]

        dia = row(
            await conn.fetchrow("SELECT * FROM diary_days WHERE user_id = $1 AND date = $2", ctx.user_id, on)
        )
        preview = None
        if dia and not faltando:
            preview = await _preview(conn, ctx.user_id, dia, resolvidos)

    pronto = not faltando and not sem_gramas and dia is not None
    return {
        "date": on,
        "slot": {"id": slot_id, "name": slot_label},
        "items": [{**r, "grams": num(r["grams"])} for r in resolvidos],
        "unmatched": faltando,
        "missing_grams": [n for n in sem_gramas if n not in sem_porcao],
        "missing_portion": sem_porcao,
        "day_open": dia is not None,
        "preview": preview,
        "ready": pronto,
        "token": _assina(
            {
                "user_id": ctx.user_id,
                "date": on.isoformat(),
                "slot_id": slot_id,
                "source": body.source,
                "items": [
                    {
                        "food_id": r["food_id"],
                        "recipe_id": r["recipe_id"],
                        "grams": str(r["grams"]) if r["grams"] is not None else None,
                        "estimated": r["estimated"] or r["grams"] is None,
                    }
                    for r in resolvidos
                ],
            }
        )
        if pronto
        else None,
    }


async def _preview(conn, user_id: str, dia: dict[str, Any], resolvidos: list[dict[str, Any]]) -> dict[str, Any]:
    """O saldo do dia como ficaria se isto entrasse."""
    entradas = rows(await conn.fetch("SELECT * FROM diary_entries WHERE diary_day_id = $1", dia["id"]))
    resolver = await build_resolver(
        conn,
        {str(e["food_id"]) for e in entradas if e["food_id"]} | {r["food_id"] for r in resolvidos if r["food_id"]},
        {str(e["recipe_id"]) for e in entradas if e["recipe_id"]}
        | {r["recipe_id"] for r in resolvidos if r["recipe_id"]},
    )
    motor = [
        Entry(
            id=str(e["id"]),
            slot_id=str(e["slot_id"]),
            status=e["status"],
            planned_grams=e["planned_grams"],
            consumed_grams=e["consumed_grams"],
            food_id=None if e["food_id"] is None else str(e["food_id"]),
            recipe_id=None if e["recipe_id"] is None else str(e["recipe_id"]),
            estimated=e["estimated"],
        )
        for e in entradas
    ]
    alvo = targets_from_snapshot(dia["target_snapshot"])
    antes = day_balance(alvo, motor, resolver)
    extra = Nutrients.total(
        [
            entry_nutrients(r["grams"], resolver, r["food_id"], r["recipe_id"])
            for r in resolvidos
            if r["grams"] is not None
        ]
    )
    return {
        "adds": nutrients_out(extra),
        "remaining_before": nutrients_out(antes.remaining_if_skip),
        "remaining_after": nutrients_out(antes.remaining_if_skip - extra),
    }


@router.post("/diary:commit", status_code=status.HTTP_201_CREATED)
async def diary_commit(
    body: CommitIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: Ctx = Depends(get_agent_ctx),
) -> dict[str, Any]:
    """Grava o que o prepare interpretou. A mesma chave duas vezes não duplica."""
    ctx.require_scope("write:diary")
    if not idempotency_key:
        raise HTTPException(status.HTTP_428_PRECONDITION_REQUIRED, "Mande um Idempotency-Key")
    dados = _abre(body.token)
    if dados["user_id"] != ctx.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esse token é de outra pessoa")

    pedido_hash = sha256(json.dumps(dados["items"], sort_keys=True) + dados["date"] + dados["slot_id"])
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        # a garantia é da pessoa, não da chave: o mesmo commit pela conta ou pelo
        # Hermes não pode gravar duas vezes (migration 0006)
        ja = row(
            await conn.fetchrow(
                "SELECT request_hash, response FROM idempotency_keys WHERE user_id = $1 AND key = $2",
                ctx.user_id,
                idempotency_key,
            )
        )
        if ja:
            if ja["request_hash"] != pedido_hash:
                raise HTTPException(status.HTTP_409_CONFLICT, "Essa chave já foi usada com outro conteúdo")
            return {**json.loads(ja["response"]), "repeated": True}

        dia = row(
            await conn.fetchrow(
                "SELECT * FROM diary_days WHERE user_id = $1 AND date = $2",
                ctx.user_id,
                datetime.date.fromisoformat(dados["date"]),
            )
        )
        if dia is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "O dia não está aberto")

        criadas = []
        async with conn.transaction():
            for it in dados["items"]:
                novo = row(
                    await conn.fetchrow(
                        "INSERT INTO diary_entries (diary_day_id, user_id, slot_id, food_id, recipe_id, status,"
                        " consumed_grams, estimated, source, consumed_at)"
                        " VALUES ($1, $2, $3, $4, $5, 'extra', $6, $7, $8::entry_source, now()) RETURNING id",
                        dia["id"],
                        ctx.user_id,
                        dados["slot_id"],
                        it["food_id"],
                        it["recipe_id"],
                        Decimal(it["grams"]) if it["grams"] else None,
                        it["estimated"],
                        dados["source"],
                    )
                )
                criadas.append(str(novo["id"]))
            resposta = {"entry_ids": criadas, "date": dados["date"], "slot_id": dados["slot_id"]}
            await conn.execute(
                "INSERT INTO idempotency_keys (key, agent_key_id, user_id, request_hash, response)"
                " VALUES ($1, $2, $3, $4, $5)",
                idempotency_key,
                ctx.agent_key_id,
                ctx.user_id,
                pedido_hash,
                json.dumps(resposta),
            )
    return {**resposta, "repeated": False}


class OpenIn(BaseModel):
    date: datetime.date | None = None


@router.post("/diary:open", status_code=status.HTTP_201_CREATED)
async def diary_open(body: OpenIn | None = None, ctx: Ctx = Depends(get_agent_ctx)) -> dict[str, Any]:
    """Abre o dia pelo dia-modelo da semana-padrão.

    Existe porque sem isto o agente trava: o `commit` recusa dia fechado, e a pessoa
    tinha que tocar na tela antes de qualquer registro por mensagem.

    Duas amarras que mantêm isto *registro*, não planejamento:

    * **não aceita `plan_day_id`.** A tela escolhe dia-modelo; o agente recebe o da
      semana-padrão e nada mais. Trocar o dia-modelo é decisão da pessoa;
    * **só hoje e ontem.** Abrir dia futuro seria planejar a semana; dia antigo seria
      reescrever histórico. O jantar de ontem é caso real — o resto não.

    Abrir de novo devolve 409, que o Hermes lê como "já estava aberto": não precisa de
    `Idempotency-Key` porque a segunda chamada não grava nada.
    """
    ctx.require_scope("write:diary")
    hoje = today_local()
    on = (body or OpenIn()).date or hoje
    if not (hoje - timedelta(days=1) <= on <= hoje):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Só abro hoje ou ontem. Dia futuro ou antigo é na tela.",
        )
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        dia = await abre_dia(conn, ctx.user_id, on)
        # resposta enxuta de propósito: o Hermes já tem `hoje` para o saldo completo
        previstas = await conn.fetchval(
            "SELECT count(*) FROM diary_entries WHERE diary_day_id = $1 AND status = 'planned'", dia["id"]
        )
        nome = (
            None
            if dia["plan_day_id"] is None
            else await conn.fetchval("SELECT name FROM plan_days WHERE id = $1", dia["plan_day_id"])
        )
    return {
        "date": on,
        "opened": True,
        "plan_day": nome,
        "planned_count": int(previstas),
        "target": dia["target_snapshot"],
    }


# ---------------------------------------------------------------- produtos de marca


class ImportaIn(BaseModel):
    token: str
    name: str | None = None          # a pessoa pode encurtar o nome do OFF
    portion_label: str | None = None  # "fatia", "unidade"...
    portion_g: Decimal | None = Field(default=None, gt=0)


@router.get("/products")
async def busca_produto(
    q: str | None = Query(default=None, min_length=2),
    barcode: str | None = Query(default=None, min_length=8, max_length=14),
    ctx: Ctx = Depends(get_agent_ctx),
) -> dict[str, Any]:
    """Procura produto de marca no Open Food Facts. **Não grava nada.**

    Cada candidato vem com a conferência de Atwater: a caloria que os macros produzem
    contra a declarada. O OFF é colaborativo e erra — o registro que estava lá para o
    pão da casa trazia quatro números errados e o código de barras de outro produto.
    Por isso isto devolve candidato com token, e gravar é outro passo, depois de a
    pessoa conferir com a embalagem na mão.
    """
    ctx.require_scope("read")
    if not q and not barcode:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Diga q= ou barcode=")
    try:
        achados = [await off.por_codigo(barcode)] if barcode else await off.busca(q or "")
    except Exception as e:  # rede, 5xx do OFF, JSON torto
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Não alcancei o Open Food Facts: {e}") from e
    achados = [a for a in achados if a]
    if not achados:
        return {"found": False, "candidates": []}
    saida = []
    for a in achados:
        saida.append(
            {
                **{k: num(v) if isinstance(v, Decimal) else v for k, v in a.items() if k != "atwater"},
                "atwater": {
                    "ok": a["atwater"]["ok"],
                    "kcal_macros": num(a["atwater"]["kcal_macros"]),
                    "desvio_pct": num(a["atwater"]["desvio_pct"]),
                },
                "token": _assina({"user_id": ctx.user_id, "produto": _serial(a)}, kind="produto"),
            }
        )
    return {"found": True, "candidates": saida}


def _serial(a: dict[str, Any]) -> dict[str, Any]:
    """O token carrega os números exibidos — gravar usa exatamente o que foi mostrado."""
    campos = ("barcode", "name", "brand", "kcal", "carb_g", "protein_g", "fat_g",
              "fiber_g", "sugar_g", "saturated_g", "sodium_mg", "serving_g", "serving")
    return {k: (str(a[k]) if isinstance(a[k], Decimal) else a[k]) for k in campos}


@router.post("/products:import", status_code=status.HTTP_201_CREATED)
async def importa_produto(body: ImportaIn, ctx: Ctx = Depends(get_agent_ctx)) -> dict[str, Any]:
    """Grava o candidato confirmado na camada pessoal de quem está falando.

    **Camada pessoal, não a da casa**, de propósito: o que entra por mensagem é o que
    uma pessoa leu numa embalagem, e errar aqui contaminaria o diário do outro. Mover
    para a casa é decisão de tela.

    Recusa registro que não fecha em Atwater: se a caloria não bate com os macros, o
    dado está errado em algum lugar, e gravar erro é pior que não gravar.
    """
    ctx.require_scope("write:foods")
    dados = _abre(body.token, kind="produto")
    if dados.get("user_id") != ctx.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esse token é de outra pessoa")
    pr = dados.get("produto") or {}

    def d(campo: str) -> Decimal | None:
        v = pr.get(campo)
        return None if v in (None, "") else Decimal(str(v))

    kcal, carb, prot, gord = d("kcal"), d("carb_g"), d("protein_g"), d("fat_g")
    if kcal is None or carb is None or prot is None or gord is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Esse registro não tem os macros todos")
    checa = off.confere_atwater(kcal, carb, prot, gord)
    if checa["ok"] is not True:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"A conta não fecha: os macros dão {checa['kcal_macros']} kcal e o registro diz {kcal}. "
            "Não gravo — confira a embalagem.",
        )
    nome = (body.name or pr.get("name") or "").strip()
    if not nome:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Esse registro não tem nome")

    async with user_conn(ctx.user_id, ctx.actor) as conn:
        ja = await conn.fetchval(
            "SELECT id FROM foods WHERE scope = 'user' AND user_id = $1 AND barcode = $2",
            ctx.user_id,
            pr.get("barcode"),
        )
        if ja:
            return {"created": False, "food_id": str(ja), "name": nome, "repeated": True}
        food_id = await conn.fetchval(
            "INSERT INTO foods (scope, user_id, source, external_id, barcode, name, brand, state,"
            " kcal, carb_g, protein_g, fat_g, fiber_g, sodium_mg, extra, notes)"
            " VALUES ('user', $1, 'off', $2, $2, $3, $4, 'other',"
            " $5, $6, $7, $8, $9, $10, $11::jsonb, $12) RETURNING id",
            ctx.user_id,
            pr.get("barcode"),
            nome,
            pr.get("brand"),
            kcal,
            carb,
            prot,
            gord,
            d("fiber_g"),
            d("sodium_mg"),
            json.dumps({k: pr[k] for k in ("sugar_g", "saturated_g") if pr.get(k) is not None}),
            f"Open Food Facts, importado por agente. Embalagem: {pr.get('serving') or '—'}.",
        )
        porcao = None
        rotulo = body.portion_label or ("porção" if pr.get("serving_g") else None)
        gramas = body.portion_g or d("serving_g")
        if rotulo and gramas:
            await conn.execute(
                "INSERT INTO food_portions (food_id, label, grams, position) VALUES ($1, $2, $3, 0)",
                food_id,
                rotulo,
                gramas,
            )
            porcao = f"1 {rotulo} = {num(gramas)} g"
    return {
        "created": True,
        "food_id": str(food_id),
        "name": nome,
        "kcal": num(kcal),
        "portion": porcao,
        "scope": "user",
    }


@router.get("/today")
async def today(ctx: Ctx = Depends(get_agent_ctx)) -> dict[str, Any]:
    """O dia em uma resposta: saldo, o que falta comer, água e o treino de hoje."""
    ctx.require_scope("read")
    on = today_local()
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        dia = row(await conn.fetchrow("SELECT * FROM diary_days WHERE user_id = $1 AND date = $2", ctx.user_id, on))
        if dia is None:
            return {"date": on, "day_open": False}
        entradas = rows(await conn.fetch("SELECT e.*, coalesce(f.name, r.name) AS name FROM diary_entries e"
                                         " LEFT JOIN foods f ON f.id = e.food_id"
                                         " LEFT JOIN recipes r ON r.id = e.recipe_id"
                                         " WHERE e.diary_day_id = $1", dia["id"]))
        faixas = {
            str(s["id"]): s["name"]
            for s in rows(await conn.fetch("SELECT id, name FROM meal_slots WHERE user_id = $1", ctx.user_id))
        }
        resolver = await build_resolver(
            conn,
            {str(e["food_id"]) for e in entradas if e["food_id"]},
            {str(e["recipe_id"]) for e in entradas if e["recipe_id"]},
        )
        motor = [
            Entry(
                id=str(e["id"]),
                slot_id=str(e["slot_id"]),
                status=e["status"],
                planned_grams=e["planned_grams"],
                consumed_grams=e["consumed_grams"],
                food_id=None if e["food_id"] is None else str(e["food_id"]),
                recipe_id=None if e["recipe_id"] is None else str(e["recipe_id"]),
                estimated=e["estimated"],
            )
            for e in entradas
        ]
        alvo = targets_from_snapshot(dia["target_snapshot"])
        saldo = day_balance(alvo, motor, resolver)
        agua = await conn.fetchval(
            "SELECT coalesce(sum(ml), 0) FROM water_logs WHERE user_id = $1 AND date = $2", ctx.user_id, on
        )
        treino = row(
            await conn.fetchrow(
                "SELECT id, ended_at FROM workouts WHERE user_id = $1 AND date = $2 LIMIT 1", ctx.user_id, on
            )
        )
    pendentes = [
        {"name": e["name"], "slot": faixas.get(str(e["slot_id"]), "—"), "grams": num(e["planned_grams"])}
        for e in entradas
        if e["status"] == "planned"
    ]
    return {
        "date": on,
        "day_open": True,
        "closed": dia["closed_at"] is not None,
        "target": {"kcal": num(alvo.kcal), "carb_g": num(alvo.carb_g), "protein_g": num(alvo.protein_g), "fat_g": num(alvo.fat_g)},
        "consumed": nutrients_out(saldo.consumed),
        "remaining_if_skip": nutrients_out(saldo.remaining_if_skip),
        "pending": pendentes,
        "has_estimates": saldo.has_estimates,
        "water_ml": int(agua),
        "workout": None if treino is None else {"id": str(treino["id"]), "done": treino["ended_at"] is not None},
    }


@router.get("/can-i-eat")
async def can_i_eat(
    food: str = Query(...),
    grams: Decimal = Query(..., gt=0),
    ctx: Ctx = Depends(get_agent_ctx),
) -> dict[str, Any]:
    """"Cabe?" pelo nome, do jeito que a pergunta chega no Telegram."""
    ctx.require_scope("read")
    on = today_local()
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        achado = await _resolve_item(conn, ItemIn(query=food, grams=grams))
        if achado["food_id"] is None and achado["recipe_id"] is None:
            return {"found": False, "query": food}
        dia = row(await conn.fetchrow("SELECT * FROM diary_days WHERE user_id = $1 AND date = $2", ctx.user_id, on))
        if dia is None:
            return {"found": True, "name": achado["name"], "day_open": False}
        preview = await _preview(conn, ctx.user_id, dia, [achado])
    sobra = preview["remaining_after"]["kcal"]
    return {
        "found": True,
        "name": achado["name"],
        "grams": num(grams),
        "day_open": True,
        "fits": sobra >= 0,
        "adds": preview["adds"],
        "remaining_after": preview["remaining_after"],
    }


@router.post("/substitute")
async def substitute(body: SubstituteIn, ctx: Ctx = Depends(get_agent_ctx)) -> dict[str, Any]:
    """"Troca mandioca por batata": gramas equivalentes pelo macro de referência do grupo."""
    ctx.require_scope("read")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        de = await _resolve_item(conn, ItemIn(query=body.food, grams=body.grams))
        para = await _resolve_item(conn, ItemIn(query=body.by, grams=body.grams))
        if not de["food_id"] or not para["food_id"]:
            return {"found": False, "from": body.food, "to": body.by}
        linhas = rows(
            await conn.fetch(f"SELECT {FOOD_COLS} FROM foods WHERE id = ANY($1::uuid[])", [de["food_id"], para["food_id"]])
        )
        por_id = {str(r["id"]): r for r in linhas}
        a_row, b_row = por_id[de["food_id"]], por_id[para["food_id"]]
        grupo = row(
            await conn.fetchrow(
                "SELECT name, reference_macro FROM food_groups WHERE id = $1", a_row["group_id"]
            )
        ) if a_row["group_id"] else None

    macro = (grupo["reference_macro"] if grupo else None) or "carb"
    a, b = food_from_row(a_row), food_from_row(b_row)
    try:
        troca = equivalent_grams(a, body.grams, b, macro)
    except ValueError as e:
        # candidato sem o macro de referência: dizer o motivo, nunca inventar um zero
        return {"found": True, "equivalent": None, "reason": str(e)}
    return {
        "found": True,
        "from": {"name": a.name, "grams": num(body.grams)},
        "to": {"name": b.name, "grams": num(troca.grams)},
        "reference_macro": macro,
        "group": grupo["name"] if grupo else None,
        "same_group": troca.same_group,
        "delta_kcal": num(troca.delta.kcal),
    }


@router.post("/weight", status_code=status.HTTP_201_CREATED)
async def weight(body: WeightIn, ctx: Ctx = Depends(get_agent_ctx)) -> dict[str, Any]:
    ctx.require_scope("write:body")
    on = body.date or today_local()
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        await conn.execute(
            "INSERT INTO weight_logs (user_id, date, kg) VALUES ($1, $2, $3)"
            " ON CONFLICT (user_id, date) DO UPDATE SET kg = EXCLUDED.kg, updated_at = now()",
            ctx.user_id,
            on,
            body.kg,
        )
    return {"date": on, "kg": num(body.kg)}


# "supino 4x8 60", "supino 4 x 8 60kg"
_TREINO = re.compile(
    r"^(?P<nome>.+?)\s+(?P<sets>\d+)\s*[x×]\s*(?P<reps>\d+)(?:\s+(?P<carga>\d+(?:[.,]\d+)?)\s*(?:kg)?)?$", re.I
)


@router.post("/workout", status_code=status.HTTP_201_CREATED)
async def workout(body: WorkoutIn, ctx: Ctx = Depends(get_agent_ctx)) -> dict[str, Any]:
    """Registro rápido: "supino 4x8 60" vira quatro séries feitas."""
    ctx.require_scope("write:workout")
    nome, sets, reps, carga = body.exercise, body.sets, body.reps, body.load_kg
    if body.text:
        m = _TREINO.match(body.text.strip())
        if not m:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, 'Escreva no formato "supino 4x8 60"')
        nome = nome or m.group("nome").strip()
        sets = sets or int(m.group("sets"))
        reps = reps or int(m.group("reps"))
        if m.group("carga") and carga is None:
            carga = Decimal(m.group("carga").replace(",", "."))
    if not nome or not sets or not reps:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Faltou exercício, séries ou repetições")

    async with user_conn(ctx.user_id, ctx.actor) as conn:
        # o dia da sessão é o da pessoa, como no calendário de presença (não o do servidor)
        on = body.date or await today_for_user(conn, ctx.user_id)
        ex = row(
            await conn.fetchrow(
                "SELECT id, name FROM exercises WHERE archived_at IS NULL"
                " AND name_norm LIKE '%' || norm_text($1) || '%'"
                " ORDER BY CASE scope WHEN 'user' THEN 0 ELSE 1 END, is_common DESC, length(name) LIMIT 1",
                nome,
            )
        )
        if ex is None:
            return {"found": False, "query": nome}
        w = row(
            await conn.fetchrow(
                "SELECT * FROM workouts WHERE user_id = $1 AND date = $2 ORDER BY created_at DESC LIMIT 1",
                ctx.user_id,
                on,
            )
        )
        async with conn.transaction():
            if w is None:
                wid = await conn.fetchval(
                    "INSERT INTO workouts (user_id, date, started_at) VALUES ($1, $2, now()) RETURNING id",
                    ctx.user_id,
                    on,
                )
            else:
                wid = w["id"]
            inicio = await conn.fetchval(
                "SELECT coalesce(max(set_no), 0) FROM workout_sets WHERE workout_id = $1 AND exercise_id = $2",
                wid,
                ex["id"],
            )
            for i in range(1, sets + 1):
                await conn.execute(
                    "INSERT INTO workout_sets (workout_id, user_id, exercise_id, set_no, reps, load_kg, done)"
                    " VALUES ($1, $2, $3, $4, $5, $6, true)",
                    wid,
                    ctx.user_id,
                    ex["id"],
                    inicio + i,
                    reps,
                    carga,
                )
    return {
        "found": True,
        "workout_id": str(wid),
        "exercise": ex["name"],
        "sets": sets,
        "reps": reps,
        "load_kg": num(carga),
        "one_rm_kg": num(epley_1rm(carga, reps)) if carga else None,
    }


# ---------------------------------------------------------------- treino: rotinas e progresso


async def _acha_exercicio(conn, nome: str) -> dict[str, Any] | None:
    return row(
        await conn.fetchrow(
            "SELECT id, name FROM exercises WHERE archived_at IS NULL"
            " AND name_norm LIKE '%' || norm_text($1) || '%'"
            " ORDER BY CASE scope WHEN 'user' THEN 0 ELSE 1 END, is_common DESC, length(name) LIMIT 1",
            nome,
        )
    )


@router.get("/training/exercises")
async def training_exercises(
    q: str = Query(min_length=2), ctx: Ctx = Depends(get_agent_ctx)
) -> dict[str, Any]:
    """Procura exercício pelo nome, para montar rotina ou registrar treino."""
    ctx.require_scope("read")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        achados = rows(
            await conn.fetch(
                "SELECT name, muscle_group, equipment FROM exercises WHERE archived_at IS NULL"
                " AND name_norm LIKE '%' || norm_text($1) || '%'"
                " ORDER BY CASE scope WHEN 'user' THEN 0 ELSE 1 END, is_common DESC, length(name) LIMIT 15",
                q,
            )
        )
    return {"query": q, "exercises": achados}


@router.get("/training/routines")
async def training_routines(ctx: Ctx = Depends(get_agent_ctx)) -> dict[str, Any]:
    """As rotinas da pessoa e a meta de hoje de cada exercício (regra de progressão + última sessão)."""
    ctx.require_scope("read")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        achadas = rows(await conn.fetch("SELECT * FROM routines WHERE archived_at IS NULL ORDER BY name"))
        saida = []
        for r in achadas:
            out = await _routine_out(conn, r)
            itens = rows(
                await conn.fetch(
                    "SELECT * FROM routine_exercises WHERE routine_id = $1 ORDER BY position, id", r["id"]
                )
            )
            alvo = {}
            for item in itens:
                alvo[str(item["exercise_id"])] = progression_out(
                    await sugestao_para(conn, ctx.user_id, item, None)
                )
            for e in out["exercises"]:
                e["next_target"] = alvo.get(e["exercise_id"])
            saida.append(out)
    return {"routines": saida}


@router.post("/training/routine", status_code=status.HTTP_201_CREATED)
async def training_routine_save(body: RoutineSaveIn, ctx: Ctx = Depends(get_agent_ctx)) -> dict[str, Any]:
    """Cria a rotina, ou troca os exercícios de uma que já tenha o mesmo nome. Se algum exercício não
    for achado, não grava nada e devolve quais faltaram."""
    ctx.require_scope("write:workout")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        achados: list[dict[str, Any]] = []
        faltou: list[str] = []
        for it in body.exercises:
            ex = await _acha_exercicio(conn, it.exercise)
            if ex is None:
                faltou.append(it.exercise)
            achados.append(ex or {})
        if faltou:
            return {"saved": False, "not_found": faltou}
        async with conn.transaction():
            rid = await conn.fetchval(
                "SELECT id FROM routines WHERE user_id = $1 AND archived_at IS NULL"
                " AND lower(name) = lower($2)",
                ctx.user_id,
                body.name.strip(),
            )
            criada = rid is None
            if criada:
                rid = await conn.fetchval(
                    "INSERT INTO routines (user_id, name, notes) VALUES ($1, $2, $3) RETURNING id",
                    ctx.user_id,
                    body.name.strip(),
                    body.notes,
                )
            else:
                await conn.execute(
                    "UPDATE routines SET notes = coalesce($2, notes), updated_at = now() WHERE id = $1",
                    rid,
                    body.notes,
                )
            await conn.execute("DELETE FROM routine_exercises WHERE routine_id = $1", rid)
            for pos, (it, ex) in enumerate(zip(body.exercises, achados, strict=True)):
                await conn.execute(
                    "INSERT INTO routine_exercises (routine_id, exercise_id, position, target_sets,"
                    " target_reps, progression_type, rep_min, rep_max, set_min, set_max, load_step_kg)"
                    " VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)",
                    rid,
                    ex["id"],
                    pos * 10,
                    it.sets,
                    it.reps,
                    it.progression,
                    it.rep_min,
                    it.rep_max,
                    it.set_min,
                    it.set_max,
                    it.load_step_kg,
                )
        out = await _routine_out(conn, row(await conn.fetchrow("SELECT * FROM routines WHERE id = $1", rid)))
    return {"saved": True, "created": criada, "routine": out}


@router.get("/training/progress")
async def training_progress(
    exercise: str = Query(min_length=2),
    n: int = Query(default=8, ge=1, le=30),
    ctx: Ctx = Depends(get_agent_ctx),
) -> dict[str, Any]:
    """As últimas sessões de um exercício (séries, volume e 1RM estimado) e a meta da próxima."""
    ctx.require_scope("read")
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        ex = await _acha_exercicio(conn, exercise)
        if ex is None:
            return {"found": False, "query": exercise}
        sessoes = rows(
            await conn.fetch(
                "SELECT w.id, w.date FROM workouts w JOIN workout_sets s ON s.workout_id = w.id"
                " WHERE w.user_id = $1 AND s.exercise_id = $2 AND s.done"
                " GROUP BY w.id, w.date ORDER BY w.date DESC, max(w.created_at) DESC LIMIT $3",
                ctx.user_id,
                ex["id"],
                n,
            )
        )
        historico = []
        for sessao in sessoes:
            sets = rows(
                await conn.fetch(
                    "SELECT * FROM workout_sets WHERE workout_id = $1 AND exercise_id = $2 AND done"
                    " ORDER BY set_no",
                    sessao["id"],
                    ex["id"],
                )
            )
            validas = [x for x in sets if not x["is_warmup"] and x["reps"] and x["load_kg"] is not None]
            estimativas = [e for x in validas if (e := epley_1rm(x["load_kg"], x["reps"])) is not None]
            historico.append(
                {
                    "date": sessao["date"],
                    "sets": [set_out(x) for x in sets],
                    "volume_kg": num(sum((Decimal(x["reps"]) * x["load_kg"] for x in validas), Decimal(0))),
                    "one_rm_kg": num(max(estimativas, default=None)),
                }
            )
        item = row(
            await conn.fetchrow(
                "SELECT re.* FROM routine_exercises re JOIN routines r ON r.id = re.routine_id"
                " WHERE r.user_id = $1 AND r.archived_at IS NULL AND re.exercise_id = $2"
                " ORDER BY r.updated_at DESC LIMIT 1",
                ctx.user_id,
                ex["id"],
            )
        )
        proximo = progression_out(await sugestao_para(conn, ctx.user_id, item, None)) if item else None
    return {"found": True, "exercise": ex["name"], "sessions": historico, "next_target": proximo}
