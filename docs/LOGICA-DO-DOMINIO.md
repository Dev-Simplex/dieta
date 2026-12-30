# Lógica do domínio — Dieta

> **v0 · 2026-09-07.** Regras do app escritas para humanos e agentes (Hermes, Claude, Codex).
> O código é a implementação; este arquivo é a explicação. Quando divergirem, o teste de paridade
> (`api/tests/`) e o motor (`api/app/motor/`) mandam, e este arquivo está com defeito.
> Produto: `PRODUCT.md`. Como rodar e contribuir: `README.md` e `CONTRIBUTING.md`.

## 1. A pergunta que o app responde

> "O que eu como agora, quanto ainda cabe hoje, e está funcionando?"

Três laços: **planejar** (meta, dias-modelo, semana-padrão), **executar** (diário com planejado × consumido e
saldo do dia), **medir** (peso com tendência, medidas, fotos, treino, aderência).

## 2. Vocabulário

| Termo | O que é | Tabela |
|---|---|---|
| Pessoa | Quem tem diário, metas, treino e corpo. Nunca compartilhado por padrão | `users`, `profiles` |
| Casa | Família: tabela de alimentos, receitas e lista de compras em comum | `families`, `family_members` |
| Período de meta | Parâmetros da meta vigentes entre duas datas. Trocar a meta cria um período novo; os dias antigos guardam a meta antiga | `goal_periods` |
| Faixa de refeição | Café da manhã, pré-treino, almoço, lanche, jantar, ceia. Cada pessoa tem as suas | `meal_slots` |
| Alimento | Nutrientes **por 100 g**. Três camadas: base (TACO, só leitura), casa, pessoal. A mesma busca vê as três | `foods` |
| Porção caseira | Rótulo de conversão: "1 unid. média" = 60 g. Só existe se tiver gramas | `food_portions` |
| Receita | Lista de alimentos (ou receitas) com gramas e rendimento; expõe nutrientes por 100 g do prato pronto | `recipes`, `recipe_items` |
| Grupo de substituição | Conjunto de alimentos trocáveis entre si, com um macro de referência (carbo, proteína ou gordura) | `food_groups` |
| Dia-modelo | Um dia planejado por refeição ("Dia A", "Treino", "Domingo") | `plan_days`, `plan_items` |
| Semana-padrão | Qual dia-modelo vale em cada dia da semana | `week_assignments` |
| Dia do diário | Um dia real de uma pessoa, com a meta congelada naquele dia | `diary_days` |
| Entrada | Uma linha do diário: alimento ou receita, faixa, gramas planejadas e/ou consumidas, estado | `diary_entries` |
| Tendência de peso | Média móvel exponencial das pesagens. Só leitura; não altera meta | `weight_logs` + motor |

## 3. Regras do cálculo (motor)

Toda conta acontece em `api/app/motor/`, em Python, com `Decimal`, a partir do que está no banco.
O front só renderiza. O Hermes só interpreta. Arredondar só na exibição.

### 3.1 Nutrientes de uma entrada

`nutriente = valor por 100 g × gramas ÷ 100`. O **kcal vem da tabela**, não é derivado dos macros
(mesma regra da planilha; por isso Banha dá 902 kcal, não 900). Receita: soma dos itens, dividida
pelo rendimento (`yield_g`; se vazio, soma das gramas dos itens), recursiva para receita dentro de receita.
Receita cíclica é erro.

Nutriente **sem dado na fonte** (fibra e sódio podem faltar) fica `None` e o nome entra em `missing`.
Um total nunca vira zero em silêncio: a tela mostra "fibra: ≥ X (faltando em N itens)".

### 3.2 Meta diária

```
bmr      = fórmula(sexo, peso do período, altura, idade na data)   -- Mifflin (padrão), Harris revisada ou Katch (exige % gordura)
tdee     = bmr × fator de atividade fixo
calculada = tdee × (1 + ajuste %) + ajuste kcal
meta     = target_kcal_override, se houver; senão calculada
```

**A pessoa define; o app calcula e mostra.** A tela sempre exibe `calculada` ao lado da `meta`, mesmo
quando há override. Nada adaptativo: peso-tendência não mexe na meta (decisão de 07/09/2026).

Macros: por **percentual** (`carb = meta × % ÷ 4`, `proteína ÷ 4`, `gordura ÷ 9`) ou por **g/kg**
(proteína e gordura em g/kg do peso do período; carboidrato fica com o resto, nunca negativo).
Fibra e água são metas auxiliares. Distribuição por faixa é opcional.

### 3.3 Saldo do dia

