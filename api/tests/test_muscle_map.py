"""Mapa muscular (issue #4): a conta de séries por região, o gerador dos desenhos e os JSON gerados, sem banco."""

from __future__ import annotations

import ast
import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path

# o `pytest` do `api/` já acha o pacote `app`; o caminho aqui deixa rodar o arquivo solto, sem o `uv`
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.motor import ExerciseMuscles, WorkoutSet, muscle_map_sets  # noqa: E402
from app.motor.training import REGIAO_POR_GRUPO, REGIAO_POR_MUSCULO  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("build_musclemap", RAIZ / "etl" / "build_musclemap.py")
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)

D = Decimal


def serie(ex: str, n: int = 1, **kw) -> WorkoutSet:
    return WorkoutSet(exercise_id=ex, set_no=n, reps=10, load_kg=D(20), **kw)


SUPINO = ExerciseMuscles(primary="peitoral", secondary=("deltoides", "tríceps"), group="peito")


def test_serie_comum_vale_1_no_principal_e_0_4_em_cada_secundario():
    regioes, fora = muscle_map_sets([serie("a")], {"a": SUPINO})
    assert regioes == {"chest": D(1), "deltoids": D("0.4"), "triceps": D("0.4")}
    assert fora == 0


def test_series_somam_por_regiao():
    regioes, _ = muscle_map_sets([serie("a", 1), serie("a", 2), serie("a", 3)], {"a": SUPINO})
    assert regioes["chest"] == D(3)
    assert regioes["triceps"] == D("1.2")


def test_regiao_repetida_na_mesma_serie_fica_com_o_maior_peso():
    remada = ExerciseMuscles(primary="dorsal", secondary=("costas", "bíceps"))
    regioes, _ = muscle_map_sets([serie("a")], {"a": remada})
    assert regioes == {"upper-back": D(1), "biceps": D("0.4")}


def test_secundario_que_cai_na_regiao_do_principal_nao_soma():
    # core vira abs e obliques; o oblíquo como secundário não vira 1,4
    e = ExerciseMuscles(primary="core", secondary=("oblíquos",))
    regioes, _ = muscle_map_sets([serie("a")], {"a": e})
    assert regioes == {"abs": D(1), "obliques": D(1)}


def test_aquecimento_e_serie_nao_feita_nao_contam():
    regioes, fora = muscle_map_sets(
        [serie("a", 1, is_warmup=True), serie("a", 2, done=False), serie("a", 3)], {"a": SUPINO}
    )
    assert regioes["chest"] == D(1)
    assert fora == 0


def test_serie_sem_carga_conta():
    s = WorkoutSet(exercise_id="a", set_no=1, reps=None, load_kg=None, done=True)
    regioes, _ = muscle_map_sets([s], {"a": SUPINO})
    assert regioes["chest"] == D(1)


def test_exercicio_da_pessoa_usa_o_grupo_e_grupo_ambiguo_fica_fora():
    pernas = ExerciseMuscles(primary=None, group="pernas")
    peito = ExerciseMuscles(primary=None, group="Peito")
    regioes, fora = muscle_map_sets([serie("p"), serie("c")], {"p": pernas, "c": peito})
    assert regioes == {"chest": D(1)}
    assert fora == 1


def test_exercicio_sem_cadastro_ou_sem_grupo_vai_para_fora():
    regioes, fora = muscle_map_sets([serie("x"), serie("y")], {"y": ExerciseMuscles()})
    assert regioes == {}
    assert fora == 2


def test_cardio_fica_fora_do_boneco():
    caminhada = ExerciseMuscles(primary="sistema cardiovascular", group="cardio")
    regioes, fora = muscle_map_sets([serie("w")], {"w": caminhada})
    assert regioes == {}
    assert fora == 1


def test_secundario_ainda_pinta_quando_o_principal_nao_tem_regiao():
    e = ExerciseMuscles(primary="tornozelos", secondary=("panturrilhas",))
    regioes, fora = muscle_map_sets([serie("a")], {"a": e})
    assert regioes == {"calves": D("0.4")}
    assert fora == 1


def test_semana_vazia():
    assert muscle_map_sets([], {}) == ({}, 0)


# ---------------------------------------------------------------- a tabela cobre a semente


def _tabela_da_semente(nome: str) -> dict[str, str]:
    """Lê o dicionário literal de `etl/seed_exercises.py` sem importar o arquivo (ele pede o asyncpg)."""
    arvore = ast.parse((RAIZ / "etl" / "seed_exercises.py").read_text(encoding="utf-8"))
    for no in arvore.body:
        if isinstance(no, ast.AnnAssign) and getattr(no.target, "id", None) == nome:
            return ast.literal_eval(no.value)
    raise AssertionError(f"{nome} não encontrado na semente")


def test_todo_musculo_da_semente_tem_decisao_na_tabela():
    termos = set(_tabela_da_semente("MUSCULO").values())
    assert termos
    assert sorted(termos - set(REGIAO_POR_MUSCULO)) == []
    assert sorted(set(REGIAO_POR_MUSCULO) - termos) == []  # nada sobra na tabela


