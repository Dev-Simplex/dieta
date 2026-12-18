"""Catálogo de exercícios: a semente do ExerciseDB e a busca, sem banco.

A carga de verdade (rodar duas vezes sem duplicar) e a busca no Postgres estão em
`test_training_api.py`, que precisa do Postgres de DEV.
"""

from __future__ import annotations

import csv
import importlib.util
import unicodedata
from collections import Counter
from pathlib import Path

import pytest

from app.routers.training import LIMITE_EXERCICIOS, busca_exercicios_sql

ETL = Path(__file__).resolve().parents[2] / "etl" / "seed_exercises.py"
_spec = importlib.util.spec_from_file_location("seed_exercises", ETL)
seed = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed)

# A lista curta de antes: rotinas e histórico apontam para estas linhas, que a semente
# liga ao catálogo pelo nome. Nenhum pode sumir nem mudar de nome.
LISTA_ANTIGA = [
    "Supino reto com barra",
    "Supino inclinado com barra",
    "Supino reto com halteres",
    "Supino inclinado com halteres",
    "Crucifixo com halteres",
    "Crossover na polia",
    "Peck deck",
    "Flexão de braço",
    "Barra fixa",
    "Puxada frente na polia",
    "Puxada supinada na polia",
    "Remada curvada com barra",
    "Remada unilateral com halter",
    "Remada baixa na polia",
    "Remada cavalinho",
    "Pullover na polia",
    "Levantamento terra",
    "Agachamento livre",
    "Agachamento no Smith",
    "Leg press 45",
    "Cadeira extensora",
    "Mesa flexora",
    "Cadeira flexora",
    "Stiff com barra",
    "Afundo com halteres",
    "Búlgaro com halteres",
    "Elevação pélvica",
    "Cadeira abdutora",
    "Cadeira adutora",
    "Panturrilha em pé",
    "Panturrilha sentado",
    "Desenvolvimento com halteres",
    "Desenvolvimento com barra",
    "Elevação lateral",
    "Elevação frontal",
    "Crucifixo inverso",
    "Encolhimento de ombros",
    "Face pull na polia",
    "Rosca direta com barra",
    "Rosca alternada com halteres",
    "Rosca martelo",
    "Rosca scott",
    "Tríceps na polia com barra",
    "Tríceps corda",
    "Tríceps testa",
    "Mergulho no banco",
    "Tríceps francês com halter",
    "Abdominal supra",
    "Abdominal infra",
    "Prancha",
    "Abdominal na polia",
    "Elevação de pernas suspenso",
    "Esteira",
    "Bicicleta ergométrica",
    "Elíptico",
    "Escada",
    "Corrida na rua",
    "Caminhada",
    "Alongamento de posterior",
    "Mobilidade de quadril",
    "Mobilidade de ombro",
]


def norm(s: str) -> str:
    """Como o `norm_text` do banco compara: minúsculas, sem acento."""
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


@pytest.fixture(scope="module")
def catalogo() -> list[dict]:
    return seed.catalogo()


def test_catalogo_traduz_todos_os_termos(catalogo):
    assert len(catalogo) == 1318 + len(seed.COMPLEMENTO)
    assert all(e["name"] for e in catalogo)
    grupos = {e["muscle_group"] for e in catalogo}
    assert grupos <= {*seed.GRUPO_POR_ALVO.values(), "mobilidade"}


def test_nome_unico_como_o_indice_global_compara(catalogo):
    # exercises_global_name_uniq: dois nomes iguais sem acento quebrariam a carga
    repetidos = [n for n, c in Counter(norm(e["name"]) for e in catalogo).items() if c > 1]
    assert repetidos == []


def test_chave_do_upsert_e_unica(catalogo):
    chaves = Counter((e["source"], e["external_id"]) for e in catalogo)
    assert max(chaves.values()) == 1


def test_lista_antiga_continua_e_vem_primeiro(catalogo):
    por_nome = {e["name"]: e for e in catalogo}
    assert [n for n in LISTA_ANTIGA if n not in por_nome] == []
    assert {e["name"] for e in catalogo if e["is_common"]} == set(LISTA_ANTIGA)


def test_ajustes_mantem_o_que_a_lista_antiga_tinha(catalogo):
    por_nome = {e["name"]: e for e in catalogo}
    assert por_nome["Esteira"]["equipment"] == "esteira"
    assert por_nome["Levantamento terra"]["muscle_group"] == "costas"


def test_csv_sem_midia_nem_instrucoes():
    with seed.CSV_PATH.open(encoding="utf-8", newline="") as f:
        cabecalho = next(csv.reader(f))
    # imagens e GIFs são da Gym visual, com licença própria: não entram no repositório
    assert cabecalho == [
        "external_id",
        "nome",
        "name_en",
        "body_part",
        "target",
        "secondary_muscles",
        "equipment",
        "comum",
    ]


def test_tipo_pelo_nome_e_pela_parte_do_corpo():
    assert seed.tipo("cardio", "run") == "cardio"
    assert seed.tipo("chest", "dynamic chest stretch (male)") == "mobility"
    assert seed.tipo("upper legs", "butterfly yoga pose") == "mobility"
    assert seed.tipo("chest", "push-up") == "strength"


def test_exercicio_traduz_e_tira_secundario_repetido():
    e = seed.exercicio(
        {
            "external_id": "9999",
            "nome": " Abdominal teste ",
            "name_en": "test crunch",
            "body_part": "waist",
            "target": "abs",
            "secondary_muscles": "abdominals|obliques|lats|latissimus dorsi",
            "equipment": "cable",
            "comum": "0",
        }
    )
    assert e["name"] == "Abdominal teste"
    assert (e["muscle_group"], e["primary_muscle"], e["equipment"]) == ("abdômen", "abdômen", "polia")
    assert e["secondary_muscles"] == ["oblíquos", "dorsal"]
    assert e["kind"] == "strength" and e["is_common"] is False


def test_termo_sem_traducao_para_a_semente():
    with pytest.raises(ValueError, match="equipamento sem tradução"):
        seed.exercicio(
            {
                "external_id": "9998",
                "nome": "X",
                "name_en": "x",
                "body_part": "chest",
                "target": "pectorals",
                "secondary_muscles": "",
                "equipment": "jetpack",
                "comum": "0",
            }
        )


def test_busca_cada_palavra_e_um_filtro():
    sql, args = busca_exercicios_sql("  rosca   halter ")
    assert args == ["rosca", "halter", "rosca halter"]
    assert sql.count("LIKE") == 3  # duas palavras + a busca inteira no nome, para ordenar
    assert "is_common DESC" in sql and f"LIMIT {LIMITE_EXERCICIOS}" in sql


def test_busca_vazia_traz_os_comuns_primeiro():
    sql, args = busca_exercicios_sql(None)
    assert args == [] and "LIKE" not in sql
    assert sql.index("scope DESC") < sql.index("is_common DESC")


def test_busca_limita_as_palavras():
    _, args = busca_exercicios_sql("a b c d e f g h")
    assert args[:-1] == ["a", "b", "c", "d", "e", "f"]
