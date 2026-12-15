# Conector MCP do Dieta

Liga o seu Claude (ou o ChatGPT) ao seu Dieta: você fala "comi 2 ovos no almoço", "pesei 81,4" ou
"quanto ainda cabe hoje?" e o registro cai **na sua conta**. Cada pessoa liga a própria conta; ninguém
enxerga a conta de outra.

URL do conector: `https://dieta.spx.ia.br/mcp`

## Como ligar

**claude.ai e app do celular** (o conector vale nos dois, depois de ligado no site):
Configurações, Conectores, Adicionar conector personalizado, URL `https://dieta.spx.ia.br/mcp`, Adicionar.
Quando o Claude abrir a página do Dieta, entre com e-mail e senha e toque em **Permitir**.

**Claude Desktop**: o mesmo caminho (Configurações, Conectores, conector personalizado).

**Claude Code**:

```bash
claude mcp add --transport http dieta https://dieta.spx.ia.br/mcp
```

Depois, dentro do Claude Code, `/mcp`, escolha `dieta` e autentique no navegador.

**ChatGPT**: Configurações, Aplicativos, Avançado, ative o modo desenvolvedor, Criar aplicativo,
URL do servidor MCP `https://dieta.spx.ia.br/mcp`, autenticação OAuth. Entre e permita quando o ChatGPT abrir o Dieta.

Conta criada só com o Google não tem senha: entre no Dieta em outra aba (o botão do Google) e recarregue a
página de permissão. A tela reconhece que você já entrou.

## O que ele faz

| Ferramenta | Para quê |
|---|---|
| `get_today` | saldo do dia: meta, comido, o que ainda cabe, previsto, água |
| `prepare_meal` | entende "arroz 200, frango 150" ou "2 ovos" e mostra o que somaria. **Não grava** |
| `confirm_meal` | grava o que a pessoa viu e confirmou (não duplica se repetir) |
| `open_day` | abre hoje ou ontem pelo dia-modelo da semana |
| `can_i_eat` | cabe esse alimento no que resta? |
| `swap_food` | quantos gramas de outro alimento equivalem |
| `log_weight` | grava a pesagem |
| `log_workout` | grava séries ("supino 4x8 60") |
| `search_exercises` | acha o exercício pelo nome, antes de montar rotina |
| `list_routines` | rotinas, regra de progressão de cada exercício e a meta de hoje |
| `save_routine` | monta ou troca uma rotina (progressão fixa, linear, dupla ou tripla) |
| `get_training_progress` | evolução de um exercício e a meta da próxima sessão |
| `search_product` / `save_product` | produto de marca no Open Food Facts; salva só depois de você conferir a embalagem |

O app faz a conta; o Claude só interpreta a frase. Ele **nunca muda meta, dieta ou plano** (isso é no app).

## Revogar

Dieta, Ajustes, Agentes: o conector aparece como "Claude (conector)" (ou o nome do aplicativo), com a
última vez que usou. **Revogar** derruba o acesso na hora e o app não consegue renovar.

## Como funciona (para quem mantém)

- Transporte Streamable HTTP em `/mcp` (SDK oficial `mcp` 2.x, modo sem sessão e resposta JSON).
- OAuth 2.1: metadados em `/.well-known/oauth-protected-resource/mcp` e `/.well-known/oauth-authorization-server`,
  registro dinâmico (`/register`, só redirects do Claude, ChatGPT e localhost), `/authorize` com PKCE S256
  obrigatório, `/token` (authorization_code e refresh_token com rotação), `/revoke`.
- O token de acesso (1 h) e o refresh (90 dias, rotativo) são uma **chave de agente**: cada conexão é uma linha
  de `agent_keys` (migration `0008`), com os cinco escopos. Revogou em Ajustes, parou tudo.
- As ferramentas chamam as mesmas funções de `/agent/*`; o código está em `api/app/conector/`
  (`provider.py` OAuth, `pages.py` telas de entrar e permitir, `tools.py` ferramentas).
- Qualquer chave de agente emitida em Ajustes também vale em `/mcp` (`Authorization: Bearer dt_...`).
- Caddy: o bloco `@conector` em `deploy/Caddyfile.dieta` manda `/mcp` e as rotas OAuth à API sem tirar prefixo.
- Limites conhecidos: o contador de limite de requisições vive na memória do processo (API em processo único).
