"""Produtos de marca, com os números lidos do rótulo da embalagem.

Diferente de `seed_taco.py` (tabela de composição) e do importador da planilha: aqui
entra o que a casa realmente compra, com marca, código de barras e `source = 'label'`
— quer dizer, **alguém leu a embalagem**, não veio de banco de terceiro.

Por que não puxar do Open Food Facts: em 05/10/2026 o registro de lá para este mesmo
pão (`7891234560469`, 30% completo) dizia 256 kcal, 40 g de carboidrato, 14,8 g de
proteína e 7,6 g de fibra. O rótulo diz 244, 45, 9 e 4,3. Nada batia, e o código de
barras nem era o do produto. Base aberta serve para *achar candidato*; quem confirma
é a pessoa com a embalagem na mão.

Conferência que todo produto aqui precisa passar: Atwater bate com a caloria
declarada. Para este pão, 45×4 + 9×4 + 3,4×9 = 246,6 contra 244 — dentro do
arredondamento do rótulo. Se não bater, a leitura está errada (ou o rótulo está).

Idempotente pelo código de barras: rodar de novo atualiza, não duplica.
"""

import asyncio
import json
import os

import asyncpg

PRODUTOS = [
    {
        "barcode": "7898933807109",
        "name": "Pão 14 grãos Nutri Nature",
        "brand": "Nutri Nature",
        "state": "other",
        "grupo": "Cereais e tubérculos",
        "notes": "Pão 68% integral, embalagem de 400 g. Rótulo lido em 05/10/2026.",
        # por 100 g, do rótulo
        "kcal": 244,
        "carb_g": 45,
        "protein_g": 9,
        "fat_g": 3.4,
        "fiber_g": 4.3,
        "sodium_mg": 362,
        "extra": {
            "acucares_totais_g": 4.7,
            "acucares_adicionados_g": 4.7,
            "gordura_saturada_g": 1.1,
            "gordura_trans_g": 0,
        },
        # o rótulo define a porção: 50 g = 2 fatias, 8 porções em 400 g
        "porcoes": [("fatia", 25), ("porção (2 fatias)", 50)],
    },
]


async def main() -> None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL não está no ambiente.")
    conn = await asyncpg.connect(url)
    try:
        family_id = await conn.fetchval("SELECT id FROM families ORDER BY created_at LIMIT 1")
        if family_id is None:
            raise SystemExit("Nenhuma família no banco.")
        for p in PRODUTOS:
            atwater = p["carb_g"] * 4 + p["protein_g"] * 4 + p["fat_g"] * 9
            if abs(atwater - p["kcal"]) > p["kcal"] * 0.05:
                print(f"  ! {p['name']}: Atwater {atwater:.0f} x rótulo {p['kcal']} — confira a leitura")
                continue
            # os grupos são globais (slug + macro de referência), não por família
            group_id = await conn.fetchval("SELECT id FROM food_groups WHERE name = $1", p["grupo"])
            if group_id is None:
                print(f"  ! {p['name']}: grupo '{p['grupo']}' não existe — sem grupo não há substituição")
            # `foods.barcode` tem índice, não restrição única — então nada de ON CONFLICT:
            # procura primeiro. Criar índice único aqui obrigaria a decidir se o mesmo
            # código pode existir em escopos diferentes, e isso não é problema deste script.
            valores = (
                p["name"],
                p["brand"],
                p["state"],
                group_id,
                p["kcal"],
                p["carb_g"],
                p["protein_g"],
                p["fat_g"],
                p["fiber_g"],
                p["sodium_mg"],
                json.dumps(p["extra"]),
                p["notes"],
            )
            food_id = await conn.fetchval(
                "SELECT id FROM foods WHERE barcode = $1 AND scope = 'family' AND family_id = $2",
                p["barcode"],
                family_id,
            )
            if food_id is None:
                food_id = await conn.fetchval(
                    """
                    INSERT INTO foods (scope, family_id, source, external_id, barcode,
                                       name, brand, state, group_id,
                                       kcal, carb_g, protein_g, fat_g, fiber_g, sodium_mg, extra, notes)
                    VALUES ('family', $1, 'label', $2, $2,
                            $3, $4, $5::food_state, $6,
                            $7, $8, $9, $10, $11, $12, $13::jsonb, $14)
                    RETURNING id
                    """,
                    family_id,
                    p["barcode"],
                    *valores,
                )
            else:
                await conn.execute(
                    "UPDATE foods SET name = $2, brand = $3, state = $4::food_state, group_id = $5,"
                    " kcal = $6, carb_g = $7, protein_g = $8, fat_g = $9, fiber_g = $10,"
                    " sodium_mg = $11, extra = $12::jsonb, notes = $13, updated_at = now()"
                    " WHERE id = $1",
                    food_id,
                    *valores,
                )
            print(f"  + {p['name']} — {p['kcal']} kcal/100 g (Atwater {atwater:.0f})")
            for pos, (rotulo, gramas) in enumerate(p["porcoes"]):
                await conn.execute(
                    "INSERT INTO food_portions (food_id, label, grams, position) VALUES ($1, $2, $3, $4)"
                    " ON CONFLICT (food_id, label) DO UPDATE SET grams = EXCLUDED.grams",
                    food_id,
                    rotulo,
                    gramas,
                    pos,
                )
                print(f"      1 {rotulo} = {gramas} g")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
