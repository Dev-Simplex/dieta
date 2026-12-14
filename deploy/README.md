# Produção

O Dieta roda num servidor com Docker, atrás de um Caddy que já atende outros apps na rede Docker `web`. Nenhuma
porta é publicada: só o Caddy fala com a internet, em HTTPS.

| Peça | Arquivo |
|---|---|
| Compose de produção | `deploy/docker-compose.dieta.yml` |
| Bloco do Caddy | `deploy/Caddyfile.dieta` |
| Segredos | `.env` do servidor, variáveis `DIETA_*` (nunca no git) |

## Subir uma versão nova

`git archive` manda exatamente o que está commitado: nada de `node_modules`, `.venv` ou `.env`.

```bash
git archive HEAD | ssh <servidor> 'rm -rf <pasta>/dieta && mkdir -p <pasta>/dieta && tar xf - -C <pasta>/dieta'
scp deploy/docker-compose.dieta.yml <servidor>:<pasta>/docker-compose.dieta.yml
ssh <servidor> 'cd <pasta> && docker compose -f docker-compose.dieta.yml up -d --build'
```

As migrations rodam sozinhas no boot da API: se alguma falhar, a API não sobe.
