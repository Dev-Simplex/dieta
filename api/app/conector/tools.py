"""Servidor MCP do Dieta: as ferramentas que o Claude e o ChatGPT enxergam.

Cada ferramenta chama a **mesma função** da rota `/agent/*` correspondente, com o contexto
da pessoa dona do token. Nada aqui calcula nutrição: o app faz a conta, o modelo só interpreta.
"""

from __future__ import annotations

import datetime
import json
from decimal import Decimal
from typing import Any, Literal

from fastapi import HTTPException
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ToolAnnotations
from pydantic import BaseModel, Field

from ..config import get_settings
from ..db import user_conn
from ..deps import Ctx
from ..ratelimit import bate_no_limite, quanto_falta
from ..routers import agent
from ..security import sha256
from .provider import PROVIDER

INSTRUCOES = """\
Dieta é o app de comida, peso e treino da pessoa. Você interpreta o que ela disse; o app faz a conta.
Regras que valem sempre:
- Nunca some, converta nem estime caloria de cabeça: use as ferramentas e repasse o que elas devolvem.
- Registrar comida tem dois passos: prepare_meal (não grava) e, depois de a pessoa confirmar, confirm_meal.
  Mostre sempre o que o app entendeu antes de confirmar.
- Meta é da pessoa. Você não muda meta, dieta nem plano; isso se faz no app, em Ajustes.
- Se o dia não estiver aberto, use open_day e siga (só hoje ou ontem).
- Fale em português, curto, sem jargão. Nunca mostre o token das ferramentas.
"""

LEITURA = ToolAnnotations(read_only_hint=True, open_world_hint=False)
ESCRITA = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)


class MealItem(BaseModel):
    query: str | None = Field(
        default=None, description="Nome do alimento, como a pessoa disse (ex.: ovo, arroz)."
    )
    food_id: str | None = Field(
        default=None, description="Id de um candidato devolvido antes, para escolher outro alimento."
    )
    grams: float | None = Field(default=None, gt=0, description="Gramas, quando a pessoa disse o peso.")
    qty: float | None = Field(
        default=None, gt=0, description='Contagem de porção ("3 ovos" = 3). Use no lugar de grams.'
    )
    portion: str | None = Field(
        default=None, description='Medida dita pela pessoa ("fatia", "colher de sopa").'
    )
    estimated: bool = Field(
        default=False, description='Verdadeiro se a quantidade é chute ("mais ou menos 200").'
    )


class RoutineExercise(BaseModel):
    exercise: str = Field(description="Nome do exercício.")
    sets: int = Field(default=3, gt=0, le=20, description="Séries.")
    reps: int = Field(default=10, gt=0, le=100, description="Repetições por série (ou o início da faixa).")
    progression: Literal["none", "linear", "double", "triple"] = Field(
        default="none", description="Regra de progressão."
    )
    rep_min: int | None = Field(default=None, gt=0, le=100, description="Faixa de repetições: mínimo.")
    rep_max: int | None = Field(default=None, gt=0, le=100, description="Faixa de repetições: máximo.")
    set_min: int | None = Field(default=None, gt=0, le=20, description="Progressão tripla: mínimo de séries.")
    set_max: int | None = Field(default=None, gt=0, le=20, description="Progressão tripla: máximo de séries.")
    load_step_kg: float = Field(default=2.5, gt=0, le=100, description="Quanto sobe a carga, em kg.")


def _dec(v: float | None) -> Decimal | None:
    return None if v is None else Decimal(str(v))


def _json(obj: Any) -> str:
    return json.dumps(obj, default=str, ensure_ascii=False, separators=(",", ":"))


async def _ctx() -> Ctx:
    tok = get_access_token()
    if tok is None or not tok.subject:
        raise ToolError("Não autenticado. Conecte o Dieta de novo.")
    c = tok.claims or {}
    chave = f"agente:{c.get('key_id')}"
    if bate_no_limite(chave, int(c.get("rate_limit") or 60)):
        raise ToolError(f"Muitas requisições. Espere {quanto_falta(chave)} segundos e tente de novo.")
    ctx = Ctx(
        user_id=str(tok.subject),
        actor=f"agent:{c.get('name') or 'conector'}",
        agent_key_id=c.get("key_id"),
        scopes=tuple(tok.scopes),
    )
    # com o contexto da pessoa: a RLS de agent_keys esconde a linha de quem não tem app.user_id
    async with user_conn(ctx.user_id, ctx.actor) as conn:
        await conn.execute("UPDATE agent_keys SET last_used_at = now() WHERE id = $1", c.get("key_id"))
    return ctx


