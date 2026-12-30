---
name: Dieta
description: O app de comida da casa — cartões claros, um matiz por macro e números que correm.
colors:
  ground: "#f4f5f7"
  card: "#ffffff"
  card-2: "#f8f9fb"
  ink: "#1f2430"
  ink-2: "#5b6472"
  ink-3: "#6b7482"
  quote-surface: "#1f2430"
  quote-ink: "#ffffff"
  quote-ink-2: "#c3cad6"
  quote-mark: "#ff6f63"
  quote-ok: "#4ade80"
  line: "#e8eaee"
  line-strong: "#d8dce3"
  brand: "#f0564b"
  brand-on-card: "#d8392e"
  brand-strong: "#b82d23"
  brand-ink: "#ffffff"
  brand-wash: "#fff1ef"
  brand-surface: "#d8392e"
  brand-surface-ink: "#ffffff"
  carb: "#ec4899"
  carb-text: "#c2185b"
  carb-wash: "#fde7f1"
  protein: "#3b82f6"
  protein-text: "#1d4ed8"
  protein-wash: "#e6eeff"
  fat: "#f59e0b"
  fat-text: "#a45a06"
  fat-wash: "#fdf0d9"
  ok: "#15803d"
  over: "#dc2626"
  over-wash: "#fdeaea"
  ground-dark: "#11141a"
  card-dark: "#1a1e26"
  card-2-dark: "#20242d"
  ink-dark: "#eef1f6"
  ink-2-dark: "#aab2c0"
  ink-3-dark: "#98a1b0"
  quote-surface-dark: "#2a303d"
  quote-ink-dark: "#eef1f6"
  quote-ink-2-dark: "#c3cad6"
  quote-mark-dark: "#ff6f63"
  quote-ok-dark: "#4ade80"
  line-dark: "#2a2f3a"
  line-strong-dark: "#39404d"
  brand-dark: "#ff6f63"
  brand-on-card-dark: "#ff6f63"
  brand-strong-dark: "#ff8b81"
  brand-ink-dark: "#24110f"
  brand-wash-dark: "#33201e"
  brand-surface-dark: "#7e2e27"
  brand-surface-ink-dark: "#ffe7e4"
  carb-dark: "#f472b6"
  carb-text-dark: "#f9a8d4"
  carb-wash-dark: "#3a1f30"
  protein-dark: "#60a5fa"
  protein-text-dark: "#93c5fd"
  protein-wash-dark: "#1b2a44"
  fat-dark: "#fbbf24"
  fat-text-dark: "#fcd34d"
  fat-wash-dark: "#3a2d14"
  ok-dark: "#4ade80"
  over-dark: "#f87171"
  over-wash-dark: "#3b1d1d"
typography:
  display:
    fontFamily: "Nunito, Segoe UI, system-ui, sans-serif"
    fontSize: "42px"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "-0.02em"
    fontFeature: "tnum"
  headline:
    fontFamily: "Nunito, Segoe UI, system-ui, sans-serif"
    fontSize: "26px"
    fontWeight: 800
    lineHeight: 1.15
    letterSpacing: "normal"
  title:
    fontFamily: "Nunito, Segoe UI, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 800
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Nunito, Segoe UI, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 600
    lineHeight: 1.45
    letterSpacing: "normal"
  label:
    fontFamily: "Nunito, Segoe UI, system-ui, sans-serif"
    fontSize: "12.5px"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "normal"
  numeral:
    fontFamily: "Nunito, Segoe UI, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 800
    lineHeight: 1.3
    fontFeature: "tnum"
rounded:
  field: "12px"
  btn-sm: "11px"
  btn: "14px"
  card: "18px"
  menu: "16px"
  sheet: "24px"
  belly: "26px"
  full: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "20px"
  card-pad: "14px 16px"
  column: "560px"
components:
  button-primary:
    backgroundColor: "{colors.brand-on-card}"
    textColor: "{colors.brand-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.btn}"
    padding: "0 16px"
    height: "42px"
  button-primary-hover:
    backgroundColor: "{colors.brand-strong}"
    textColor: "{colors.brand-ink}"
  button-quiet:
    backgroundColor: "{colors.card-2}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.btn}"
    padding: "0 16px"
    height: "42px"
  button-brand-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.brand-on-card}"
    typography: "{typography.label}"
    rounded: "{rounded.btn}"
    padding: "0 16px"
    height: "42px"
  button-danger:
    backgroundColor: "transparent"
    textColor: "{colors.over}"
    typography: "{typography.label}"
    rounded: "{rounded.btn}"
    padding: "0 16px"
    height: "42px"
  button-small:
    backgroundColor: "{colors.card-2}"
    textColor: "{colors.ink}"
    rounded: "{rounded.btn-sm}"
    padding: "0 12px"
    height: "40px"
  card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
    padding: "{spacing.card-pad}"
    width: "{spacing.column}"
  topbar:
    backgroundColor: "{colors.brand-surface}"
    textColor: "{colors.brand-surface-ink}"
    rounded: "0 0 26px 26px"
    padding: "10px 16px 18px"
  topbar-button:
    backgroundColor: "rgba(255, 255, 255, 0.14)"
    textColor: "{colors.brand-surface-ink}"
    rounded: "{rounded.full}"
    size: "42px"
  field:
    backgroundColor: "{colors.card-2}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.field}"
    padding: "11px 13px"
    width: "100%"
  field-focus:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
  pill-brand:
    backgroundColor: "{colors.brand-wash}"
    textColor: "{colors.brand-strong}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    padding: "4px 11px"
  pill-ok:
    backgroundColor: "rgba(21, 128, 61, 0.14)"
    textColor: "{colors.ok}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    padding: "4px 11px"
  pill-over:
    backgroundColor: "{colors.over-wash}"
    textColor: "{colors.over}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    padding: "4px 11px"
  segmented-on:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.full}"
    padding: "11px 6px"
  tab:
    backgroundColor: "transparent"
    textColor: "{colors.ink-3}"
    padding: "9px 0 8px"
  tab-active:
    backgroundColor: "transparent"
    textColor: "{colors.brand-on-card}"
  state-mark-eaten:
    backgroundColor: "{colors.brand}"
    textColor: "{colors.brand-ink}"
    rounded: "{rounded.full}"
    size: "24px"
  state-mark-planned:
    backgroundColor: "transparent"
    textColor: "{colors.ink-3}"
    rounded: "{rounded.full}"
    size: "24px"
  sheet:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "24px 24px 0 0"
    padding: "0 20px"
    width: "560px"
  meter:
    backgroundColor: "{colors.line}"
    rounded: "{rounded.full}"
    height: "6px"