```
consumido       = Σ entradas com estado comido / ajustado / extra (gramas consumidas)
previsto        = Σ entradas planejadas ainda pendentes (gramas planejadas)
restante        = meta − consumido − previsto
sobra_se_pular  = meta − consumido
```

Por kcal e por macro. Sinal por nutriente: `ok` (dentro de ±2 % da meta), `under` (falta), `over` (estourou).
"Cabe?" usa `sobra_se_pular − o que quer comer`: cabe se nenhum dos quatro fica negativo.

### 3.4 Estados de uma entrada

| Estado | Como nasce | Gramas |
|---|---|---|
| `planned` | Abrir o dia aplica o dia-modelo | planejadas |
| `eaten_as_planned` | "Comi ✓" | consumidas = planejadas |
| `adjusted` | "Ajustar" com outra quantidade | planejadas e consumidas |
| `skipped` | "Pular" | só planejadas |
| `extra` | "Comi fora do plano" | só consumidas |

Foto sem quantidade → `estimated = true` até a pessoa confirmar. O dia não fecha com estimativa sem aviso.
Aderência = entradas de origem planejada que foram comidas ou ajustadas ÷ total de origem planejada.

### 3.5 Substituição

`gramas do candidato = gramas × (macro de referência do item ÷ macro de referência do candidato)`.
Devolve o delta em kcal e nos outros macros. Mesmo grupo → troca direta. Fora do grupo → mostra a
diferença e a pessoa decide. Candidato sem o macro de referência é recusado. Regra determinística, não IA.

### 3.6 Corpo

- Tendência: EMA com α = 0,1, iniciada na primeira pesagem. Variação semanal = última − mais recente até 7 dias antes.
- % de gordura (Marinha dos EUA, cm): homem usa **abdômen** (umbigo) e pescoço; mulher usa cintura, quadril e pescoço. Uma casa decimal.

### 3.7 Treino

- Copiloto: leitura determinística do treino de hoje, da semana, do mês e do ano até a data civil da pessoa.
  Semana começa na segunda. Cada período compara só o mesmo trecho decorrido do período anterior; 31/3 compara
  até 28 ou 29/2 e 29/2 compara até 28/2 do ano anterior. Hoje conta assim que há série feita, sessão concluída
  ou presença manual. Datas distintas contam como um treino; séries feitas sem aquecimento somam volume.
- O dia compara cada exercício com sua última data anterior: supera se a maior carga ou o volume sobe; fica abaixo
  apenas se ambos caem e nenhum exercício supera. Primeira execução não compara. Sessão aberta tem prioridade na
  mensagem; a prioridade é `in_progress`, `improved`, `below`, `done`, `away`, `planned`,
  `missed_yesterday`, `rest` e `empty`.
  Descanso não é falta.
  A comida aparece apenas como dias com item consumido; peso, medidas e metas não entram nas mensagens.
- O Copiloto usa `away` só após algum treino anterior, sem treino hoje nem sessão aberta: última presença há pelo
  menos sete dias, ou nos 14 dias anteriores houve duas ou mais faltas planejadas, em número maior que os dias
  planejados cumpridos e a última presença foi há pelo menos três dias. Descanso remarcado não é falta. `away`
  vem depois de treino feito e antes de plano de hoje.
- Cada situação tem pares fixos de contexto e frase histórica: `message.text` descreve o que o app viu, e `quote`
  traz a frase do mesmo par. A data civil escolhe o par de forma determinística. Dia planejado após falta de ontem
  mantém `planned` e seus títulos, mas usa o par de `missed_yesterday`. Toda frase nova exige autor e fonte conferida.

- Calendário de presença: a pessoa escolhe os dias da semana em que pretende treinar. O primeiro plano vale hoje;
  alterações seguintes começam amanhã, sem reescrever as datas passadas. Uma exceção pontual pode incluir ou tirar
  do plano o dia atual ou futuro.
- Uma sessão concluída, uma série feita ou uma presença manual vira **foi** na hora, inclusive hoje no fuso da pessoa.
  A presença manual não cria séries, volume nem recordes; desfazê-la não apaga a atividade. Dia planejado que
  terminou sem atividade ou presença vira **faltou** só no dia seguinte; descanso não é falta, e hoje planejado
  sem treino continua **pendente**.
- Frequência da semana, do mês e do ano conta datas distintas com presença até hoje. A aderência compara dias
  planejados já encerrados e também hoje, só quando hoje foi cumprido, com os cumpridos. Treinos repetidos na mesma
  data contam como uma ida.
  O calendário usa a data civil no fuso da pessoa, ajustável em Ajustes → Conta pelo fuso do aparelho.
  O registro rápido pelo agente ("supino 4x8 60", `POST /agent/workout`) também data a sessão no dia da pessoa.