def _falha(e: HTTPException) -> ToolError:
    msg = e.detail if isinstance(e.detail, str) else _json(e.detail)
    if e.status_code == 403 and "escopo" in msg:
        msg += ". Emita uma chave com esse acesso em Ajustes, Agentes."
    return ToolError(msg)


def _g(v: Any) -> str:
    return "?" if v is None else f"{v:g}"


def _macros(m: dict[str, Any] | None) -> str:
    if not m:
        return "sem dados"
    return (
        f"{_g(m.get('kcal'))} kcal · {_g(m.get('carb_g'))} g carbo · "
        f"{_g(m.get('protein_g'))} g proteína · {_g(m.get('fat_g'))} g gordura"
    )


def build_server() -> MCPServer:
    s = get_settings()
    base = s.public_url
    mcp = MCPServer(
        "Dieta",
        instructions=INSTRUCOES,
        auth_server_provider=PROVIDER,
        auth=AuthSettings(
            issuer_url=base,
            resource_server_url=f"{base}/mcp",
            validate_token_resource=False,
            client_registration_options=ClientRegistrationOptions(enabled=True),
            revocation_options=RevocationOptions(enabled=True),
        ),
    )

    @mcp.tool(title="Saldo do dia", annotations=LEITURA)
    async def get_today() -> str:
        """Mostra o dia de hoje da pessoa: meta, o que já foi comido, o que ainda cabe, o que está previsto
        e não foi comido, água e treino. Use para "quanto ainda posso comer?" ou "como estou hoje?".
        Se o dia não estiver aberto, avise e ofereça open_day."""
        ctx = await _ctx()
        try:
            d = await agent.today(ctx)
        except HTTPException as e:
            raise _falha(e) from e
        if not d.get("day_open"):
            return f"O dia {d['date']} ainda não está aberto. Use open_day para abrir.\n{_json(d)}"
        pend = d.get("pending") or []
        linhas = [
            f"Hoje, {d['date']}.",
            f"Meta: {_macros(d['target'])}.",
            f"Já comido: {_macros(d['consumed'])}.",
            f"Ainda cabe: {_macros(d['remaining_if_skip'])}.",
            f"Água: {d['water_ml']} ml.",
        ]
        if pend:
            linhas.append(
                "Previsto e ainda não comido: "
                + "; ".join(f"{p['name']} {_g(p['grams'])} g ({p['slot']})" for p in pend)
                + "."
            )
        if d.get("has_estimates"):
            linhas.append("Atenção: há itens com quantidade estimada.")
        return "\n".join(linhas) + "\n" + _json(d)

    @mcp.tool(title="Preparar registro de comida", annotations=LEITURA)
    async def prepare_meal(
        text: str | None = Field(
            default=None, description='Frase da pessoa, ex.: "almoço: arroz 200, frango 150" ou "2 ovos".'
        ),
        items: list[MealItem] | None = Field(
            default=None, description="Itens já interpretados por você (alternativa ao texto)."
        ),
        meal: str | None = Field(
            default=None,
            description="Nome da refeição (café, almoço, jantar...). Sem nome, o app escolhe pelo horário.",
        ),
        date: datetime.date | None = Field(
            default=None, description="Dia do registro (AAAA-MM-DD). Sem data, hoje."
        ),
    ) -> str:
        """PRIMEIRO PASSO do registro de comida. NÃO grava nada: o app interpreta o que a pessoa comeu, acha os
        alimentos, converte porções em gramas e calcula quanto sobraria do dia. Mostre à pessoa, com suas palavras,
        o que o app entendeu (alimento, quantidade, refeição e quanto sobra) e ESPERE ela confirmar. Só depois chame
        confirm_meal com o token. Se vier "unmatched" (alimento não achado) ou "missing_grams"/"missing_portion",
        pergunte só o que falta e chame prepare_meal de novo; não invente alimento parecido. Se o dia não estiver
        aberto (day_open falso), chame open_day e depois prepare_meal de novo. O token é interno: não mostre."""
        ctx = await _ctx()
        itens = [
            agent.ItemIn(
                query=i.query,
                food_id=i.food_id,
                grams=_dec(i.grams),
                qty=_dec(i.qty),
                portion=i.portion,
                estimated=i.estimated,
            )
            for i in (items or [])
        ]
        try:
            r = await agent.diary_prepare(agent.PrepareIn(date=date, slot=meal, text=text, items=itens), ctx)
        except HTTPException as e:
            raise _falha(e) from e
        linhas = [f"Refeição: {r['slot']['name']} ({r['date']})."]
        for it in r["items"]:
            g = f"{_g(it['grams'])} g" if it.get("grams") is not None else "quantidade não informada"
            extra = f" [{it['portion']}]" if it.get("portion") else ""
            achou = "" if (it.get("food_id") or it.get("recipe_id")) else " NÃO ENCONTRADO"
            linhas.append(f"- {it['name']}: {g}{extra}{achou}")
        if r["unmatched"]:
            linhas.append("Não achei na tabela: " + ", ".join(r["unmatched"]) + ". Pergunte outro nome.")
        if r["missing_grams"]:
            linhas.append("Falta a quantidade de: " + ", ".join(r["missing_grams"]) + ".")
        if r["missing_portion"]:
            linhas.append(
                "Sem porção cadastrada (peça o peso em gramas): " + ", ".join(r["missing_portion"]) + "."
            )
        if not r["day_open"]:
            linhas.append("O dia não está aberto: use open_day e prepare de novo.")
        if r.get("preview"):
            p = r["preview"]
            linhas.append(f"Isso soma: {_macros(p['adds'])}.")
            linhas.append(f"Depois disso ainda cabe: {_macros(p['remaining_after'])}.")
        linhas.append(
            "PRONTO PARA CONFIRMAR: mostre à pessoa e só então chame confirm_meal."
            if r["ready"]
            else "AINDA NÃO ESTÁ PRONTO para confirmar."
        )
        return "\n".join(linhas) + "\n" + _json(r)

    @mcp.tool(title="Confirmar registro de comida", annotations=ESCRITA)
    async def confirm_meal(token: str = Field(description="O token devolvido por prepare_meal.")) -> str:
        """SEGUNDO PASSO: grava no diário o que prepare_meal interpretou. Chame só depois de a pessoa ter visto e
        confirmado o que o app entendeu. O token vale 15 minutos; se expirou, chame prepare_meal de novo.
        Confirmar duas vezes o mesmo token não duplica."""
        ctx = await _ctx()
        try:
            r = await agent.diary_commit(agent.CommitIn(token=token), sha256(token)[:40], ctx)
        except HTTPException as e:
            raise _falha(e) from e
        n = len(r["entry_ids"])
        if r.get("repeated"):
            return f"Já estava registrado ({n} item(ns) em {r['date']}). Nada foi duplicado.\n" + _json(r)
        return f"Registrado: {n} item(ns) em {r['date']}.\n" + _json(r)

    @mcp.tool(title="Abrir o dia", annotations=ESCRITA)
    async def open_day(
        date: datetime.date | None = Field(
            default=None, description="Hoje ou ontem (AAAA-MM-DD). Sem data, hoje."
        ),
    ) -> str:
        """Abre o dia pelo dia-modelo da semana-padrão da pessoa. Necessário antes de registrar comida quando o dia
        está fechado. Só hoje e ontem; dia futuro ou antigo é na tela do app. Se já estava aberto, não é erro."""
        ctx = await _ctx()
        try:
            r = await agent.diary_open(agent.OpenIn(date=date), ctx)
        except HTTPException as e:
            if e.status_code == 409:
                return "O dia já estava aberto. Pode registrar."
            raise _falha(e) from e
        return (
            f"Dia {r['date']} aberto ({r['plan_day'] or 'sem dia-modelo'}, {r['planned_count']} itens previstos).\n"
            + _json(r)
        )

    @mcp.tool(title="Cabe isso?", annotations=LEITURA)
    async def can_i_eat(
        food: str = Field(description="Alimento, pelo nome."),
        grams: float = Field(gt=0, description="Quantidade em gramas."),
    ) -> str:
        """Responde se um alimento cabe no que ainda resta do dia, sem gravar nada. Para "cabe uma banana?"
        converta a quantidade em gramas antes de chamar."""
        ctx = await _ctx()
        try:
            r = await agent.can_i_eat(food, Decimal(str(grams)), ctx)
        except HTTPException as e:
            raise _falha(e) from e
        if not r.get("found"):
            return f'Não achei "{food}" na tabela. Pergunte outro nome.'
        if not r.get("day_open"):
            return f"Achei {r['name']}, mas o dia não está aberto. Use open_day."
        veredito = "Cabe" if r["fits"] else "Não cabe por inteiro"
        return (
            f"{veredito}: {_g(r['grams'])} g de {r['name']} somam {_macros(r['adds'])}. "
            f"Depois disso ainda cabe: {_macros(r['remaining_after'])}.\n" + _json(r)
        )

    @mcp.tool(title="Trocar um alimento por outro", annotations=LEITURA)
    async def swap_food(
        food: str = Field(description="Alimento que a pessoa quer trocar."),
        grams: float = Field(gt=0, description="Quantidade dele, em gramas."),
        by: str = Field(description="Alimento pelo qual trocar."),
    ) -> str:
        """Calcula quantos gramas do outro alimento equivalem, pelo macro de referência do grupo. Não grava nada."""
        ctx = await _ctx()
        try:
            r = await agent.substitute(agent.SubstituteIn(food=food, grams=Decimal(str(grams)), by=by), ctx)
        except HTTPException as e:
            raise _falha(e) from e
        if not r.get("found"):
            return "Não achei um dos dois alimentos na tabela. Pergunte outro nome."
        if r.get("equivalent") is None and "to" not in r:
            return f"Não consegui equivaler: {r.get('reason')}"
        return (
            f"{_g(r['from']['grams'])} g de {r['from']['name']} equivalem a {_g(r['to']['grams'])} g de "
            f"{r['to']['name']} (pelo macro {r['reference_macro']}; diferença de {_g(r['delta_kcal'])} kcal).\n"
            + _json(r)
        )

    @mcp.tool(title="Registrar peso", annotations=ESCRITA)
    async def log_weight(
        kg: float = Field(gt=0, le=400, description="Peso em quilos, ex.: 104.2."),
        date: datetime.date | None = Field(default=None, description="Dia da pesagem. Sem data, hoje."),
    ) -> str:
        """Grava a pesagem do dia. Se já havia uma no mesmo dia, ela é substituída."""
        ctx = await _ctx()
        try:
            r = await agent.weight(agent.WeightIn(date=date, kg=Decimal(str(kg))), ctx)
        except HTTPException as e:
            raise _falha(e) from e
        return f"Peso registrado: {_g(r['kg'])} kg em {r['date']}."

    @mcp.tool(title="Registrar treino", annotations=ESCRITA)
    async def log_workout(
        text: str | None = Field(
            default=None,
            description='No formato "supino 4x8 62,5" (exercício, séries x repetições, carga em kg).',
        ),
        exercise: str | None = Field(default=None, description="Exercício, se não usar o texto."),
        sets: int | None = Field(default=None, gt=0, le=20, description="Séries."),
        reps: int | None = Field(default=None, gt=0, le=100, description="Repetições por série."),
        load_kg: float | None = Field(default=None, ge=0, description="Carga em kg."),
        date: datetime.date | None = Field(default=None, description="Dia do treino. Sem data, hoje."),
    ) -> str:
        """Registra séries feitas de um exercício ("supino 4x8 60" vira quatro séries). Um exercício por chamada."""
        ctx = await _ctx()
        try:
            r = await agent.workout(
                agent.WorkoutIn(
                    date=date, text=text, exercise=exercise, sets=sets, reps=reps, load_kg=_dec(load_kg)
                ),
                ctx,
            )
        except HTTPException as e:
            raise _falha(e) from e
        return "Treino registrado.\n" + _json(r)

    @mcp.tool(title="Buscar exercício", annotations=LEITURA)
    async def search_exercises(
        query: str = Field(min_length=2, description='Parte do nome, ex.: "supino", "agachamento".'),
    ) -> str:
        """Procura exercício pelo nome no catálogo da pessoa. Use antes de montar uma rotina, para
        escolher o nome certo."""
        ctx = await _ctx()
        try:
            r = await agent.training_exercises(query, ctx)
        except HTTPException as e:
            raise _falha(e) from e
        return _json(r)

    @mcp.tool(title="Ver rotinas de treino", annotations=LEITURA)
    async def list_routines() -> str:
        """Lista as rotinas de treino da pessoa, com séries, repetições, a regra de progressão de cada
        exercício e a meta de hoje (carga da última vez já ajustada pela regra)."""
        ctx = await _ctx()
        try:
            r = await agent.training_routines(ctx)
        except HTTPException as e:
            raise _falha(e) from e
        return _json(r)

    @mcp.tool(title="Montar rotina de treino", annotations=ESCRITA)
    async def save_routine(
        name: str = Field(min_length=1, max_length=120, description='Nome da rotina, ex.: "Treino A".'),
        exercises: list[RoutineExercise] = Field(min_length=1, description="Exercícios, na ordem do treino."),
        notes: str | None = Field(default=None, description="Observação da rotina."),
    ) -> str:
        """Cria a rotina, ou troca os exercícios de uma que já tenha esse nome. Progressão: "none" (repete),
        "linear" (bateu séries x reps, sobe a carga), "double" (reps dentro de uma faixa, depois carga) ou
        "triple" (reps, depois séries, depois carga). Se algum exercício não existir, nada é gravado:
        use search_exercises e tente de novo."""
        ctx = await _ctx()
        try:
            r = await agent.training_routine_save(
                agent.RoutineSaveIn(
                    name=name,
                    notes=notes,
                    exercises=[agent.RoutineItemIn(**e.model_dump()) for e in exercises],
                ),
                ctx,
            )
        except HTTPException as e:
            raise _falha(e) from e
        if not r["saved"]:
            return "Não gravei. Exercícios não achados: " + ", ".join(r["not_found"]) + ". Use search_exercises."
        return ("Rotina criada.\n" if r["created"] else "Rotina atualizada.\n") + _json(r["routine"])

    @mcp.tool(title="Progresso no treino", annotations=LEITURA)
    async def get_training_progress(
        exercise: str = Field(min_length=2, description='Exercício, ex.: "supino".'),
        sessions: int = Field(default=8, ge=1, le=30, description="Quantas sessões olhar."),
    ) -> str:
        """Mostra a evolução de um exercício (carga, repetições, volume, 1RM estimado por sessão) e a meta da
        próxima sessão pela regra de progressão da rotina. O 1RM fica vazio acima de 12 repetições."""
        ctx = await _ctx()
        try:
            r = await agent.training_progress(exercise, sessions, ctx)
        except HTTPException as e:
            raise _falha(e) from e
        if not r["found"]:
            return f'Exercício "{exercise}" não encontrado. Use search_exercises.'
        return _json(r)

    @mcp.tool(title="Buscar produto de marca", annotations=LEITURA)
    async def search_product(
        query: str | None = Field(
            default=None, min_length=2, description='Nome do produto, ex.: "pão integral nutri nature".'
        ),
        barcode: str | None = Field(
            default=None, min_length=8, max_length=14, description="Código de barras."
        ),
    ) -> str:
        """Procura produto de marca no Open Food Facts (base colaborativa que ERRA). Não grava nada. Leia os números
        para a pessoa e peça para conferir com a embalagem; cada candidato diz se a conta fecha (Atwater). Só depois
        de ela confirmar, chame save_product com o token do candidato."""
        ctx = await _ctx()
        try:
            r = await agent.busca_produto(query, barcode, ctx)
        except HTTPException as e:
            raise _falha(e) from e
        if not r["found"]:
            return "Não achei esse produto no Open Food Facts."
        linhas = []
        for c in r["candidates"]:
            ok = "conta fecha" if c["atwater"]["ok"] else "ATENÇÃO: a conta NÃO fecha"
            linhas.append(
                f"- {c['name']} ({c.get('brand') or 'sem marca'}): {_g(c['kcal'])} kcal, carbo {_g(c['carb_g'])} g, "
                f"proteína {_g(c['protein_g'])} g, gordura {_g(c['fat_g'])} g por 100 g; {ok}."
            )
        return (
            "\n".join(linhas) + "\nPeça para a pessoa conferir com a embalagem antes de salvar.\n" + _json(r)
        )

    @mcp.tool(title="Salvar produto confirmado", annotations=ESCRITA)
    async def save_product(
        token: str = Field(description="Token do candidato devolvido por search_product."),
        name: str | None = Field(default=None, description="Nome curto, se a pessoa quiser encurtar."),
        portion_label: str | None = Field(default=None, description='Nome da porção ("fatia", "unidade").'),
        portion_g: float | None = Field(default=None, gt=0, description="Gramas da porção."),
    ) -> str:
        """Salva na tabela pessoal da pessoa o produto que ela CONFIRMOU com a embalagem. O app recusa o que não fecha
        na conta. Fica só na conta dela, não na da casa."""
        ctx = await _ctx()
        try:
            r = await agent.importa_produto(
                agent.ImportaIn(
                    token=token, name=name, portion_label=portion_label, portion_g=_dec(portion_g)
                ),
                ctx,
            )
        except HTTPException as e:
            raise _falha(e) from e
        if r.get("repeated"):
            return f"{r['name']} já estava salvo.\n" + _json(r)
        return f"Salvo: {r['name']} ({_g(r.get('kcal'))} kcal por 100 g).\n" + _json(r)

    return mcp


def transport_security() -> TransportSecuritySettings:
    # o acesso é por bearer (sem cookie), então a defesa contra DNS rebinding não agrega aqui
    return TransportSecuritySettings(enable_dns_rebinding_protection=False)