---

# Design System: Dieta

## Overview

**Creative North Star: "A cozinha da casa"**

Este é o app de comida que a casa quer abrir sete vezes por dia — na cozinha, de pé, com uma
mão só. O mundo é claro e sem cerimônia: um cabeçalho coral de barriga arredondada, cartões
brancos de canto generoso flutuando sobre um chão cinza-frio, letra arredondada e números
grandes o bastante para serem lidos de longe, com o telefone na bancada. Nada aqui pede
concentração: cada cartão é uma refeição, cada linha é um alimento, e o toque que importa
— "comi" — está sempre a um dedo de distância.

A cor tem um trabalho e só um: dizer de que macro se trata. Carboidrato é rosa, proteína é
azul, gordura é âmbar, e esses três matizes não servem para mais nada. A caloria, que é o
número principal do app, fica deliberadamente **sem matiz**, em tinta: pintá-la de azul —
como faz o aplicativo de referência — a colocaria em disputa com a proteína toda vez que os
dois aparecessem na mesma linha. O coral é a marca, não um quarto macro: mora no cabeçalho,
no anel da refeição de agora, no ponto da aba ativa e no botão principal.

Este mundo substitui, por decisão de produto em 12/09/2026, uma direção anterior austera e
tipográfica, monocromática, feita de réguas e carimbos. A recusa foi explícita e está
registrada no `PRODUCT.md`: a casa queria uma interface **amigável**. O que se ganhou com a
troca — e o que este documento protege — é familiaridade: controles que qualquer pessoa já
sabe operar sem aprender um vocabulário novo.

**Key Characteristics:**

- Cartões brancos de raio 18 px sobre chão cinza-frio (`#f4f5f7`), com sombra ambiente de duas
  camadas e nenhuma borda.
- Cabeçalho coral de barriga arredondada (raio 26 px embaixo) que o conteúdo morde por
  `margin-top: -14px`.
- Um matiz por macro, sempre acompanhado de letra ou rótulo — a cor nunca codifica sozinha.
- Nunito auto-hospedada em cinco pesos (400–800); a hierarquia é feita por peso, não por
  tamanho.
- Uma só curva de movimento na página inteira, com três durações.
- Barra de cinco abas fixa embaixo, com um encaixe (`#action-slot`) onde cada tela monta a
  sua ação principal.
- Coluna de 560 px em qualquer largura: o app é de celular mesmo no desktop.

### Named Rules

**Copiloto do treino.** O cartão no topo do Treino usa o segmentado Hoje / Semana / Mês / Ano, mensagem em destaque
e três números. A comparação acompanha os números em palavras. Verde com ícone e texto só marca progresso;
dia abaixo do anterior, falta e afastamento usam tinta neutra. Em Hoje, o cartão aparece logo após o resumo do dia,
antes de abrir o dia e das refeições. A superfície escura, sólida e sem borda nem gradiente, é reservada à mensagem
do Copiloto: em Hoje, é o único cartão escuro do tema claro, com `--shadow-lift` e respiro de 20 px por 18 px;
no Treino, é um painel interno sem sombra, raio de 14 px e respiro de 18 px por 16 px, entre o segmentado e os
números, com 16 px de afastamento.
Semana, Mês e Ano mostram título e contexto nesse painel. O contexto descreve a situação da pessoa antes da frase
histórica do mesmo par, exibida só no período Hoje. A frase fica entre aspas curvas, em 23 px/800 (20 px quando
passa de 80 caracteres), com autor e fonte abaixo. A aspa de fechamento coral viva no canto inferior direito é
só gráfica, nunca leva letra e só aparece quando há frase. Em Hoje e no Treino, cada palavra acende uma vez por
data e frase, só por opacidade, com `--slow` e `--ease` e o mesmo registro no aparelho;
`prefers-reduced-motion` mostra a frase acesa sem atraso. Sem emoji; o descanso recebe uma mensagem acolhedora.
O contraste do título, contexto e progresso no cartão é de 15,52:1 / 9,41:1 / 8,91:1 no claro e
11,68:1 / 8,02:1 / 7,59:1 no escuro.

