"""Gera `db/seeds/exercisedb/exercicios.csv` a partir do ExerciseDB v1.

Fonte: https://github.com/hasaneyldrm/exercises-dataset, dados sob licença MIT (ver
`NOTICE.md`). Baixe `data/exercises.json` do commit fixado em `URL` e rode, a partir de `api/`:

    uv run python ../etl/build_exercisedb.py caminho/para/exercises.json

Só os dados entram: nome, parte do corpo, músculo alvo, músculos secundários e
equipamento. Imagens, GIFs e o campo `attribution` são da Gym visual, com licença
própria, e ficam de fora. As instruções também (o app não as usa).

As colunas `nome` (português) e `comum` são nossas e vêm do CSV atual: reexecutar
contra uma versão nova do ExerciseDB só refaz os campos de origem e lista os ids que
ainda precisam de tradução. Nome repetido no ExerciseDB (6 na versão fixada) entra uma
vez só, com o menor id.
"""

from __future__ import annotations

import csv
import json
import sys
import unicodedata
from pathlib import Path

URL = (
    "https://raw.githubusercontent.com/hasaneyldrm/exercises-dataset/"
    "7455efae41b330c265e7cd4b78dfa848e7ce5ebd/data/exercises.json"
)
CSV_PATH = Path(__file__).resolve().parents[1] / "db" / "seeds" / "exercisedb" / "exercicios.csv"
COLUNAS = ["external_id", "nome", "name_en", "body_part", "target", "secondary_muscles", "equipment", "comum"]


def norm(s: str) -> str:
    """Aproxima o `norm_text` do banco: minúsculas, sem acento."""
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().strip()


def nome_en(s: str) -> str:
    # "sled 45в° leg press": o grau veio com a codificação trocada em três registros.
    return s.replace("в°", "°").strip()


def linhas(registros: list[dict], nossos: dict[str, dict[str, str]]) -> list[dict[str, str]]:
    vistos: set[str] = set()
    saida = []
    for r in sorted(registros, key=lambda r: r["id"]):
        en = nome_en(r["name"])
        if norm(en) in vistos:
            continue
        vistos.add(norm(en))
        nosso = nossos.get(r["id"], {})
        saida.append(
            {
                "external_id": r["id"],
                "nome": nosso.get("nome", ""),
                "name_en": en,
                "body_part": r["body_part"],
                "target": r["target"],
                "secondary_muscles": "|".join(r["secondary_muscles"]),
                "equipment": r["equipment"],
                "comum": nosso.get("comum", "0") or "0",
            }
        )
    return saida


def main(origem: Path) -> None:
    registros = json.loads(origem.read_text(encoding="utf-8"))
    nossos: dict[str, dict[str, str]] = {}
    if CSV_PATH.exists():
        with CSV_PATH.open(encoding="utf-8", newline="") as f:
            nossos = {r["external_id"]: r for r in csv.DictReader(f)}
    saida = linhas(registros, nossos)
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS, lineterminator="\n")
        w.writeheader()
        w.writerows(saida)
    sem_nome = [r["external_id"] for r in saida if not r["nome"]]
    print(f"{CSV_PATH.name}: {len(saida)} exercícios ({len(registros) - len(saida)} nomes repetidos fora)")
    if sem_nome:
        print(f"sem nome em português ({len(sem_nome)}): {', '.join(sem_nome)}")
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(f"uso: uv run python ../etl/build_exercisedb.py exercises.json\n(baixe de {URL})")
    main(Path(sys.argv[1]))
