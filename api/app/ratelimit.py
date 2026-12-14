"""Limite de requisições — janela deslizante, na memória do processo.

Duas portas precisam disso e por motivos diferentes:

* **`/auth/login`** é a porta pública sem credencial: sem limite, é convite a força
  bruta. O limite é por IP **e** por e-mail, porque atacar uma conta de mil IPs e
  atacar mil contas de um IP são ataques diferentes.
* **`/agent/*`** é a porta dos agentes. A coluna `agent_keys.rate_limit` existe
  desde o primeiro schema com 60/min de padrão, e até 14/09/2026 nenhum código a
  lia — era enfeite. Com chave de terceiro isso deixa de ser aceitável.

**O que este módulo não é:** ele conta na memória de um processo. Com mais de um
worker ou mais de um contêiner, cada um conta o seu, e o limite real vira N vezes o
configurado. Hoje a API roda em processo único, então o número bate; no dia em que
escalar, isto tem de virar Redis ou uma tabela — e este parágrafo é o aviso.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque

_janelas: dict[str, deque[float]] = defaultdict(deque)


def bate_no_limite(chave: str, limite: int, janela_s: float = 60.0) -> bool:
    """Registra uma tentativa e diz se ela passou do limite na janela.

    Devolve `True` quando a requisição **deve ser recusada**.
    """
    if limite <= 0:
        return False
    agora = time.monotonic()
    fila = _janelas[chave]
    corte = agora - janela_s
    while fila and fila[0] < corte:
        fila.popleft()
    if len(fila) >= limite:
        return True
    fila.append(agora)
    return False


def quanto_falta(chave: str, janela_s: float = 60.0) -> int:
    """Segundos até a vaga mais antiga sair da janela — o `Retry-After`."""
    fila = _janelas.get(chave)
    if not fila:
        return 0
    return max(1, int(janela_s - (time.monotonic() - fila[0])) + 1)


def esquece(chave: str) -> None:
    """Zera a contagem — o login chama isto quando a senha estava certa."""
    _janelas.pop(chave, None)