- 1RM estimado (Epley): `carga × (1 + reps ÷ 30)`; com 1 rep é a própria carga.
- **Teto do 1RM:** só há estimativa até 12 repetições (`TETO_REPS_1RM`). Com 13 ou mais, o 1RM sai vazio (`null`) nos dois métodos, na API e no MCP (`one_rm_kg`, `one_rm_brzycki_kg`): a estimativa de muitas repetições não é confiável (100 kg × 36 daria 3.600 kg pelo Brzycki).
- 1RM estimado (Brzycki): `carga × 36 ÷ (37 − reps)`; com 1 rep é a própria carga. Vai junto como dado; o recorde de 1RM usa o Epley.
- Volume = Σ reps × carga das séries feitas, sem aquecimento. O cartão Recordes mostra o maior 1RM estimado (Epley) por exercício e só considera séries com 1RM, isto é, até 12 repetições; exercício que só tem séries acima do teto fica fora da lista.
- Recorde na sessão: uma série bate o recorde de **carga**, de **1RM** (Epley) ou de **volume** (reps × carga da série) quando supera estritamente a melhor marca do exercício nas sessões anteriores, contadas por `(date, created_at)`. Só contam séries feitas, sem aquecimento, com reps > 0 e carga > 0.
  - Série acima do teto de 12 repetições não compete no 1RM e não dá selo de 1RM; os recordes de carga e de volume continuam valendo para ela. Sem marca anterior de 1RM válida do exercício (só séries acima do teto), também não há selo de 1RM, como na regra de "primeira vez".
  - Na primeira vez no exercício, sem histórico, não há selo.
  - Em cada tipo, só a melhor série da sessão leva o selo; ele migra se uma série seguinte for melhor, e no empate fica com a de menor número de série.
  - O servidor calcula na leitura (nada é gravado) e devolve `records` em cada série da sessão; a tela só mostra o selo. A conta roda só na leitura de uma sessão: na listagem (`GET /training/workouts`) `records` sai `[]` em toda série.
- Calorias do treino **não** entram na meta (o fator de atividade já embute). Só informação.
- Catálogo global: os exercícios do ExerciseDB v1 com nome em português (`db/seeds/README.md`), mais o que a pessoa
  cadastra na camada `user`. Os exercícios comuns de academia (`is_common`) vêm primeiro.
- Desenho do movimento: o exercício do catálogo com par na lista curada (`etl/everkinetic/mapa.csv`, ligada pelo `external_id`) mostra, na lista e no cartão da sessão, dois desenhos da Everkinetic (CC BY-SA 4.0, ver `NOTICE.md`) que se alternam três vezes (~4 s) e param no primeiro, voltando a tocar com o ponteiro ou o foco na linha ou no cartão; o crédito aparece no fim da lista quando algum item tem desenho. O que não tem par, e o da pessoa, não mostra imagem. Os desenhos são servidos pelo app (`web/public/exercicios/`) e não entram no pré-cache do service worker.
- Busca de exercício: cada palavra precisa aparecer no nome (português ou inglês), no grupo ou num músculo, sem
  acento e sem caixa. Ordem: os da pessoa, os comuns, os que têm a busca inteira no nome. Quando o assistente
  registra "supino 4x8 60", vale o exercício da pessoa, depois o comum, depois o de nome mais curto.
- Mapa muscular (cartão "Músculos nos últimos 7 dias", logo depois do calendário): `GET /training/muscle-map` conta
  as **séries feitas** da janela de hoje, no fuso da pessoa, até 6 dias antes (7 datas). Conta toda série feita e sem
  aquecimento, com ou sem carga (não é volume em kg). Cada série vale **1** para o músculo principal e **0,4** para
  cada secundário; numa mesma série, cada região recebe só o maior peso, nunca a soma (dorsal com costas é 1, não
  1,4). O músculo do catálogo vira região do boneco por `REGIAO_POR_MUSCULO` (`api/app/motor/training.py`); o
  exercício da pessoa, sem músculo principal, usa o grupo (`REGIAO_POR_GRUPO`). A série cujo principal não tem região
  (cardio, tornozelo, pé, grupo ambíguo como "pernas") entra em `unmapped_sets`, "séries fora do boneco", e nenhuma
  região é inventada; os secundários dela ainda pintam. Faixas: 0 neutro; menos de 10 "pouco"; 10 a 20 "bom"; mais
  de 20 "muito". O boneco segue `profiles.sex` (sem perfil, o masculino) e nenhuma região é pintada sem série, nem
  por herança do músculo "pai". A conta é do motor; a tela só pinta e lista em texto.