def test_todo_grupo_da_semente_tem_decisao_na_tabela():
    grupos = set(_tabela_da_semente("GRUPO_POR_ALVO").values()) | {"mobilidade"}  # o complemento da semente
    assert sorted(grupos - set(REGIAO_POR_GRUPO)) == []
    assert sorted(set(REGIAO_POR_GRUPO) - grupos) == []


def test_chaves_das_tabelas_estao_em_minusculas_normalizadas():
    for chave in [*REGIAO_POR_MUSCULO, *REGIAO_POR_GRUPO]:
        assert chave == chave.strip().casefold()


def test_toda_regiao_da_tabela_tem_desenho_em_cada_sexo():
    usadas = {r for rs in [*REGIAO_POR_MUSCULO.values(), *REGIAO_POR_GRUPO.values()] for r in rs}
    for sexo in ("male", "female"):
        desenhadas = {p["region"] for lado in _lados(sexo).values() for p in lado["parts"]}
        assert sorted(usadas - desenhadas) == [], sexo


# ---------------------------------------------------------------- o gerador dos desenhos

AMOSTRA = """
enum Exemplo {
    static let paths: [BodyPartPathData] = [
        // Chest
        BodyPartPathData(
            slug: .lowerBack,
            common: [
                "M1 1h2"
            ],
            left: [
                "M2 2h2",
                "M3 3h3"
            ],
            right: [
                "M4 4h4"
            ]
        ),

        BodyPartPathData(
            slug: .upperChest,
            left: [
                "M9 9z"
            ]
        ),
        BodyPartPathData(
            slug: .rhomboids,
            right: ["M7 7z"]
        ),
    ]
}
"""


def test_parser_le_slug_e_caminhos_na_ordem_do_arquivo():
    partes = build.ler_partes(AMOSTRA)
    assert [p["region"] for p in partes] == ["lower-back", "upper-chest", "rhomboids"]
    assert partes[0]["d"] == ["M1 1h2", "M2 2h2", "M3 3h3", "M4 4h4"]  # common, left, right


def test_modo_padrao_tira_subgrupo_e_marca_sobreposicao():
    partes = build.modo_padrao(build.ler_partes(AMOSTRA))
    assert [p["region"] for p in partes] == ["lower-back", "rhomboids"]
    assert partes[1]["overlay"] is True
    assert "overlay" not in partes[0]


def test_slug_vira_kebab_case():
    assert build.slug("lowerBack") == "lower-back"
    assert build.slug("rotatorCuff") == "rotator-cuff"
    assert build.slug("chest") == "chest"


def test_aviso_mit_do_json_e_o_mesmo_do_notice():
    assert build.LICENCA in (RAIZ / "NOTICE.md").read_text(encoding="utf-8")


def test_parte_perdida_ou_fundida_falha_alto():
    # com outra indentação a regex perde a parte, mas o arquivo ainda tem o `BodyPartPathData(`
    torto = AMOSTRA.replace(
        "\n        ),\n\n        BodyPartPathData(", "\n      ),\n\n      BodyPartPathData("
    )
    assert torto != AMOSTRA
    try:
        build.ler_partes(torto)
    except ValueError as erro:
        assert "BodyPartPathData" in str(erro)
        return
    raise AssertionError("era para falhar")


def test_parte_sem_caminho_falha_alto():
    try:
        build.ler_partes("BodyPartPathData(\n            slug: .chest\n        ),")
    except ValueError:
        return
    raise AssertionError("era para falhar")


# ---------------------------------------------------------------- os JSON gerados


def _json(sexo: str) -> dict:
    return json.loads(
        (RAIZ / "web" / "src" / "lib" / "musclemap" / f"{sexo}.json").read_text(encoding="utf-8")
    )


def _lados(sexo: str) -> dict:
    """Os dois desenhos (frente e costas), sem o aviso de licença."""
    return {k: v for k, v in _json(sexo).items() if k != "license"}


def test_json_gerado_sem_subgrupo_escondido_e_com_sobreposicao_marcada():
    for sexo in ("male", "female"):
        dados = _json(sexo)
        assert set(dados) == {"license", "front", "back"}
        assert dados["license"] == build.LICENCA
        assert "Copyright (c) 2026 Melih Colpan" in dados["license"]
        for lado, desenho in _lados(sexo).items():
            regioes = [p["region"] for p in desenho["parts"]]
            assert regioes, (sexo, lado)
            assert not set(regioes) & build.SUBGRUPOS_ESCONDIDOS, (sexo, lado)
            for p in desenho["parts"]:
                assert p["d"] and all(d[0] in "Mm" for d in p["d"])
                assert p.get("overlay", False) == (p["region"] in build.SOBREPOSICAO)


def test_json_gerado_tem_o_viewbox_do_musclemap_e_a_silhueta():
    assert _json("male")["back"]["viewBox"] == "718 95 727 1280"
    assert _json("female")["back"]["viewBox"] == "823 0 650 1450"
    assert _json("male")["front"]["viewBox"] == "0 95 727 1280"
    assert _json("female")["front"]["viewBox"] == "0 0 650 1450"
    for sexo in ("male", "female"):
        for desenho in _lados(sexo).values():
            # cabeça e cabelo existem só para a silhueta: o app nunca os pinta (a API não devolve essas regiões)
            assert {"head", "hair"} & {p["region"] for p in desenho["parts"]}
