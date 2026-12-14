/** Busca de alimento nas três camadas (meus · casa · base), usada na folha, no plano e em Alimentos. */
import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { get } from "../lib/api";
import type { Food, Recipe } from "../lib/types";
import { grams as fmtGrams, kcal as fmtKcal } from "../lib/format";
import { IconSearch, IconClose } from "../lib/icons";

export const LAYER: Record<Food["scope"], string> = {
  user: "Meus",
  family: "Casa",
  global: "Base TACO",
};

export const STATE_PT: Record<string, string> = {
  cooked: "cozido",
  raw: "cru",
  powder: "pó",
  dry: "seco",
};

/** Texto digitado com espera curta, para não buscar a cada tecla.
 *
 *  `withRecipes` traz junto as receitas da casa: quem montou a marmita uma vez
 *  procura por ela pelo nome, não pelos três ingredientes de novo.
 */
export function useFoodSearch(enabled = true, layer?: Food["scope"] | "all", withRecipes = false) {
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setDebounced(q.trim()), 180);
    return () => clearTimeout(t);
  }, [q]);
  const query = useQuery({
    queryKey: ["foods", debounced],
    queryFn: () => get<Food[]>(`/foods?q=${encodeURIComponent(debounced)}&limit=40`),
    enabled,
  });
  const recipeQuery = useQuery({
    queryKey: ["recipes", debounced],
    queryFn: () => get<Recipe[]>(`/recipes?q=${encodeURIComponent(debounced)}`),
    enabled: enabled && withRecipes,
  });
  const results = useMemo(() => {
    const list = query.data ?? [];
    return !layer || layer === "all" ? list : list.filter((f) => f.scope === layer);
  }, [query.data, layer]);
  return { q, setQ, query, results, recipes: withRecipes ? (recipeQuery.data ?? []) : [] };
}

export function FoodSearchField({
  q,
  onChange,
  autoFocus,
  placeholder = "frango, arroz, banana…",
}: {
  q: string;
  onChange: (v: string) => void;
  autoFocus?: boolean;
  placeholder?: string;
}) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (autoFocus) ref.current?.focus();
  }, [autoFocus]);
  return (
    <div className="relative">
      <span
        aria-hidden="true"
        style={{ position: "absolute", left: 13, top: "50%", transform: "translateY(-50%)", color: "var(--ink-3)" }}
      >
        <IconSearch size={19} />
      </span>
      <input
        ref={ref}
        className="field"
        style={{ paddingLeft: 40, paddingRight: q ? 40 : 13 }}
        placeholder={placeholder}
        value={q}
        onChange={(e) => onChange(e.target.value)}
        autoComplete="off"
        inputMode="search"
        aria-label="Buscar alimento"
      />
      {q && (
        <button
          onClick={() => onChange("")}
          aria-label="limpar busca"
          style={{ position: "absolute", right: 10, top: "50%", transform: "translateY(-50%)", color: "var(--ink-3)" }}
        >
          <IconClose size={18} />
        </button>
      )}
    </div>
  );
}

/** Resultados agrupados por camada. */
export function FoodResults({
  results,
  recipes = [],
  pending,
  error,
  onPick,
  onPickRecipe,
  groupByLayer = true,
}: {
  results: Food[];
  recipes?: Recipe[];
  pending: boolean;
  error: boolean;
  onPick: (f: Food) => void;
  onPickRecipe?: (r: Recipe) => void;
  groupByLayer?: boolean;
}) {
  const grouped = useMemo(() => {
    if (!groupByLayer) return [{ layer: "", items: results }];
    const out: { layer: string; items: Food[] }[] = [];
    for (const f of results) {
      const layer = LAYER[f.scope];
      const g = out.find((x) => x.layer === layer);
      if (g) g.items.push(f);
      else out.push({ layer, items: [f] });
    }
    return out;
  }, [results, groupByLayer]);

  if (pending) {
    return (
      <div className="grid gap-2 pt-3">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="skeleton" style={{ height: 46 }} />
        ))}
      </div>
    );
  }
  if (error)
    return (
      <p className="pt-4" style={{ color: "var(--over)", fontWeight: 600 }}>
        Não consegui buscar. Tente de novo.
      </p>
    );
  if (results.length === 0 && recipes.length === 0)
    return (
      <p className="pt-5" style={{ color: "var(--ink-3)", fontWeight: 600 }}>
        Nada com esse nome nas três camadas. Tente outra palavra ou cadastre um alimento novo.
      </p>
    );

  return (
    <>
      {onPickRecipe && recipes.length > 0 && (
        <div>
          <div
            className="flex items-baseline justify-between pt-4 pb-1"
            style={{ fontSize: 12.5, fontWeight: 800, color: "var(--ink-3)" }}
          >
            <span>Receitas</span>
            <span style={{ fontWeight: 700 }}>kcal no total</span>
          </div>
          {recipes.map((r) => (
            <button
              key={r.id}
              className="food-row w-full text-left"
              style={{ alignItems: "center" }}
              onClick={() => onPickRecipe(r)}
            >
              <span className="min-w-0">
                <span className="food-name block" style={{ lineHeight: 1.25 }}>
                  {r.name}
                </span>
                <span className="food-sub">
                  <span className="num">{fmtGrams(r.total_grams)} g</span> prontos
                  {r.servings ? ` · ${fmtGrams(r.servings, 1)} ${r.servings === 1 ? "porção" : "porções"}` : ""}
                </span>
              </span>
              <span className="num food-kcal">{fmtKcal(r.total.kcal)}</span>
            </button>
          ))}
        </div>
      )}
      {grouped.map((g) => (
        <div key={g.layer}>
          {g.layer && (
            <div
              className="flex items-baseline justify-between pt-4 pb-1"
              style={{ fontSize: 12.5, fontWeight: 800, color: "var(--ink-3)" }}
            >
              <span>{g.layer}</span>
              {/* sem isto o número da direita fica sem unidade: é kcal de 100 g */}
              <span style={{ fontWeight: 700 }}>kcal / 100 g</span>
            </div>
          )}
          {g.items.map((f) => (
            <button
              key={f.id}
              className="food-row w-full text-left"
              style={{ alignItems: "center" }}
              onClick={() => onPick(f)}
            >
              <span className="min-w-0">
                <span className="food-name block" style={{ lineHeight: 1.25 }}>
                  {f.name}
                </span>
                <span className="food-sub">
                  {f.scope !== "global" && f.state !== "other" ? `${STATE_PT[f.state] ?? f.state} · ` : ""}
                  <span className="num">{fmtGrams(f.protein_g, 1)} g</span> de proteína
                </span>
              </span>
              <span className="num food-kcal whitespace-nowrap">{fmtKcal(f.kcal)}</span>
            </button>
          ))}
        </div>
      ))}
    </>
  );
}