- Descanso entre séries: começa ao marcar a série; o tempo é o `target_rest_s` do exercício na rotina da sessão, 90 s
  sem rotina ou sem alvo, e alvo 0 é sem descanso. +15 s soma ao que falta. O relógio é do app
  (`web/src/lib/descanso.ts`), não do motor.
  Com a tela bloqueada ou o app em segundo plano, o fim do descanso vira uma notificação do sistema ("Descanso
  acabou" / "Próxima série", com vibração), mostrada pelo service worker (`web/src/lib/aviso.ts`). A permissão é
  pedida uma vez, por um botão no painel de descanso ("Avisar com a tela bloqueada"), nunca ao abrir o app. A
  notificação some sozinha quando o descanso fecha ou a pessoa volta ao app, e não aparece se o alarme atrasou 60 s
  ou mais. É melhor esforço, sem push pelo servidor: depende de o navegador manter a página viva com a tela
  bloqueada, e, se o sistema a congelar, o aviso pode chegar só ao desbloquear. Sem suporte (navegador sem
  `Notification`, `npm run dev`, iPhone sem o app instalado) nada muda.

## 4. O que a IA (Hermes) pode e não pode

- **Interpreta** texto, áudio e foto em alimentos, gramas e faixa. O cálculo é do motor.
- **Nunca** altera metas, fator de atividade ou dia-modelo por conta própria. Sugere; a pessoa confirma.
- Foto sem quantidade vira estimativa marcada; pergunta só o dado que falta.
- Escreve só por `/agent/*` com chave própria e escopo (`read`, `write:diary`, `write:body`, `write:workout`)
  e `Idempotency-Key`: a mesma mensagem duas vezes não duplica. Lê pelo papel `hermes` (RLS + views), nunca escreve direto.
- Não fecha o dia com estimativas sem avisar; não impõe compensação punitiva.

## 5. Privacidade e camadas

- Diário, peso, medidas, fotos e treino são **da pessoa**. A casa só vê o diário de quem marcou `share_diary` (padrão: desligado).
- Tabela de alimentos e receitas da casa: todos os membros leem e editam. Camada global: ninguém edita pela API.
- Fotos ficam em volume fora do git e fora de qualquer backup público; o banco guarda só a referência.
- RLS em todas as tabelas; a API entra com `app.user_id`; auditoria por trigger com `app.actor`.

## 6. Achados da planilha (leitura de 07/09/2026)

Registrados para não reinterpretar as metas ao importar (plano, seção 9):

1. **A meta da planilha era a TMB de Harris-Benedict revisada**, sem o fator de atividade que aparecia no
   cabeçalho. Quando a pessoa escolhe o número à mão, ele entra como `target_kcal_override`, com a fórmula ao lado
   mostrando o que ela daria. **Quem define é cada um.**
2. O kcal por refeição vem da coluna kcal da tabela, não de 4/4/9. O motor faz igual (paridade centavo a centavo).
3. `Whey2` tem base de 40 g; normalizado por 100 g é idêntico a `Whey`. O importador normaliza (entra com os mesmos valores; a pessoa arquiva um dos dois se quiser).
4. Estados livres ("Grelhado", "Fresco", "Pó", "Unidade") viram `cooked | raw | powder | dry | other`; o texto original fica em `notes`.
5. A coluna "Porção" ("½ xícara", "~2 unid. médio") não tem gramas: vira nota, não `food_portions`.
6. "Guardar" (rendimento) da aba de compras: frango e patinho 0,667. "Patinho bovino moído 6,000" parece erro de digitação; o importador ignora e avisa.
7. "Peito de frango" (159 / 32 / 2,5) e outros itens vieram da TACO (`Frango, peito, sem pele, grelhado` = 159,19 / 32,03 / 2,48). A camada da casa continua com os valores da planilha; a base TACO fica por baixo.

## 7. Fontes e licenças das sementes

- **TACO 4ª edição** (NEPA/UNICAMP) via [brolesi/taco](https://github.com/brolesi/taco), MIT. CSV em `db/seeds/taco/`. Ver `db/seeds/README.md`.
- **POF/IBGE — medidas caseiras** (mesmo repositório). Ainda não ligada aos alimentos (códigos diferentes).
- TBCA (USP) e Open Food Facts: previstas, não carregadas.
- **MuscleMap** (Melih Colpan), MIT, os desenhos do mapa muscular em `web/src/lib/musclemap/`. Ver `NOTICE.md`.
