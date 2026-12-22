# Dieta

App de dieta e treino, em português: planejar a dieta, registrar planejado × consumido com saldo do dia, treino com
séries e cargas, peso, medidas e fotos. Cada pessoa cria a própria conta e pode ligar o próprio assistente de IA
(Claude, ChatGPT) pelo MCP. No ar em https://dieta.spx.ia.br. Projeto aberto da [SimplexIA](https://spx.ia.br).

Quer ajudar? Leia o [`CONTRIBUTING.md`](CONTRIBUTING.md) e pegue uma issue com a etiqueta `bom para começar`.

## Rodar em DEV

```bash
cp .env.example .env                 # credenciais só de DEV
docker compose up -d                 # Postgres 16 em localhost:5442
cd api
uv sync                              # Python 3.11 + dependências
uv run python -m app.migrate         # schema, RLS, grupos de substituição
uv run python ../etl/seed_taco.py    # 597 alimentos da TACO (camada global)
uv run python ../etl/seed_exercises.py   # 1.322 exercícios (ExerciseDB + complemento)
uv run pytest -q                     # motor + paridade com a planilha
uv run uvicorn app.main:app --reload --port 8042   # API em http://127.0.0.1:8042/docs
```

Os desenhos de movimento dos exercícios (`web/public/exercicios/`, Everkinetic, CC BY-SA 4.0) já vêm no
repositório. Para gerá-los de novo a partir de `etl/everkinetic/mapa.csv`: `python3 etl/build_everkinetic.py`
(precisa de rede; ver o docstring do script e o `NOTICE.md`).

Os desenhos do mapa muscular (`web/src/lib/musclemap/`, MuscleMap, MIT) também já vêm no repositório. Para gerá-los
de novo: `python3 etl/build_musclemap.py` (precisa de rede; baixa os caminhos SVG do commit fixo, ver o docstring
do script e o `NOTICE.md`).

Web (PWA mobile-first) em outra aba do terminal, com a API no ar:

```bash
cd web
npm install
npm run dev          # http://127.0.0.1:5173 — o proxy /api fala com a API em 8042
npm run build        # tsc + vite build
```

Para testar o aviso de fim do descanso com a tela bloqueada no Android (o service worker só existe no build, não no
`npm run dev`, e a notificação exige contexto seguro):

```bash
cd web
npm run build && npm run preview     # com a API no ar; anote a porta que o preview mostrar
```

Ligue o celular ao PC por cabo USB (depuração USB ativa), abra `chrome://inspect/#devices` no Chrome do PC, ative
"Port forwarding" para a porta do preview e abra `localhost:<porta>` no Chrome do celular: `localhost` conta como
contexto seguro. No treino, toque em "Avisar com a tela bloqueada", permita, marque uma série, bloqueie a tela e
espere o fim do descanso.

Para criar uma conta pela linha de comando (o cadastro pela tela também funciona):

```bash
uv run python -m app.cli create-user --email voce@exemplo.com --name "Ana"
```

## Verificar antes de dizer "pronto"

```bash
cd api && uv run pytest -q && uv run ruff check . ../etl && uv run ruff format --check . ../etl
```
