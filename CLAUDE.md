# Dieta — brief para sessões de build

App de dieta e treino: planejar a dieta, registrar planejado × consumido com saldo do dia, treino com séries e cargas,
peso, medidas e fotos. Contas abertas e MCP para o assistente de IA de cada pessoa. Projeto aberto da SimplexIA.

## Leia nesta ordem

1. `README.md` e `CONTRIBUTING.md` — como rodar e como contribuir.
2. `docs/LOGICA-DO-DOMINIO.md` — regras escritas para humanos e agentes.
3. `PRODUCT.md` (verdade do produto) e `DESIGN.md` (sistema visual **"A cozinha da casa"**). **Toda tela nova herda o
   `DESIGN.md`.**
4. `agent/mcp/README.md` — o MCP remoto.

## Decisões que não se rediscutem

- **Sem gasto adaptativo**: meta = fórmula explícita × fator fixo ± ajuste, ou valor sobrescrito. **A pessoa define a
  meta; o app calcula e mostra.**
- **Treino dentro** (rotinas, sessão ao vivo, séries, carga, recordes). Calorias do treino **não** somam à meta.
- **Sem relógio/pulseira.**
- Tudo **por 100 g** internamente; porções caseiras são rótulos de conversão.
- Planejado e consumido são a **mesma tabela** com estado; foto sem quantidade é **estimativa marcada**.
- A IA interpreta; o cálculo é determinístico.
- Nada de dado real de usuário, foto, dump ou `.env` no git. Repositório público.

## Stack

- `api/`: FastAPI + Python 3.11 + Pydantic v2 + SQLAlchemy 2 async + migrations SQL versionadas. Motor puro em
  `api/app/motor/` com pytest.
- `web/`: React 19 + Vite + TypeScript + Tailwind v4 + shadcn/ui + TanStack Query + React Router 7 + PWA.
- `db/`: migrations, views `v_*`, funções `fn_*`, RLS, auditoria, sementes (TACO, exercícios, grupos).
- `etl/`: sementes das bases brasileiras.
- Postgres 16 em Docker (DEV, porta 5442); produção em `deploy/`.

## Convenções

- Código em inglês; docs, commits e strings em português do Brasil com acentuação completa. Conventional Commits.
  Escopos: `api`, `web`, `db`, `motor`, `agent`, `treino`, `corpo`, `etl`, `deploy`, `docs`.
- Não reportar "pronto" sem pytest / tsc / build. Nunca `git add .`. Toda mudança entra por PR.