**A regra da lei única de movimento.** Existe uma curva (`--ease: cubic-bezier(0.22, 1, 0.36, 1)`,
expo-out) e três durações: `--fast` (140 ms, resposta ao toque), `--base` (260 ms, mudança de
estado e entrada de folha) e `--slow` (460 ms, barras e medidores). O contador autoral
(`CountUp`, 620 ms) usa a mesma lei escrita em JavaScript — `1 − (1 − t)⁴`. Nenhuma tela
inventa a sua própria curva.

**A regra do que não se anima.** Nada anima `width` nem `height`. O preenchimento do medidor
cresce por `transform: scaleX()` com origem à esquerda; a barra do histograma sobe por
`grid-template-rows`; a listra do previsto aparece por `clip-path`, porque uma listra
escalada deixa de ser aquela listra. Animar geometria derruba o quadro com a lista inteira na
tela — e é justamente aí que o app é usado.

## Colors

Uma marca coral quente sobre neutros cinza-frios, e três matizes de macro que são, juntos, o
único sistema de cor com significado do app.

### Primary

- **Coral vivo** (`brand`): o coral gráfico. Preenchimento do medidor de macro quando não há
  matiz próprio, anel de 2 px do cartão "agora", ponto da aba ativa, listras do previsto no
  histograma, `::selection`, anel de foco, cursor e `accent-color` dos campos. **Nunca carrega
  letra**: no branco ele dá cerca de 3,4:1.
- **Coral de texto** (`brand-on-card`): o mesmo coral, escurecido até 4,6:1 no branco. É o que
  pinta rótulo de botão fantasma da marca, aba ativa e o fundo do botão primário sobre cartão.
- **Coral fundo** (`brand-strong`): o tom mais fundo do trio. Fundo do botão primário sob o
  dedo (`:hover`) e texto sobre o `brand-wash`. Enquanto ele foi igual ao coral de texto, o
  botão principal simplesmente não respondia ao toque.
- **Coral de superfície** (`brand-surface`) e **tinta sobre coral** (`brand-surface-ink`): as
  áreas grandes pintadas de marca — o cabeçalho de todas as telas e a capa da sessão inicial.
- **Lavagem coral** (`brand-wash`): fundo de pastilha da marca, de linha de opção escolhida e
  do estado `:hover` do botão fantasma da marca.

### Secondary

Os três macros. Cada um é um par: a cor **viva**, para barra, ponto e listra; a cor de
**texto**, escurecida até passar no branco; mais uma lavagem para fundos.

- **Rosa de carboidrato** (`carb`, `carb-text`, `carb-wash`).
- **Azul de proteína** (`protein`, `protein-text`, `protein-wash`): o azul também marca o
  ícone de água, que é o único empréstimo consentido do matiz.
- **Âmbar de gordura** (`fat`, `fat-text`, `fat-wash`): o âmbar é o caso que obrigou o
  sistema de pares — âmbar vivo sobre branco não chega perto de passar como texto. O âmbar
  vivo também é o halo de 2 px da marca de estado quando a quantidade é estimada.

### Tertiary

- **Verde de confirmação** (`ok`): pastilha de dia fechado, de "cabe hoje" e da soma dos
  macros em 100 %, aviso de fim do descanso ("Próxima série"), selo de recorde e presença no
  calendário de treinos. Diz "isso está certo ou concluído".
- **Vermelho de passou** (`over`) e **lavagem de passou** (`over-wash`): valor acima da meta,
  barra estourada, mensagem de erro, botão de apagar. É o único vermelho do app e não se usa
  decorativamente.

### Neutral

- **Chão cinza-frio** (`ground`): fundo de `html` e `body`. Nenhum cartão o repete.
- **Cartão** (`card`) e **painel** (`card-2`): a superfície branca e o degrau imediatamente
  abaixo dela — fundo de botão quieto, de campo, de segmentado, de linha expandida.
- **Tinta** (`ink`): corpo, título e todo número de caloria.
- **Tinta 2** (`ink-2`): rótulo de campo, termo de lista de detalhe, texto de apoio.
- **Tinta 3** (`ink-3`): secundário legível (4,6:1 no branco) — grama sob o nome do alimento,
  meta ao lado do consumido, legenda de dia, item previsto e item pulado.
- **Linha** (`line`) e **linha forte** (`line-strong`): divisor de 1 px entre linhas de
  alimento e rodapés; a forte é contorno de campo em repouso, polegar da barra de rolagem,
  pega da folha, meta tracejada do histograma e contorno da marca de estado vazia.

### Dia e noite

O app tem dois temas completos: `prefers-color-scheme` por padrão, com sobreposição manual em
`:root[data-theme="light"|"dark"]` guardada no aparelho (`dieta.theme`). O escuro não é o
claro invertido — três decisões mudam de lógica:

- O coral de superfície **escurece** para `brand-surface-dark`. Mantido o coral do dia, o
  cabeçalho vira uma lanterna às 4h30, que é um horário real de uso.
- O `:hover` **clareia** em vez de escurecer: no escuro, `brand-strong-dark` é mais claro que
  o coral base.
- Coral vivo e coral de texto **se juntam** no mesmo valor (`brand-dark`), porque sobre o
  cartão escuro o coral claro já carrega letra.

A escolha manual também fixa o `color-scheme` dos controles nativos, como data e hora; sem
escolha manual, esses controles seguem o tema do sistema.

### Named Rules

