"""Porções caseiras da camada da casa — o que faz "3 ovos" virar gramas.

A tabela `food_portions` existe desde a primeira migration e ficou vazia até
05/10/2026: os 43 alimentos importados da planilha entraram só com valor por 100 g.
O efeito aparecia no Hermes — "3 ovos" não tinha como virar quantidade, e a pessoa
era obrigada a dizer o peso de coisas que ninguém pesa.

**Cada número aqui precisa de fonte.** Unidade média inventada produz caloria errada
todo dia, de forma invisível. As fontes aceitas são, em ordem:

1. uma planilha de dieta real, quando a aritmética dela já fixa a unidade;
2. o rótulo do produto que ele usa;
3. tabela de referência publicada (TACO/TBCA), dizendo qual.

Alimento sem fonte **fica de fora**: o app pede o peso, que é melhor do que acertar
por acaso. Rodar de novo é seguro — atualiza o que mudou e não duplica.
"""

import asyncio
import os

import asyncpg

# (nome do alimento, rótulo, gramas, fonte)
PORCOES: list[tuple[str, str, str, str]] = [
    # A dieta dele usa 200 g de ovo inteiro no café e chama isso de 4 ovos
    # ("4 inteiros + 1 clara"). 200 / 4 = 50.
    ("Ovo inteiro", "unidade", "50", "planilha de dieta: 200 g = 4 ovos"),
    # Mesma origem: a clara avulsa do café é 33 g, uma clara.
    ("Clara de ovo", "unidade", "33", "planilha de dieta: 33 g = 1 clara"),
]


async def main() -> None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL não está no ambiente.")
    conn = await asyncpg.connect(url)
    try:
        for nome, rotulo, gramas, fonte in PORCOES:
            food_id = await conn.fetchval(
                "SELECT id FROM foods WHERE name = $1 AND scope <> 'global' AND archived_at IS NULL"
                " ORDER BY CASE scope WHEN 'user' THEN 0 ELSE 1 END LIMIT 1",
                nome,
            )
            if food_id is None:
                print(f"  ~ {nome}: não existe na camada da casa, pulei")
                continue
            await conn.execute(
                "INSERT INTO food_portions (food_id, label, grams, position) VALUES ($1, $2, $3, 0)"
                " ON CONFLICT (food_id, label) DO UPDATE SET grams = EXCLUDED.grams",
                food_id,
                rotulo,
                float(gramas),
            )
            print(f"  + {nome}: 1 {rotulo} = {gramas} g  ({fonte})")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
