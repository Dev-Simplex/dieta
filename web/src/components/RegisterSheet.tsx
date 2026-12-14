/** A folha que sobe: registrar fora do plano (ou planejar) a partir da busca em três camadas. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, post } from "../lib/api";
import type { DiaryDay, Food, Nutrients, Recipe, Slot } from "../lib/types";
import { grams as fmtGrams, kcal as fmtKcal } from "../lib/format";
import { IconChevronLeft } from "../lib/icons";
import { Sheet } from "./Sheet";
import { FoodResults, FoodSearchField, useFoodSearch } from "./FoodSearch";
import { GramsStepper } from "./GramsStepper";
import { SlotPicker } from "./SlotPicker";
import { MACROS } from "./MacroMeters";

type Props = {
  day: DiaryDay;
  slots: Slot[];
  initialSlotId?: string;
  onClose: () => void;
};

export function RegisterSheet({ day, slots, initialSlotId, onClose }: Props) {
  const qc = useQueryClient();
  // alimento ou receita: a folha é a mesma, o que muda é a chave que vai para a API
  const [escolha, setEscolha] = useState<{ food: Food } | { recipe: Recipe } | null>(null);
  const food = escolha && "food" in escolha ? escolha.food : null;
  const recipe = escolha && "recipe" in escolha ? escolha.recipe : null;
  const nome = food?.name ?? recipe?.name ?? "";
  const [grams, setGrams] = useState(100);
  const [slotId, setSlotId] = useState(initialSlotId ?? slots[0]?.id ?? "");
  const [estimated, setEstimated] = useState(false);
  const search = useFoodSearch(!escolha, undefined, true);

  const detail = useQuery({
    queryKey: ["food", food?.id],
    queryFn: () => get<Food>(`/foods/${food!.id}`),
    enabled: !!food,
  });
  // a receita traz uma porção pronta; o alimento traz as porções caseiras
  const portions = food
    ? (detail.data?.portions ?? [])
    : recipe?.serving
      ? [{ id: "porcao", label: "1 porção", grams: recipe.serving.grams }]
      : [];

  const alvo = food ? { food_id: food.id } : recipe ? { recipe_id: recipe.id } : null;

  const fits = useQuery({
    queryKey: ["can-i-eat", day.date, food?.id ?? recipe?.id, grams],
    queryFn: () =>
      post<{ fits: boolean; extra: Nutrients; after: Nutrients }>(`/diary/${day.date}/can-i-eat`, {
        ...alvo,
        grams,
      }),
    enabled: !!alvo && grams > 0,
  });

  const add = useMutation({
    mutationFn: (mode: "extra" | "planned") =>
      post<DiaryDay>(`/diary/${day.date}/entries`, {
        slot_id: slotId,
        ...alvo,
        ...(mode === "extra" ? { consumed_grams: grams } : { planned_grams: grams }),
        estimated: mode === "extra" ? estimated : false,
        source: "screen",
      }),
    onSuccess: (data) => {
      qc.setQueryData(["diary", day.date], data);
      qc.invalidateQueries({ queryKey: ["history"] });
      onClose();
    },
  });

  // por 100 g: do alimento vem direto; da receita, o total dividido pelo rendimento
  const por100 = food
    ? food
    : recipe && recipe.total_grams > 0
      ? {
          kcal: (recipe.total.kcal * 100) / recipe.total_grams,
          carb_g: (recipe.total.carb_g * 100) / recipe.total_grams,
          protein_g: (recipe.total.protein_g * 100) / recipe.total_grams,
          fat_g: (recipe.total.fat_g * 100) / recipe.total_grams,
        }
      : null;
  const porcao = por100
    ? {
        kcal: (por100.kcal * grams) / 100,
        carb_g: (por100.carb_g * grams) / 100,
        protein_g: (por100.protein_g * grams) / 100,
        fat_g: (por100.fat_g * grams) / 100,
      }
    : null;

  return (
    <Sheet
      title={escolha ? nome : "Comi fora do plano"}
      subtitle={escolha ? "quanto foi?" : "receitas da casa e alimentos nas três camadas"}
      onClose={onClose}
      footerStyle={{ gridTemplateColumns: "1fr auto" }}
      footer={
        escolha && (
          <>
            <button
              className="btn btn-primary"
              style={{ minHeight: 50 }}
              disabled={grams <= 0 || add.isPending}
              onClick={() => add.mutate("extra")}
            >
              Comi
            </button>
            <button
              className="btn"
              style={{ minHeight: 50 }}
              disabled={grams <= 0 || add.isPending}
              onClick={() => add.mutate("planned")}
            >
              Planejar
            </button>
          </>
        )
      }
    >
      <div className="px-5 pb-3">
        <SlotPicker slots={slots} value={slotId} onChange={setSlotId} />
      </div>

      {!escolha ? (
        <>
          <div className="px-5">
            <FoodSearchField q={search.q} onChange={search.setQ} autoFocus />
          </div>
          <div className="overflow-y-auto px-5 pb-6" style={{ minHeight: 260 }}>
            <FoodResults
              results={search.results}
              pending={search.query.isPending}
              error={search.query.isError}
              onPick={(f) => {
                setEscolha({ food: f });
                setGrams(100);
              }}
              onPickRecipe={(r) => {
                setEscolha({ recipe: r });
                setGrams(Math.round(r.serving?.grams ?? r.total_grams));
              }}
              recipes={search.recipes}
            />
          </div>
        </>
      ) : (
        <div className="overflow-y-auto px-5 pb-6 grid gap-4">
          <button
            className="btn btn-ghost btn-sm"
            style={{ justifySelf: "start", paddingLeft: 8 }}
            onClick={() => setEscolha(null)}
          >
            <IconChevronLeft size={17} /> outra escolha
          </button>

          {portions.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {portions.map((p) => (
                <button
                  key={p.id}
                  className={`btn btn-sm btn-pill${grams === p.grams ? " btn-primary" : ""}`}
                  onClick={() => setGrams(p.grams)}
                >
                  {p.label} · {fmtGrams(p.grams)} g
                </button>
              ))}
            </div>
          )}

          <div className="card-pad" style={{ background: "var(--card-2)", borderRadius: "var(--radius-card)" }}>
            <GramsStepper grams={grams} onChange={setGrams} />
          </div>

          {porcao && (
            <div className="grid gap-2">
              <div className="flex items-baseline justify-between">
                <span style={{ fontWeight: 700 }}>Essa porção</span>
                <span className="num" style={{ fontSize: 20, fontWeight: 800 }}>
                  {fmtKcal(porcao.kcal)} kcal
                </span>
              </div>
              <div className="food-macros">
                {MACROS.map((m) => (
                  <span key={m.key} style={{ color: `var(${m.texto})` }}>
                    {m.nome.slice(0, 4)}{" "}
                    <span className="num">{fmtGrams(porcao[m.key], 1)} g</span>
                  </span>
                ))}
              </div>
            </div>
          )}

          <div
            className="flex items-center justify-between gap-3 card-pad"
            style={{ background: fits.data && !fits.data.fits ? "var(--over-wash)" : "var(--card-2)", borderRadius: 14 }}
          >
            <span style={{ fontWeight: 700 }}>Cabe hoje?</span>
            {fits.data ? (
              fits.data.fits ? (
                <span className="pill pill-ok num">sobram {fmtKcal(fits.data.after.kcal)} kcal</span>
              ) : (
                <span className="pill pill-over num">passa {fmtKcal(-Math.min(fits.data.after.kcal, 0))} kcal</span>
              )
            ) : (
              <span className="skeleton" style={{ width: 110, height: 24 }} />
            )}
          </div>

          <label className="flex items-center gap-2.5" style={{ fontWeight: 600, color: "var(--ink-2)" }}>
            <input
              type="checkbox"
              style={{ width: 18, height: 18 }}
              checked={estimated}
              onChange={(e) => setEstimated(e.target.checked)}
            />
            quantidade estimada (fica marcada até confirmar)
          </label>

          {add.isError && (
            <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>{(add.error as Error).message}</p>
          )}
        </div>
      )}
    </Sheet>
  );
}