**A regra dos dois corais.** O coral vivo é gráfico; o coral escuro é tipográfico. Antes de
usar coral, pergunte se vai ter letra em cima: se vai, é `brand-on-card`; se não vai, é
`brand`. Teste: um rótulo escrito em coral vivo sobre branco é um defeito, não um estilo.

**A regra do matiz único por macro.** Rosa é carboidrato, azul é proteína, âmbar é gordura,
em toda tela, para sempre. Nenhum desses três matizes pode significar outra coisa, e nenhum
macro pode receber um segundo matiz.

**A regra da caloria sem matiz.** Caloria é tinta (`ink`), ou vermelho quando passou da meta.
Nunca azul, nunca coral, nunca um quarto matiz. O aplicativo de referência pinta caloria de
azul e a faz colidir com proteína na mesma linha; aqui o número maior vence pelo tamanho e
pelo peso, não pela cor.

**A regra da cor acompanhada.** Cor nunca é a única codificação. A linha de alimento escreve
`C`, `P` e `G` antes de cada número; a pastilha de macro escreve o nome inteiro; o rodapé da
refeição escreve "Carboidratos / Proteína / Gordura / Calorias" sob os valores. Quem não
distingue os matizes lê o app inteiro.

## Typography

**Display Font:** Nunito (com Segoe UI, system-ui, sans-serif)
**Body Font:** Nunito — a mesma
**Label/Mono Font:** Nunito com `font-variant-numeric: tabular-nums`, na classe `.num`

**Character:** Nunito é uma humanista de terminais arredondados: amigável sem ser infantil,
legível em 11 px e sólida em 42 px. Auto-hospedada em `/fonts` (400, 500, 600, 700, 800; latin
e latin-ext, `font-display: swap`) porque uma PWA de cozinha precisa da letra certa sem rede
— e porque latin-ext é o que carrega "Pré-treino" e "Almoço" sem cair na fonte do sistema.

### Hierarchy

- **Display** (800, 34–42 px, entrelinha 1, `-0.02em`): os quatro números que a pessoa olha de
  longe — a meta calculada na sessão inicial (42), o contador de gramas (38), a marca "Dieta"
  na entrada (34) e o tempo de descanso no treino (34). Sempre com `.num`.
- **Headline** (800, 26 px, entrelinha 1,15): o título da capa coral da sessão inicial. Uma
  por tela, e só nas telas que têm capa.
- **Title** (800, 15–19 px, `-0.01em`): título do cabeçalho (19), título de folha (18), nome
  da refeição e total do cartão (17), título de seção dentro de cartão (15–16).
- **Body** (600, 13,5–15 px, entrelinha 1,45): corpo padrão. Nome de alimento sobe a 700; o
  peso 600 é o mínimo do app, porque 400 em cartão claro fica frágil no celular.
- **Label** (700, 11–13 px): rótulo de campo (13), nome de macro e pastilha (12,5), legenda de
  dia no histograma (11,5), rótulo de rodapé de refeição (11), rótulo de aba (10,5).

### Named Rules

**A regra do peso, não do tamanho.** A escala inteira do app vive entre 10,5 px e 19 px; só
quatro números escapam para cima. A hierarquia é feita por peso (800 para o que conta, 700 para
rótulo, 600 para corpo) e por cor (tinta, tinta 2, tinta 3). Uma tela nova que precise de um
título maior está, quase sempre, precisando de um cartão a mais.

**A regra do número tabular.** Todo número que muda leva `.num`. Sem `tnum`, o valor treme
lateralmente enquanto o contador corre, e o movimento autoral do app vira defeito.

**A regra do secundário tingido.** Texto secundário sobre superfície colorida não é cinza: o
subtítulo do cabeçalho é `color-mix` do próprio branco com o coral de fundo. Cinza sobre
coral lê como texto desabilitado.

## Layout

Uma coluna centrada de **560 px**, com 16 px de respiro lateral, em qualquer largura de tela —
telefone, tablet ou monitor. O app não ganha colunas no desktop; ganha margem.

A pilha vertical é sempre a mesma: cabeçalho coral de largura total → `main` com
`margin-top: -14px` (o conteúdo morde a barriga arredondada do cabeçalho, e é essa mordida que
costura as duas peças) → cartões empilhados com 16 px entre eles (`mt-4`) → 144 px de respiro
no fim (`pb-36`), porque a barra de abas e o encaixe de ação flutuam por cima.

O ritmo interno é curto e repetido: 4, 8, 12, 16 e 20 px. Cartão tem `14px 16px` de forro;
folha tem 20 px laterais; grades internas usam 8 ou 12 px de vão. Divisor de 1 px em `line`
separa linhas de alimento e rodapés — o app não usa borda em volta de nada.

Há um único ponto de quebra real, em **640 px**: acima dele a barra de abas deixa de ser uma
faixa de ponta a ponta e vira uma peça de 592 px, centrada, com canto superior arredondado e
sombra para cima. A folha ganha o seu em **720 px**, onde deixa de nascer no rodapé e passa a
flutuar centrada, 24 px acima da base, com os quatro cantos redondos.

Áreas seguras do aparelho entram por `env(safe-area-inset-top)` no cabeçalho e
`env(safe-area-inset-bottom)` na barra de abas e na folha.

### Named Rules

**A regra da coluna de 560.** Toda tela nova abre com
`<main className="mx-auto px-4 pb-36" style={{ maxWidth: 560, marginTop: -14 }}>` sob um
`ScreenHeader`. Nenhuma tela inventa a sua própria largura, o seu próprio topo ou a sua
própria distância do rodapé.

