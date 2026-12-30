# Product

<!-- impeccable:product-schema 1 -->

## Platform

web (PWA, mobile-first)

## Stack

`web/` em React 19 + Vite + TypeScript + Tailwind v4 + shadcn/ui + TanStack Query + React Router 7 + PWA, sobre a
API FastAPI em `api/` e Postgres 16 com RLS.

## Users

Pessoas que querem seguir uma dieta definida por elas e acompanhar o treino, cada uma com a própria conta, diário,
metas e treino. Uma casa (família) pode dividir tabela de alimentos, receitas e compras; corpo e diário são de cada um.

Cena principal: **celular, uma mão, na hora da refeição e na academia**, sessões de segundos, luz variável.
Desktop para planejar a semana. O assistente de IA de cada pessoa (Claude, ChatGPT) entra pelo MCP.

## Product Purpose

Planejar a dieta por dias-modelo, registrar **planejado × consumido** com o saldo do dia por macro, e medir se está
funcionando (peso com tendência, medidas, fotos, treino com séries e cargas, aderência). A pergunta que o app
responde: **"O que eu como agora, quanto ainda cabe hoje, e está funcionando?"**

## Positioning

Uma planilha de dieta virada software, com três laços que a planilha não fecha: registrar o consumido, trocar
alimentos por equivalência de grupo e medir o resultado. **Sem gasto adaptativo** (a pessoa define a meta; o app
calcula e mostra a fórmula ao lado), tudo por 100 g com base brasileira (TACO), e a IA só interpreta, nunca decide.

## Operating Context

- Refeições em faixas (café, pré-treino, almoço, lanche, jantar, ceia); comida prática e repetível.
- Registro custa **um toque para "comi como planejado"** e **três toques para uma refeição planejada**; fora do
  plano entra pela busca, por foto (estimativa marcada) ou pelo assistente.
- Treino ao vivo na academia, com o celular na mão entre séries.
- Calendário de presença no treino: a pessoa planeja seus dias, vê na hora se foi e no dia seguinte se faltou, e
  acompanha as idas da semana, do mês e do ano. O app reconhece a atividade registrada no treino; descanso não é falta.
- Copiloto do treino: resume hoje, semana, mês e ano com comparação pelo mesmo trecho anterior e frases curtas de
  incentivo baseadas nos números. Em Hoje, o app descreve a situação da pessoa e mostra logo abaixo uma frase
  histórica do mesmo par, com autor e fonte, rotacionado pela data. Reconhece pausas longas sem culpa e oferece
  um recomeço. Comida aparece só como constância de registro. Não altera metas, treinos ou planos.

## Capabilities and Constraints

- Estados de uma entrada do diário: planejado, comi como planejado, ajustei, pulei, fora do plano; estimativa
  marcada até confirmar; o dia não fecha com estimativa pendente.
- Sinais do saldo por nutriente: ok / falta / estourou (±2 % da meta).
- Nutriente sem dado na fonte nunca vira zero: fica marcado como faltante.
- Sem relógio/pulseira e sem coach que altera metas.
- Fotos ficam em volume no servidor, nunca no git. Dado de saúde: nada de dado real de usuário no repositório.
- Terminologia: faixa de refeição, dia-modelo, semana-padrão, saldo, sobra se pular, camada (meus / casa / base).

## Brand Commitments

Identidade própria do app. **Linhagem visual fixada em 12/09/2026:** interface **amigável e familiar** — cartões
brancos arredondados sobre fundo claro, coral de marca, um matiz por macro (carboidrato rosa, proteína azul, gordura
âmbar), letra arredondada, barra de abas embaixo. O sistema gravado está em `DESIGN.md`; não reabrir a direção
visual sem decisão de produto.

## Product Principles

1. **A pessoa define; o app calcula e mostra.** Fórmula sempre visível ao lado do valor escolhido.
2. **Registrar custa segundos.** Um toque para "comi"; nada de modais empilhados; funciona com uma mão.
3. **Planejado e consumido são a mesma coisa em estados diferentes.** Nada se perde; estimativa fica marcada.
4. **Uma matemática, no servidor.** O front renderiza; a IA interpreta; o cálculo é determinístico.
5. **A casa compartilha comida, não corpo.** Tabela, receitas e compras são de todos; diário, peso e fotos são de cada um.
