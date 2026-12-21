# Avisos de terceiros

## ExerciseDB v1 — catálogo de exercícios

`db/seeds/exercisedb/exercicios.csv` deriva do conjunto de dados
[hasaneyldrm/exercises-dataset](https://github.com/hasaneyldrm/exercises-dataset), commit
`7455efae41b330c265e7cd4b78dfa848e7ce5ebd`. Usamos só os dados (nome, parte do corpo, músculos e
equipamento), que estão sob a licença MIT abaixo. Os nomes em português e a coluna `comum` são do Dieta.

As imagens e animações daquele repositório **não** fazem parte do Dieta: são da Gym visual
(https://gymvisual.com/), com licença própria, e não estão cobertas pela licença MIT.

```text
MIT License

Copyright (c) 2026 Hasan Emir Yıldırım

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation and data files (the "Software"),
to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or
sell copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Everkinetic — desenhos do movimento dos exercícios

Os desenhos de `web/public/exercicios/` vêm do projeto
[everkinetic/data](https://github.com/everkinetic/data) (commit `446bb9a3d0c3beb6b84f7c9d77dfc8af707a2ab6`),
baseado no [everkinetic.com](https://everkinetic.com), de **Greg Priday**. Estão sob a licença
[Creative Commons Atribuição-CompartilhaIgual 4.0 Internacional (CC BY-SA 4.0)](https://creativecommons.org/licenses/by-sa/4.0/legalcode),
cujo texto está em https://github.com/everkinetic/data/blob/446bb9a3d0c3beb6b84f7c9d77dfc8af707a2ab6/LICENSE.md.

**O que mudamos:** de cada desenho (`<id>-relaxation.svg` e `<id>-tension.svg`) o `etl/build_everkinetic.py` tira o
fundo branco e deixa só o traço, em preto, para o app pintá-lo com a cor do tema. Cada exercício do catálogo é ligado
a um desenho pela lista feita à mão em `etl/everkinetic/mapa.csv`. Doze desenhos (os de `etl/everkinetic/tracados/`) não têm SVG no commit: foram traçados com o
potrace (ferramenta externa; nenhum código dele está no repositório) a partir das imagens `src/images-web/*.png` do mesmo commit. Os arquivos resultantes seguem a CC BY-SA 4.0.

**O código do Dieta continua sob a licença MIT** (`LICENSE`). A CC BY-SA 4.0 vale só para os desenhos e para os
arquivos derivados deles, não para o restante do repositório.

## MuscleMap — desenhos do mapa muscular

Os contornos do corpo e dos músculos do cartão "Músculos nos últimos 7 dias" (`web/src/lib/musclemap/male.json` e
`female.json`) vêm do projeto [MuscleMap](https://github.com/melihcolpan/MuscleMap), de **Melih Colpan** (commit
`d53ddf4d480b65979f1008b203e6b6eda0e67e54`), sob a licença MIT abaixo.

**O que mudamos:** o `etl/build_musclemap.py` lê só os caminhos SVG dos quatro arquivos `*Paths.swift` do commit e os
grava em JSON, sem os sub-grupos que o modo padrão do MuscleMap esconde. Nenhum código Swift do projeto foi copiado.

```text
MIT License

Copyright (c) 2026 Melih Colpan

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