**A regra do polegar.** Nada abaixo de 40 px de altura tocável; o padrão é 42 px, o botão
principal de tela é 48 px e os controles de um toque (marca de estado, contador de gramas) têm
44 e 52 px. O app é usado em pé, com uma mão, na academia.

**A regra do encaixe único.** A ação principal de uma tela não flutua sozinha sobre o
conteúdo: ela é montada por portal dentro de `#action-slot`, logo acima da barra de abas, onde
acompanha a mesma coluna e o mesmo recuo seguro. Uma tela, uma ação nesse encaixe.

A exceção é a sessão de treino aberta: o painel de descanso divide o encaixe com "Terminar
treino". Ele aparece ao marcar uma série com descanso e fica enquanto conta e durante o aviso
de fim. Não é uma segunda ação, mostra o estado da sessão; fica acima de "Terminar treino",
que continua como a ação principal.

## Elevation & Depth

O app é de superfícies flutuantes, não de contornos. Não existe borda em volta de cartão: o
que separa o cartão do chão é uma **sombra ambiente de duas camadas** — um contato curto de 1
a 2 px e um halo largo, muito difuso, deslocado para baixo e com raio negativo. É sombra de
luz de ambiente, não de fonte pontual; nenhuma sombra do app tem deslocamento duro ou
contorno visível. No escuro as mesmas três sombras ficam mais opacas, porque halo claro sobre
fundo escuro desaparece.

A profundidade tem três degraus e nenhum a mais: chão (`ground`) → cartão (`card`) → painel
dentro do cartão (`card-2`, plano, sem sombra própria).

### Shadow Vocabulary

- **Cartão** (`--shadow-card`): a sombra padrão de qualquer cartão e do cabeçalho coral.
- **Levante** (`--shadow-lift`): mais funda e mais larga; usada no cartão da refeição de agora,
  no cartão escuro do Copiloto em Hoje e no menu da pessoa, que abre por cima do conteúdo sem ser folha.
- **Folha** (`--shadow-sheet`): deslocada para **cima**, porque a folha vem de baixo e a luz
  precisa vir de onde ela não está.
- **Botão primário**: `0 6px 16px -8px var(--brand)`, um halo coral curto sob o botão. É a
  única sombra colorida do app.

### Named Rules

**A regra do anel, não do fundo.** O cartão da refeição de agora é marcado por um anel de 2 px
em coral vivo (`box-shadow: 0 0 0 2px var(--brand)`) somado ao levante — nunca por fundo
colorido. Pintar o cartão de coral custaria a legibilidade de tudo que está dentro dele e
gastaria a marca numa área grande.

**A regra da sombra ambiente.** Toda sombra nova nasce das três do sistema. Sombra de
deslocamento duro, contorno escuro ou sombra colorida (fora do halo do botão primário) não
pertencem a este mundo.

## Shapes

Tudo é arredondado, em cinco degraus que dizem o tamanho da peça: campo 12 px, botão pequeno
11 px, botão 14 px, cartão e painel 18 px, folha 24 px, barriga do cabeçalho 26 px. Quanto
maior a superfície, mais fundo o canto — a escala de raio é uma escala de peso.

O que é escolha ou estado é **cápsula** (`999px`): pastilha, botão de pílula, segmentado,
marca de estado, medidor, régua de macro, pega da folha, botão redondo do cabeçalho e do
contador de gramas. A silhueta em cápsula é o sinal de "isto se toca ou isto mede".

Traço só existe onde a superfície precisa se anunciar: contorno de 1,5 px em `line` no campo em
repouso (sem ele o campo lê como bloco cinza inerte), 1,5 px em `line-strong` nos botões
redondos do contador, 2 px na marca de estado vazia, tracejado de 2 px na meta do histograma e
na marca de quantidade estimada. Divisores são 1 px.

Ícones são desenho próprio, em SVG, `viewBox="0 0 24 24"`, traço 2 px, `stroke-linecap` e
`stroke-linejoin` redondos, 22 px por padrão (15–20 px dentro de botões e pastilhas). Sem
biblioteca, sem fonte de ícone, sem emoji.

### Named Rules

**A regra do raio proporcional.** O raio acompanha a área: nunca aplique 18 px a um botão nem
12 px a um cartão. Peça nova escolhe o degrau mais próximo do seu tamanho, não um valor novo.

**A regra da cápsula que se toca.** Se a forma é cápsula, ela é escolha, estado ou medida. Um
bloco de texto em cápsula promete interação que não existe.

## Components

### Buttons

- **Shape:** canto suave de 14 px (`--radius-btn`); 11 px na variante pequena; cápsula na
  variante `btn-pill`.
- **Primary:** fundo coral de texto (`brand-on-card`), letra branca, peso 700, altura mínima
  42 px (48 px quando é a ação principal da tela, 50 px no rodapé de folha), forro lateral de
  16 px, halo coral curto embaixo.
- **Hover / Focus:** o primário escurece para `brand-strong` (no escuro, clareia) em 140 ms;
  qualquer botão encolhe para `scale(0.97)` enquanto pressionado; o foco visível é um anel
  externo de 3 px em coral vivo com 2 px de folga.
- **Quiet (`btn`):** fundo `card-2`, letra tinta — o botão padrão do app, usado para "Ajustar",
  "Fechar o dia", "+250 ml".
