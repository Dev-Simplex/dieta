"""Procurar produto de marca no Open Food Facts — e desconfiar do que vier.

O OFF é colaborativo: qualquer pessoa cria e edita registro, e muitos ficam pela
metade. Em 05/10/2026, o registro de lá para o pão 14 grãos da Nutri Nature trazia
256 kcal, 40 g de carboidrato, 14,8 g de proteína e 7,6 g de fibra; a embalagem na
mão diz 244, 45, 9 e 4,3 — e o código de barras do registro nem era o do
produto. **Nada batia.**

Daí o desenho: isto **acha candidato**, não produz verdade. Toda resposta vem com a
conferência de Atwater ao lado (carboidrato × 4 + proteína × 4 + gordura × 9 contra a
caloria declarada), para a pessoa ver na hora quando o registro não fecha consigo
mesmo. Quem decide é ela, com a embalagem na frente.

A conferência não prova que o registro é do produto certo — só que é internamente
coerente. Um registro pode fechar em Atwater e ainda ser de outro pão.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import httpx

BASE = "https://world.openfoodfacts.org"
# A busca por texto mudou de casa: `cgi/search.pl` devolve 503 desde (pelo menos)
# 05/10/2026, e o `api/v2/search` só filtra por tag, não por texto livre. O serviço
# de busca atual do OFF é este, separado do resto da API.
BUSCA = "https://search.openfoodfacts.org/search"
# o OFF pede identificação de quem chama; sem isto a API responde 403.
# Cabeçalho HTTP é ASCII: acento aqui levanta UnicodeEncodeError no httpx.
AGENTE = "Dieta/0.1 (app de dieta; contato pelo repositorio Simplex-IA/dieta)"
CAMPOS = "code,product_name,brands,quantity,serving_size,serving_quantity,nutriments,completeness"

# OFF → nosso nome, tudo por 100 g
MAPA = {
    "kcal": "energy-kcal_100g",
    "carb_g": "carbohydrates_100g",
    "protein_g": "proteins_100g",
    "fat_g": "fat_100g",
    "fiber_g": "fiber_100g",
    "sugar_g": "sugars_100g",
    "saturated_g": "saturated-fat_100g",
}


def _num(v: Any) -> Decimal | None:
    """O OFF devolve float de 32 bits: 10,2 chega como 10.199999809265137."""
    if v is None or v == "":
        return None
    try:
        d = Decimal(str(v))
    except Exception:
        return None
    return d.quantize(Decimal("0.01")) if d >= 0 else None


def confere_atwater(kcal: Decimal | None, carb: Decimal | None, prot: Decimal | None,
                    gord: Decimal | None) -> dict[str, Any]:
    """Compara a caloria declarada com a que os macros produzem.

    Tolerância de 10%: rótulo arredonda, e fibra e poliól entram na conta de formas
    diferentes conforme o país. Fora disso, o registro não fecha consigo mesmo.
    """
    if None in (kcal, carb, prot, gord) or not kcal:
        return {"ok": None, "kcal_macros": None, "desvio_pct": None}
    macros = (carb * 4 + prot * 4 + gord * 9).quantize(Decimal("1"))
    desvio = abs(macros - kcal) / kcal * 100
    return {
        "ok": desvio <= 10,
        "kcal_macros": macros,
        "desvio_pct": desvio.quantize(Decimal("0.1")),
    }


def _texto(v: Any) -> str:
    """O campo pode vir string, lista ou dicionário por idioma.

    A busca nova (`search-a-licious`) devolve `brands` como lista, enquanto a API v2
    devolve a mesma coisa como texto separado por vírgula. Os dois caminhos passam
    por aqui para o resto do módulo não precisar saber de onde veio.
    """
    if v is None:
        return ""
    if isinstance(v, list):
        return ", ".join(_texto(x) for x in v if x)
    if isinstance(v, dict):
        for idioma in ("pt", "pt-BR", "en", "main"):
            if v.get(idioma):
                return _texto(v[idioma])
        return _texto(next(iter(v.values()), ""))
    return str(v).strip()


def _traduz(p: dict[str, Any]) -> dict[str, Any] | None:
    n = p.get("nutriments") or {}
    vals = {nosso: _num(n.get(deles)) for nosso, deles in MAPA.items()}
    if vals["kcal"] is None:
        return None  # registro sem caloria não serve para nada aqui
    # o OFF guarda sódio em gramas; nós, em miligramas
    sodio = _num(n.get("sodium_100g"))
    nome = _texto(p.get("product_name"))
    return {
        "barcode": _texto(p.get("code")),
        "name": nome,
        "brand": _texto(p.get("brands")) or None,
        "package": _texto(p.get("quantity")) or None,
        "serving": _texto(p.get("serving_size")) or None,
        "serving_g": _num(p.get("serving_quantity")),
        "sodium_mg": None if sodio is None else (sodio * 1000).quantize(Decimal("0.01")),
        **vals,
        "completeness_pct": None if _num(p.get("completeness")) is None
        else (_num(p.get("completeness")) * 100).quantize(Decimal("1")),
        "atwater": confere_atwater(vals["kcal"], vals["carb_g"], vals["protein_g"], vals["fat_g"]),
    }


async def busca(termo: str, limite: int = 5) -> list[dict[str, Any]]:
    """Procura por texto livre (nome, marca, ou os dois)."""
    async with httpx.AsyncClient(timeout=20, headers={"User-Agent": AGENTE}) as cli:
        r = await cli.get(BUSCA, params={"q": termo, "page_size": limite * 3, "fields": CAMPOS})
        r.raise_for_status()
        achados = (r.json() or {}).get("hits") or []
    saida = [t for t in (_traduz(p) for p in achados) if t and t["name"]]
    # registro que fecha em Atwater primeiro, depois o mais completo
    saida.sort(key=lambda t: (t["atwater"]["ok"] is not True, -(t["completeness_pct"] or 0)))
    return saida[:limite]


async def por_codigo(codigo: str) -> dict[str, Any] | None:
    """Busca pelo código de barras — o caminho exato, quando a pessoa tem a embalagem."""
    async with httpx.AsyncClient(timeout=20, headers={"User-Agent": AGENTE}) as cli:
        r = await cli.get(f"{BASE}/api/v2/product/{codigo}.json", params={"fields": CAMPOS})
        if r.status_code == 404:
            return None
        r.raise_for_status()
        corpo = r.json() or {}
    if corpo.get("status") != 1:
        return None
    return _traduz(corpo.get("product") or {})
