"""Os desenhos de movimento da Everkinetic: a lista feita à mão e os arquivos que o app serve, sem banco."""

from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ETL = RAIZ / "etl" / "build_everkinetic.py"
_spec = importlib.util.spec_from_file_location("build_everkinetic", ETL)
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)

CATALOGO = RAIZ / "db" / "seeds" / "exercisedb" / "exercicios.csv"


def _mapa() -> list[dict[str, str]]:
    return build.ler_mapa()


def test_todo_external_id_do_mapa_existe_no_catalogo():
    with CATALOGO.open(encoding="utf-8", newline="") as f:
        ids = {linha["external_id"] for linha in csv.DictReader(f)}
    ausentes = [m["external_id"] for m in _mapa() if m["external_id"] not in ids]
    assert not ausentes


def test_mapa_sem_repeticao_de_exercicio():
    ids = [m["external_id"] for m in _mapa()]
    assert len(ids) == len(set(ids))
    assert all(m["everkinetic_id"] and m["titulo"] for m in _mapa())


def test_todo_id_tem_os_dois_desenhos():
    for m in _mapa():
        for n in build.FASES.values():
            arquivo = build.SAIDA / f"{m['everkinetic_id']}-{n}.svg"
            assert arquivo.is_file(), arquivo.name


def test_desenhos_sao_so_o_traco_sem_fundo_branco():
    for arquivo in build.SAIDA.glob("*.svg"):
        svg = arquivo.read_text(encoding="utf-8")
        assert 'fill="#000"' in svg, arquivo.name
        assert "#fff" not in svg.lower(), arquivo.name
        assert "http" not in svg.replace("http://www.w3.org/2000/svg", ""), arquivo.name


def test_nao_sobra_desenho_fora_do_mapa():
    esperados = {f"{m['everkinetic_id']}-{n}.svg" for m in _mapa() for n in build.FASES.values()}
    assert {a.name for a in build.SAIDA.glob("*.svg")} == esperados


def test_json_do_app_bate_com_o_mapa():
    no_json = json.loads(build.JSON_PATH.read_text(encoding="utf-8"))
    assert no_json == {m["external_id"]: m["everkinetic_id"] for m in _mapa()}


def test_so_o_traco_tira_o_branco_nos_dois_formatos_de_cor():
    for cor in ("#333", "#2e2e2c"):
        svg = (
            '<svg width="10pt" viewBox="0 0 10 20" xmlns="http://www.w3.org/2000/svg">'
            '<g fill="#FFF"><path d="M0 0h10v20H0z"/></g>'
            f'<g fill="{cor}"><path d="M1 1h2v2z"/></g></svg>'
        )
        saida = build.so_o_traco(svg)
        assert 'viewBox="0 0 10 20"' in saida
        assert 'd="M1 1h2v2z"' in saida
        assert 'd="M0 0h10v20H0z"' not in saida


def test_tracados_do_png_so_para_ids_do_mapa_e_no_formato_do_traco():
    usados = {m["everkinetic_id"] for m in _mapa()}
    arquivos = sorted(build.TRACADOS.glob("*.svg"))
    assert arquivos
    for a in arquivos:
        assert a.name.split("-")[0] in usados, a.name
        assert a.stat().st_size < 30_000, a.name
        svg = a.read_text(encoding="utf-8")
        assert 'fill="#333"' in svg and "viewBox" in svg, a.name
        assert build.so_o_traco(svg).count("<path") == 1, a.name
    for i in usados:
        pares = [f"{i}-{f}.svg" for f in build.FASES]
        presentes = [(build.TRACADOS / p).is_file() for p in pares]
        assert presentes in ([True, True], [False, False]), i
