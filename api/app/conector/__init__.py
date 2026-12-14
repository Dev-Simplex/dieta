"""Conector MCP remoto do Dieta (`/mcp`), com OAuth 2.1 para Claude e ChatGPT.

`Conector` é a peça que o `main.py` monta no FastAPI: ele guarda o app do SDK e o recria a
cada ciclo de vida (o gerenciador de sessões do SDK só roda uma vez por instância, e os
testes sobem a API várias vezes no mesmo processo).
"""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager

from starlette.types import ASGIApp, Receive, Scope, Send

from ..ratelimit import bate_no_limite, quanto_falta
from .tools import build_server, transport_security

REGISTROS_POR_IP = 20
JANELA_REGISTRO = 3600.0


class _LimitaRegistro:
    """`/register` é público e grava no banco: um teto por IP, como o cadastro de contas."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] == "/register" and scope["method"] == "POST":
            hdr = dict(scope["headers"])
            ip = hdr.get(b"x-forwarded-for", b"").decode().split(",")[0].strip() or (
                scope["client"][0] if scope.get("client") else "?"
            )
            chave = f"register-mcp:{ip}"
            if bate_no_limite(chave, REGISTROS_POR_IP, JANELA_REGISTRO):
                corpo = json.dumps(
                    {"error": "temporarily_unavailable", "error_description": "Muitos registros"}
                ).encode()
                await send(
                    {
                        "type": "http.response.start",
                        "status": 429,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"retry-after", str(quanto_falta(chave, JANELA_REGISTRO)).encode()),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": corpo})
                return
        await self.app(scope, receive, send)


class Conector:
    def __init__(self) -> None:
        self._app: ASGIApp | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan" or self._app is None:
            if scope["type"] == "http":
                await send({"type": "http.response.start", "status": 503, "headers": []})
                await send({"type": "http.response.body", "body": b""})
            return
        await self._app(scope, receive, send)

    @asynccontextmanager
    async def lifespan(self):
        mcp = build_server()
        sub = mcp.streamable_http_app(
            stateless_http=True,
            json_response=True,
            transport_security=transport_security(),
            host="0.0.0.0",  # noqa: S104 - não é bind; só desliga a proteção automática de localhost
        )
        self._app = _LimitaRegistro(sub)
        # O gerenciador de sessões do SDK usa um grupo de tarefas do anyio, que exige abrir e fechar
        # na mesma tarefa. Uma tarefa própria cuida disso, e o lifespan só espera ela ficar pronta.
        pronto, parar = asyncio.Event(), asyncio.Event()
        falha: list[BaseException] = []

        async def segura() -> None:
            try:
                async with mcp.session_manager.run():
                    pronto.set()
                    await parar.wait()
            except BaseException as e:  # noqa: BLE001 - repassa ao lifespan
                falha.append(e)
                pronto.set()

        tarefa = asyncio.create_task(segura())
        await pronto.wait()
        if falha:
            raise falha[0]
        try:
            yield
        finally:
            parar.set()
            await tarefa
            self._app = None