- **Brand ghost (`btn-brand-ghost`):** sem fundo, letra coral de texto em 800, lavagem coral no
  hover. É o convite dentro do cartão ("Adicionar alimentos", "Detalhes").
- **Ghost (`btn-ghost`):** sem fundo, letra tinta 2. Ações de saída e de desfazer.
- **Danger (`btn-danger`):** sem fundo, letra vermelha, lavagem vermelha no hover. Só para
  apagar e sair.
- **Disabled:** opacidade 0,45 e cursor bloqueado; sem mudança de cor.

### Chips

Pastilha em cápsula, 4×11 px de forro, 12,5 px em peso 700, com quatro leituras: neutra
(`card-2` + tinta 2), da marca (`brand-wash` + coral fundo, usada em "agora" e em "cabe X
kcal"), de confirmação (`ok` a 14 % + verde, usada em "dia fechado", "cabe hoje", na soma dos
macros em 100 % e no selo de recorde) e de excesso (`over-wash` + vermelho). O verde também
marca o fim do descanso ("Próxima série") e a presença no calendário de treinos: "isso está
certo ou concluído".
Botões de escolha rápida — porção, grupo, dia do plano, fator de atividade — usam
`btn-sm btn-pill` e viram `btn-primary` quando escolhidos.

### Cards / Containers

- **Corner Style:** 18 px, com `overflow: hidden` — o conteúdo se recorta no canto.
- **Background:** branco (`card`); painéis internos em `card-2`, sempre com o mesmo raio ou
  menor.
- **Shadow Strategy:** sombra de cartão; levante apenas no cartão "agora" (ver Elevation).
- **Border:** nenhuma. Divisores internos de 1 px em `line`.
- **Internal Padding:** `14px 16px` (`.card-pad`); listas de linhas usam 16 px laterais e
  respiro próprio por linha.

### Inputs / Fields

- **Style:** fundo `card-2`, contorno de 1,5 px em `line`, raio 12 px, forro `11px 13px`, peso
  600 herdando a fonte do app. O contorno em repouso existe porque, sem ele, o campo passa por
  bloco cinza decorativo.
- **Focus:** o contorno vira coral vivo e o fundo sobe para branco, em 140 ms. O anel de foco
  do navegador continua valendo para navegação por teclado.
- **Autofill:** o azul-claro do navegador é substituído por uma sombra interna de 100 px na cor
  da superfície, com a tinta e o cursor do app preservados — o caso comum é a senha salva na
  tela de entrada.
- **Numérico:** todo campo de quantidade é `CampoNumero`, um `type="text"` com
  `inputMode="decimal"` que aceita vírgula. Com `type="number"`, o teclado pt-BR entrega "12,"
  e o navegador devolve string vazia: o campo zerava no meio da digitação.
- **Busca:** o campo de busca ganha lupa a 13 px da esquerda e um botão de limpar à direita
  quando há texto, ambos em tinta 3; a consulta espera 180 ms depois da última tecla.

### Navigation

- **Barra de abas:** fixa no rodapé, cinco seções (Hoje, Plano, Alimentos, Treino, Corpo), fundo
  `card` a 96 % com desfoque de 14 px e um fio de 1 px em cima. Cada aba é ícone de 22 px,
  rótulo de 10,5 px em 700 e um ponto de 5 px embaixo; a ativa passa a coral de texto e acende
  o ponto em coral vivo, com transição de 260 ms. A barra carrega, acima dos ícones, o encaixe
  `#action-slot`.
- **Desktop (≥ 640 px):** a barra vira uma peça de 592 px centrada, com canto superior de 20 px
  e sombra para cima.
- **Cabeçalho de tela (`ScreenHeader`):** faixa coral de barriga arredondada, comum a todas as
  telas. Título em 19/800, subtítulo tingido do próprio fundo, setas de dia opcionais e o menu
  da pessoa à direita, todos em botões redondos de 42 px preenchidos com 14 % de branco.
- **Menu da pessoa:** abre ancorado à direita do cabeçalho, cartão de 232 px com raio 16 px e
  levante; traz nome, e-mail, o segmentado de tema (Sistema / Claro / Escuro), atalho para
  Ajustes e a saída em dois passos ("Sair" → "Confirmar saída").

### Segmented selector

Trilho em cápsula com fundo `card-2` e 3 px de forro; a opção escolhida vira um cartão branco
com sombra curta de 1 px. Usa `aria-pressed`, não `radio`. É o controle de "uma entre poucas"
em todo o app — faixa de refeição, sexo, camada de alimento, modo de meta, tema — e o
`SlotPicker` é ele com os nomes longos encurtados ("Café da Manhã" → "Café").

### Sheet

A folha é o único modal do app e sobe do rodapé: raio 24 px em cima, pega de 40×4 px, altura
máxima de 92 dvh, sombra deslocada para cima, entrada de 260 ms subindo 28 px a partir de 40 %
de opacidade. O cabeçalho traz título em 18/800, subtítulo em tinta 3 e um botão redondo de
fechar; o rodapé, quando existe, é separado por um fio e carrega até duas ações.

`aria-modal` aqui é promessa cumprida: a folha é montada por portal **fora do `#root`**, o app
recebe `inert`, o corpo trava a rolagem, o foco entra na folha e volta a entrar a cada troca de
passo, o Tab circula dentro dela, Esc e o toque no fundo fecham, e ao fechar o foco volta para
quem abriu. Uma folha por vez; folha não abre folha.

