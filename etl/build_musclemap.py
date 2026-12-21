"""Gera os desenhos do mapa muscular (frente e costas, masculino e feminino) a partir do MuscleMap.

Fonte: https://github.com/melihcolpan/MuscleMap, de Melih Colpan, licença MIT (ver `NOTICE.md`).
O commit é fixo. O script baixa os quatro arquivos `Sources/MuscleMap/Data/*Paths.swift` e lê só os
caminhos SVG que eles listam (nenhum código Swift é copiado nem traduzido).

Rode, a partir da raiz do repositório (só biblioteca padrão; precisa de rede):

    python3 etl/build_musclemap.py

Saída: `web/src/lib/musclemap/male.json` e `female.json`, no formato

    {"front": {"viewBox": "0 95 727 1280", "parts": [{"region": "chest", "d": ["M…", "M…"]}]},
     "back": {...}}

- `parts` segue a ordem do arquivo Swift, que é a ordem de desenho (o que vem depois fica por cima).
- `region` é o `slug` do MuscleMap, o mesmo que a API devolve em `GET /training/muscle-map`.
- Entra o modo padrão do MuscleMap (`hideSubGroups`): ficam de fora os sub-grupos de `parentGroup`
  (peito superior e inferior, deltoide frontal e posterior etc.), menos `ankles`, `adductors` e `neck`.
- `rhomboids` e `serratus` saem com `"overlay": true`: o app só os desenha quando têm valor.
- `head` e `hair` saem como qualquer parte, e o app as deixa sempre neutras.
- O viewBox de costas é o deslocado do MuscleMap (`BodyViewBox`), não o de frente.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

COMMIT = "d53ddf4d480b65979f1008b203e6b6eda0e67e54"
URL = f"https://raw.githubusercontent.com/melihcolpan/MuscleMap/{COMMIT}/Sources/MuscleMap/Data/{{arquivo}}"
RAIZ = Path(__file__).resolve().parents[1]
SAIDA = RAIZ / "web" / "src" / "lib" / "musclemap"

# (sexo, lado) → arquivo e viewBox ("x y largura altura"), os de `BodyPathData.swift`
ARQUIVOS: dict[tuple[str, str], str] = {
    ("male", "front"): "MaleFrontPaths.swift",
    ("male", "back"): "MaleBackPaths.swift",
    ("female", "front"): "FemaleFrontPaths.swift",
    ("female", "back"): "FemaleBackPaths.swift",
}
VIEWBOX: dict[tuple[str, str], str] = {
    ("male", "front"): "0 95 727 1280",
    ("male", "back"): "718 95 727 1280",
    ("female", "front"): "0 0 650 1450",
    ("female", "back"): "823 0 650 1450",
}

# Sub-grupos (`Muscle.parentGroup` != nil) que o modo padrão esconde. Ficam `ankles`, `adductors`
# e `neck` (sempre visíveis) e `serratus` (região de sobreposição, ver `SOBREPOSICAO`).
SUBGRUPOS_ESCONDIDOS = frozenset(
    {
        "upper-chest",
        "lower-chest",
        "inner-quad",
        "outer-quad",
        "hip-flexors",
        "upper-abs",
        "lower-abs",
        "front-deltoid",
        "rear-deltoid",
        "upper-trapezius",
        "lower-trapezius",
    }
)
SOBREPOSICAO = frozenset({"rhomboids", "serratus"})

# O aviso MIT do MuscleMap (LICENSE do commit fixo, igual ao do `NOTICE.md`). Vai em cada JSON, porque a
# licença o exige em toda cópia substancial e o JSON é servido no bundle do app.
LICENCA = """MIT License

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
SOFTWARE."""

_BLOCO = re.compile(r"BodyPartPathData\(\s*slug:\s*\.(\w+)(.*?)\n\s{8}\)", re.DOTALL)
_LISTA = re.compile(r"\b(common|left|right):\s*\[(.*?)\]", re.DOTALL)
_CAMINHO = re.compile(r'"([^"]+)"')


def slug(nome: str) -> str:
    """`lowerBack` → `lower-back`, o `rawValue` do MuscleMap."""
    return re.sub(r"(?<!^)([A-Z])", r"-\1", nome).lower()


def ler_partes(swift: str) -> list[dict]:
    """Os `BodyPartPathData` do arquivo, na ordem: `{"region", "d": [caminhos]}`.

    Dentro de cada parte vale a ordem do MuscleMap: `common`, depois `left`, depois `right`.
    """
    partes = []
    for m in _BLOCO.finditer(swift):
        listas = {nome: _CAMINHO.findall(corpo) for nome, corpo in _LISTA.findall(m.group(2))}
        caminhos = [d for nome in ("common", "left", "right") for d in listas.get(nome, [])]
        if not caminhos:
            raise ValueError(f"parte sem caminhos: {m.group(1)}")
        partes.append({"region": slug(m.group(1)), "d": caminhos})
    if not partes:
        raise ValueError("arquivo fora do formato esperado: nenhum BodyPartPathData")
    esperadas = swift.count("BodyPartPathData(")
    if len(partes) != esperadas:
        # a regex depende da indentação do arquivo: parte perdida ou fundida não passa em silêncio
        raise ValueError(f"li {len(partes)} partes, mas o arquivo tem {esperadas} BodyPartPathData")
    return partes


def modo_padrao(partes: list[dict]) -> list[dict]:
    """Tira os sub-grupos escondidos e marca as regiões de sobreposição."""
    saida = []
    for p in partes:
        if p["region"] in SUBGRUPOS_ESCONDIDOS:
            continue
        saida.append(p | {"overlay": True} if p["region"] in SOBREPOSICAO else p)
    return saida


def baixa(arquivo: str) -> str:
    with urllib.request.urlopen(URL.format(arquivo=arquivo), timeout=30) as r:
        return r.read().decode("utf-8")


def monta(sexo: str, swifts: dict[str, str]) -> dict:
    return {"license": LICENCA} | {
        lado: {"viewBox": VIEWBOX[(sexo, lado)], "parts": modo_padrao(ler_partes(swifts[lado]))}
        for lado in ("front", "back")
    }


def main() -> int:
    SAIDA.mkdir(parents=True, exist_ok=True)
    for sexo in ("male", "female"):
        swifts = {lado: baixa(ARQUIVOS[(sexo, lado)]) for lado in ("front", "back")}
        dados = monta(sexo, swifts)
        (SAIDA / f"{sexo}.json").write_text(
            json.dumps(dados, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
        )
        print(
            f"{sexo}: "
            + ", ".join(f"{lado} {len(dados[lado]['parts'])} partes" for lado in ("front", "back"))
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
