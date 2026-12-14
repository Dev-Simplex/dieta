# Como contribuir

1. Pegue uma issue (as de `bom para começar` são as mais curtas) e comente que vai fazer.
2. Crie um branch a partir de `main`, com um nome curto: `feat/treino-timer`, `fix/saldo-do-dia`.
3. Rode o app em DEV seguindo o `README.md`.
4. Antes de abrir o PR: `cd api && uv run pytest -q && uv run ruff check .` e `cd web && npm run build`.
5. Abra o PR com o que mudou, como testou e um print se mexeu em tela.

## Regras

- Leia `CLAUDE.md` (brief), `docs/LOGICA-DO-DOMINIO.md` (regras) e `DESIGN.md` (tela nova herda dele).
- Commits no padrão `tipo(escopo): descrição`, em português.
- Regra de cálculo (meta, saldo, progressão, 1RM) mora no motor (`api/app/motor/`) com teste ao lado.
- Nunca commitar `.env`, chave, dump de banco, foto ou dado real de pessoa.
- Código de projeto com licença incompatível (por exemplo AGPL) não entra copiado: reescreva a ideia.