### Medidores de macro (MacroMeters)

A peça de abertura do dia e o resumo mais denso do app: três colunas iguais, cada uma com nome
do macro na cor de texto do macro, valor consumido correndo sobre a meta em tinta 3, e uma
pista de 6 px em cápsula. Embaixo das três, uma quarta pista, mais larga, com o total de
calorias em tinta — sem matiz, por decisão.

Dentro da pista há duas camadas: o **consumido**, uma barra que ocupa a pista inteira e cresce
por `scaleX` com origem à esquerda (vira vermelho quando passa da meta); e o **previsto**,
listras a 45° na cor do macro a 55 % de opacidade, reveladas por `clip-path` exatamente na
faixa que lhes cabe, logo depois do consumido.

### Marca de estado (StateMark)

O controle de um toque que o produto promete. Um disco de 24 px dentro de uma área tocável de
44 px, com quatro leituras e um único significado — já entrou na conta ou não:

- **Comido:** preenchido de coral vivo com um visto branco.
- **Previsto:** vazio, contorno sólido de 2 px em `line-strong`.
- **Estimado:** o mesmo, com contorno **tracejado**; quando já foi comido, ganha um halo âmbar
  de 2 px separado por um anel da cor do cartão.
- **Pulado:** vazio com um traço.

Tocar percorre o ciclo: previsto → comido → desfaz. Dentro do botão a marca cala
(`aria-hidden`), porque quem fala é o rótulo do botão ("Batata Doce: previsto. Marcar como
comido."); fora de botão ela vira `role="img"` e se anuncia.

### Cartão de refeição

O cartão de conteúdo mais repetido do app. Nome da refeição em 17/800 com a pastilha "agora"
quando for a vez dela; à direita, o que já entrou, correndo, seguido de "de N" em tinta 3 —
sem esse fundo, um cartão cheio de previsto aparece como um zero solitário. Sob o título, a
**régua de macro**: uma barra de 4 px em cápsula dividida em três segmentos proporcionais nas
cores vivas dos macros. Depois, as linhas de alimento; depois, o rodapé de quatro totais
(três macros nas cores de texto, calorias em tinta) com os nomes escritos embaixo; por fim, as
ações — "Comi tudo" só aparece quando há mais de um previsto na refeição de agora, porque com
um previsto só a marca de 44 px já faz exatamente isso.

### Linha de alimento (`.food-row`)

Grade de duas colunas separada por um fio de 1 px, sem fio na primeira. À esquerda, nome em
15/700 e, embaixo, a procedência em 12,5/600 tinta 3 ("50 g · plano 60 · fora do plano ·
estimado"). À direita, a caloria em 16/800 e, sob ela, os três macros escritos como
`C 9,2  P 0,3  G 0,1`, cada um na cor de texto do seu macro. Previsto rebaixa nome e caloria
para tinta 3; pulado risca o nome. Tocar a linha expande os ajustes com fundo `card-2` e raio
12 px, sem sair do cartão.

### Histograma dos sete dias

Sete colunas, uma por dia, 92 px de altura. A barra é arredondada em 8 px e sobe por
`grid-template-rows` (três faixas: vazio, previsto, consumido) — o previsto de hoje aparece
como listras a 45° em coral, atrás do que já foi comido. A meta do dia é uma linha **tracejada**
de 2 px em `line-strong` atravessando a coluna; a barra fica coral no dia de hoje, tinta 2 nos
dias anteriores, vermelha quando passou da meta e `line` no dia que nem foi aberto. Dia aberto
sem nada registrado ainda desenha um piso de 4 px, para não sumir. Embaixo, dia da semana e
total, com o de hoje em coral.

### Séries na sessão ao vivo

Cada exercício mostra séries concluídas em texto e na barra `.meter`: o preenchimento cresce por
`scaleX()` e fica verde com ícone e “Exercício concluído” ao terminar. A primeira série pendente
tem “Concluir série N” na largura do cartão, abaixo dos campos; as demais mantêm o círculo de
44 px. Com todas feitas, “Fazer série N” ocupa a largura do cartão e cria a próxima série com
repetições e carga da última. O primeiro “Concluir série N” da sessão é primário; se houver
pendência em outros cartões, esses botões usam `brand-wash` e texto `brand-on-card`.
Com a sessão vazia, “Adicionar exercício” é primário e “Terminar treino” fica quieto; depois
de incluir uma série, o botão passa a “Outro exercício” no estilo quieto. “Terminar treino”
segue quieto enquanto houver série pendente e volta a primário ao concluir todas. Os botões
de concluir e fazer série têm 48 px; o movimento segue `prefers-reduced-motion`.
Com a última série ainda pendente, o rodapé oferece “Remover série N” ao lado de “+ série”;
se ela for a única, o texto é “Remover exercício”. Uma série feita precisa ser desmarcada no
círculo antes de ser removida, e toque duplo no círculo não apaga nada. Os dois botões do
rodapé têm a mesma largura, 44 px e fundo `card-2`; “Remover” usa cor de perigo.

### Calendário de treinos

Na tela Treino, depois das rotinas, um cartão mostra três contagens de idas (semana, mês, ano)
e o mês em grade de segunda a domingo. Cada data é um botão de pelo menos 44 px de largura:
visto em `--ok` para presença, X em `--over` para falta, círculo contornado para dia planejado
e vazio para descanso. Cor nunca é a única pista; o nome do estado entra no rótulo acessível
e no detalhe da data. Um anel coral indica hoje; o contorno de foco continua visível.

O detalhe do dia abre dentro do mesmo cartão, sem folha sobre folha. Dois botões grandes, "Fui"
em verde e "Não fui" em vermelho, explicam que o ✓ aparece na hora ao treinar e o × só no dia seguinte
se o treino planejado não aconteceu; a legenda pequena explica planejado e descanso. O estado da data selecionada
mostra ícone e texto, e ajustes pontuais avisam que não alteram a semana. O detalhe permite
corrigir presença de dia passado, ajustar um dia futuro do plano e voltar ao plano semanal.
Os dias habituais
aparecem em sete botões de seleção no próprio cartão. A primeira ação da tela continua sendo
começar o treino, por isso o calendário vem depois das rotinas.
Quando o fuso da conta difere do aparelho, o cartão aponta para o ajuste de fuso em Conta.

### Contador de gramas (GramsStepper)

Dois botões redondos de 52 px, brancos com contorno de 1,5 px — brancos, e não `card-2`, porque
o painel em volta já é `card-2` e eles sumiriam — com o número em 38/800 entre os dois, editável
como campo sem moldura, e a palavra "gramas" embaixo em 12,5/700. O passo é 10 g abaixo de
100 g e 25 g a partir dali.

### Contador que corre (CountUp)

O momento autoral do app. Todo número que muda por causa de um toque — caloria do dia, macro
consumido, total da refeição, quanto ainda cabe — não troca de valor: corre até ele em 620 ms
com a mesma curva expo-out da página. Respeita `prefers-reduced-motion` saltando direto para o
valor final, e nunca anima na primeira pintura.

### Skeleton

Retângulo de raio 12 px com um brilho que atravessa em 1,3 s, em gradiente de `card-2` →
`line` → `card-2`. Usado no lugar exato e na altura exata da peça que está chegando (52, 110,
46, 118 px), nunca como uma tela cinza genérica.

## Do's and Don'ts

### Do:

- **Do** abrir toda tela nova com `ScreenHeader` + `<main>` de 560 px, `px-4`, `pb-36` e
  `marginTop: -14`. A mordida no cabeçalho é o que costura as duas peças.
- **Do** usar o par certo de cada macro: a cor viva (`--carb`, `--protein`, `--fat`) em barra,
  ponto e listra; a cor de texto (`--carb-text`, `--protein-text`, `--fat-text`) em qualquer
  letra ou número.
- **Do** escrever a inicial ou o nome do macro junto do número. A cor é reforço, nunca o
  código.
- **Do** deixar caloria em tinta — e só em vermelho quando passar da meta.
- **Do** dizer "previsto" sempre com listras a 45° na cor do macro, reveladas por `clip-path`,
  no medidor e no histograma.
- **Do** crescer barras por `transform: scaleX()` ou `grid-template-rows`, com `--slow`.
- **Do** dar 44 px de área tocável ao controle de um toque e nunca menos de 40 px a qualquer
  botão.
- **Do** montar a ação principal da tela por portal em `#action-slot`.
- **Do** usar `CampoNumero` em toda quantidade; a vírgula do teclado pt-BR é entrada válida.
- **Do** marcar todo número com `.num`.
- **Do** cumprir o contrato da folha: portal fora do `#root`, `inert` no app, corpo travado,
  Tab em ciclo, Esc fecha, foco devolvido.
- **Do** usar os ícones de `lib/icons.tsx` e, se faltar um, desenhá-lo no mesmo traço: 24 de
  caixa, 2 de traço, pontas redondas.
- **Do** conferir cada cor nova nos dois temas — principalmente qualquer superfície grande de
  marca, que no escuro precisa escurecer.

### Don't:

- **Don't** escrever texto em `--brand` sobre branco: são cerca de 3,4:1. Texto coral é
  `--brand-on-card`.
- **Don't** pintar caloria de azul, de coral ou de qualquer matiz de macro — azul é proteína e
  os dois colidem na mesma linha.
- **Don't** reatribuir os matizes dos macros nem dar um segundo matiz a um deles.
- **Don't** animar `width` ou `height`, e não escalar a listra do previsto: listra esticada é
  outra listra.
- **Don't** usar transparência ou cinza para dizer "previsto" — o sol da academia apaga os
  dois.
- **Don't** marcar a refeição de agora com fundo colorido; é anel de 2 px em coral vivo mais
  levante.
- **Don't** criar uma segunda curva de movimento ou uma duração fora de `--fast`, `--base`,
  `--slow`.
- **Don't** usar `type="number"` em quantidade: o campo zera no meio da digitação em pt-BR.
- **Don't** abrir folha sobre folha, nem usar a folha para o que cabe dentro do cartão.
- **Don't** pôr borda em volta de cartão, nem sombra de deslocamento duro, nem sombra colorida
  fora do halo do botão primário.
- **Don't** trazer fonte de ícone, emoji ou biblioteca de ícones: o conjunto é próprio.
- **Don't** abrir tela com kicker, olho ou etiqueta em versalete acima do título — este mundo
  não tem essa peça; o que existe é título e subtítulo.
- **Don't** reabrir a direção anterior, austera e tipográfica, descartada em
  12/09/2026, nem reciclar o seu vocabulário visual. A mudança é compromisso de produto,
  registrado no `PRODUCT.md`.
