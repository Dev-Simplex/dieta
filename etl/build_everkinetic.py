"""Gera os desenhos de movimento dos exercícios a partir da Everkinetic.

Fonte: https://github.com/everkinetic/data, de Greg Priday (https://everkinetic.com),
licença CC-BY-SA 4.0 (ver `NOTICE.md`). O commit é fixo. Cada exercício tem dois desenhos,
`<id>-relaxation.svg` (começo) e `<id>-tension.svg` (fim do movimento).

A ligação entre o catálogo do ExerciseDB e a Everkinetic é a lista feita à mão em
`etl/everkinetic/mapa.csv` (colunas `external_id,everkinetic_id,titulo`). Cada linha é um par
conferido: mesmo movimento e mesmo equipamento. Na dúvida, o exercício fica fora.
Exceção decidida em 21/12: cinco exercícios comuns usam o desenho do mesmo movimento com um
detalhe diferente (0027 pegada invertida, 0129 pernas esticadas, 0175 sentado em vez de
ajoelhado, 0383 cabeça apoiada no banco, 1409 sem a barra).

Rode, a partir da raiz do repositório (só biblioteca padrão; precisa de rede):

    python3 etl/build_everkinetic.py

Alguns desenhos não têm SVG em `dist/svg` neste commit, só PNG em `src/images-web/<name>-1.png`
e `-2.png`. Esses ids foram traçados com o potrace (pacote `potracer`, ferramenta externa fora do
repositório, porque o potrace é GPL) a partir dos PNGs do mesmo commit, e o resultado está em
`etl/everkinetic/tracados/<id>-<fase>.svg` (`-1.png` é `relaxation`, `-2.png` é `tension`). Quando o
arquivo existe, o script usa o local e não baixa. Parâmetros do traçado, para refazer: imagem reduzida
à metade (LANCZOS), pixel escuro = cinza < 140, `turdsize=6`, `alphamax=1.0`, `opticurve=True`,
`opttolerance=0.6`, e o traço gravado como `<g fill="#333">` no `viewBox` da imagem reduzida.

Saída:
- `web/public/exercicios/<id>-1.svg` e `<id>-2.svg`: só o traço, em preto, sem o fundo
  branco, para o app pintar com a cor de tinta do tema por máscara CSS;
- `web/src/lib/animacoes.json`: `external_id` do ExerciseDB → id da Everkinetic.

Os arquivos de saída são adaptações dos desenhos (fundo removido, cor do traço trocada) e
seguem a mesma licença; o código do repositório continua MIT.
"""

from __future__ import annotations

import csv
import json
import re
import sys
import urllib.request
from pathlib import Path

COMMIT = "446bb9a3d0c3beb6b84f7c9d77dfc8af707a2ab6"
URL = f"https://raw.githubusercontent.com/everkinetic/data/{COMMIT}/dist/svg/{{id}}-{{fase}}.svg"
RAIZ = Path(__file__).resolve().parents[1]
MAPA = Path(__file__).resolve().parent / "everkinetic" / "mapa.csv"
TRACADOS = Path(__file__).resolve().parent / "everkinetic" / "tracados"
SAIDA = RAIZ / "web" / "public" / "exercicios"
JSON_PATH = RAIZ / "web" / "src" / "lib" / "animacoes.json"
FASES = {"relaxation": "1", "tension": "2"}  # o começo e o fim do movimento

_VIEWBOX = re.compile(r'viewBox="0 0 ([\d.]+) ([\d.]+)"')
_GRUPO = re.compile(r'<g fill="(#[0-9a-fA-F]{3,6})">(.*?)</g>', re.DOTALL)
_BRANCOS = {"#fff", "#ffffff"}


def ler_mapa(path: Path = MAPA) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def so_o_traco(svg: str) -> str:
    """Tira o fundo branco e deixa só o traço, em preto, pronto para máscara CSS.

    O desenho original tem dois grupos: o branco (o fundo e o miolo da figura) e um escuro, que é o
    traço (`#333` em uns, `#2e2e2c` em outros, às vezes em dois grupos). O branco sai; o escuro vira preto.
    """
    vb = _VIEWBOX.search(svg)
    grupos = [g for g in _GRUPO.finditer(svg) if g.group(1).lower() not in _BRANCOS]
    if not vb or not grupos:
        raise ValueError("SVG fora do formato esperado (viewBox e ao menos um grupo de traço)")
    w, h = vb.group(1), vb.group(2)
    traco = "".join(g.group(2) for g in grupos)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
        f'<g fill="#000">{traco}</g></svg>\n'
    )


def desenho(everkinetic_id: str, fase: str) -> str:
    """O SVG traçado à mão do PNG, quando existe; senão o `dist/svg` do commit fixo."""
    local = TRACADOS / f"{everkinetic_id}-{fase}.svg"
    return local.read_text(encoding="utf-8") if local.is_file() else baixa(everkinetic_id, fase)


def baixa(everkinetic_id: str, fase: str) -> str:
    url = URL.format(id=everkinetic_id, fase=fase)
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read().decode("utf-8")


def main() -> int:
    mapa = ler_mapa()
    SAIDA.mkdir(parents=True, exist_ok=True)
    ligacao: dict[str, str] = {}
    for linha in mapa:
        eid = linha["everkinetic_id"]
        for fase, n in FASES.items():
            (SAIDA / f"{eid}-{n}.svg").write_text(so_o_traco(desenho(eid, fase)), encoding="utf-8")
        ligacao[linha["external_id"]] = eid
    # desenho que saiu do mapa não fica órfão no app
    usados = {f"{eid}-{n}.svg" for eid in ligacao.values() for n in FASES.values()}
    for velho in SAIDA.glob("*.svg"):
        if velho.name not in usados:
            velho.unlink()
    JSON_PATH.write_text(json.dumps(dict(sorted(ligacao.items())), indent=2) + "\n", encoding="utf-8")
    print(f"{len(ligacao)} exercícios, {len(usados)} desenhos em {SAIDA}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
