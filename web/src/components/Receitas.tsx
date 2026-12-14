/** Receitas: o prato que se repete, montado uma vez e lançado numa linha só. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, patch, post } from "../lib/api";
import type { Recipe } from "../lib/types";
import { grams as fmtGrams, kcal as fmtKcal } from "../lib/format";
import { Sheet } from "./Sheet";
import { Segmented } from "./Segmented";
import { CampoNumero } from "./CampoNumero";
import { FoodResults, FoodSearchField, useFoodSearch } from "./FoodSearch";
import { MACROS } from "./MacroMeters";
import { IconMinus } from "../lib/icons";

export function Receitas({ onEditar }: { onEditar: (r: Recipe) => void }) {
  const lista = useQuery({ queryKey: ["recipes", ""], queryFn: () => get<Recipe[]>("/recipes?q=") });

  if (lista.isPending) {
    return (
      <section className="card card-pad mt-4">
        <div className="skeleton" style={{ height: 80 }} />
      </section>
    );
  }
  if (!lista.data || lista.data.length === 0) {
    return (
      <section className="card card-pad mt-4 grid gap-2 enter">
        <h2 style={{ fontSize: 17, fontWeight: 800 }}>Nenhuma receita ainda</h2>
        <p style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5 }}>
          Receita é o prato que você repete: monte a marmita uma vez, com os ingredientes e o peso depois de
          pronta, e ela vira uma linha só na busca — no registro e no plano.
        </p>
      </section>
    );
  }

  return (
    <section className="card mt-4 enter" aria-label="receitas">
      <div className="px-4">
        {lista.data.map((r) => (
          <button
            key={r.id}
            className="food-row w-full text-left"
            style={{ alignItems: "center" }}
            onClick={() => onEditar(r)}
          >
            <span className="min-w-0">
              <span className="food-name block">{r.name}</span>
              <span className="food-sub">
                {r.items.length} {r.items.length === 1 ? "ingrediente" : "ingredientes"} ·{" "}
                <span className="num">{fmtGrams(r.total_grams)} g</span> prontos
              </span>
            </span>
            <span style={{ textAlign: "right", whiteSpace: "nowrap" }}>
              <span className="num food-kcal block">{fmtKcal(r.total.kcal)}</span>
              <span className="food-macros" style={{ justifyContent: "flex-end" }} aria-hidden="true">
                {MACROS.map((m) => (
                  <span key={m.key} style={{ color: `var(${m.texto})` }}>
                    {m.nome[0]} <span className="num">{fmtGrams(r.total[m.key])}</span>
                  </span>
                ))}
              </span>
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}

type ItemRascunho = { food_id?: string; sub_recipe_id?: string; name: string; grams: number };

export function ReceitaSheet({ base, onClose }: { base: Recipe | null; onClose: () => void }) {
  const qc = useQueryClient();
  const [nome, setNome] = useState(base?.name ?? "");
  const [scope, setScope] = useState<"user" | "family">(base?.scope ?? "user");
  const [rendimento, setRendimento] = useState(base?.yield_g == null ? "" : String(base.yield_g));
  const [porcoes, setPorcoes] = useState(base?.servings == null ? "" : String(base.servings));
  const [modo, setModo] = useState(base?.instructions ?? "");
  const [itens, setItens] = useState<ItemRascunho[]>(
    base?.items.map((i) => ({
      food_id: i.food_id ?? undefined,
      sub_recipe_id: i.sub_recipe_id ?? undefined,
      name: i.name,
      grams: i.grams,
    })) ?? [],
  );
  const [buscando, setBuscando] = useState(false);
  const busca = useFoodSearch(buscando);

  const cru = itens.reduce((a, i) => a + i.grams, 0);
  const numero = (v: string) => (v.trim() === "" ? null : Number(v.replace(",", ".")));

  const corpo = () => ({
    name: nome.trim(),
    scope,
    yield_g: numero(rendimento),
    servings: numero(porcoes),
    instructions: modo.trim() || null,
    items: itens.map((i) => ({
      food_id: i.food_id ?? null,
      sub_recipe_id: i.sub_recipe_id ?? null,
      grams: i.grams,
    })),
  });

  const salvar = useMutation({
    mutationFn: () => (base ? patch(`/recipes/${base.id}`, corpo()) : post("/recipes", corpo())),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["recipes"] });
      onClose();
    },
  });
  const arquivar = useMutation({
    mutationFn: () => del(`/recipes/${base!.id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["recipes"] });
      onClose();
    },
  });

  if (buscando) {
    return (
      <Sheet title="Ingrediente" subtitle={`para ${nome || "a receita"}`} onClose={() => setBuscando(false)}>
        <div className="px-5">
          <FoodSearchField q={busca.q} onChange={busca.setQ} autoFocus />
        </div>
        <div className="overflow-y-auto px-5 pb-6" style={{ minHeight: 260 }}>
          <FoodResults
            results={busca.results}
            pending={busca.query.isPending}
            error={busca.query.isError}
            onPick={(f) => {
              setItens((l) => [...l, { food_id: f.id, name: f.name, grams: 100 }]);
              setBuscando(false);
            }}
          />
        </div>
      </Sheet>
    );
  }

  return (
    <Sheet
      title={base ? base.name : "Nova receita"}
      subtitle="ingredientes crus e o peso depois de pronta"
      onClose={onClose}
      footer={
        <button
          className="btn btn-primary"
          style={{ minHeight: 50 }}
          disabled={!nome.trim() || itens.length === 0 || salvar.isPending}
          onClick={() => salvar.mutate()}
        >
          {salvar.isPending ? "Salvando…" : "Salvar"}
        </button>
      }
    >
      <div className="px-5 pb-4 grid gap-4 overflow-y-auto">
        <label className="grid gap-1.5">
          <span className="fld-label">Nome</span>
          <input
            className="field"
            value={nome}
            placeholder="Marmita de frango"
            onChange={(e) => setNome(e.target.value)}
          />
        </label>

        <div className="grid gap-1.5">
          <span className="fld-label">Camada</span>
          <Segmented
            label="Camada da receita"
            value={scope}
            onChange={setScope}
            options={[
              { value: "user", label: "Minha" },
              { value: "family", label: "Casa" },
            ]}
          />
        </div>

        <div className="grid gap-2">
          <div className="flex items-baseline justify-between">
            <span className="fld-label">Ingredientes</span>
            <button className="btn btn-brand-ghost btn-sm" onClick={() => setBuscando(true)}>
              + ingrediente
            </button>
          </div>
          {itens.length === 0 && (
            <p style={{ color: "var(--ink-3)", fontWeight: 600, fontSize: 13.5 }}>
              Nenhum ainda. Some os ingredientes como eles entram na panela.
            </p>
          )}
          {itens.map((i, idx) => (
            <div key={idx} className="grid items-center gap-2" style={{ gridTemplateColumns: "1fr 92px 40px" }}>
              <span className="food-name truncate">{i.name}</span>
              <CampoNumero
                className="field num"
                style={{ padding: "8px 10px" }}
                value={i.grams}
                aria-label={`gramas de ${i.name}`}
                onChange={(g) => setItens((l) => l.map((x, j) => (j === idx ? { ...x, grams: g } : x)))}
              />
              <button
                className="btn btn-ghost btn-sm btn-pill"
                aria-label={`tirar ${i.name}`}
                onClick={() => setItens((l) => l.filter((_, j) => j !== idx))}
              >
                <IconMinus size={16} />
              </button>
            </div>
          ))}
        </div>

        <div className="grid gap-3" style={{ gridTemplateColumns: "1fr 1fr" }}>
          <label className="grid gap-1.5">
            <span className="fld-label">Rende (g prontos)</span>
            <input
              className="field num"
              inputMode="decimal"
              value={rendimento}
              placeholder={String(Math.round(cru))}
              onChange={(e) => setRendimento(e.target.value)}
            />
          </label>
          <label className="grid gap-1.5">
            <span className="fld-label">Porções</span>
            <input
              className="field num"
              inputMode="decimal"
              value={porcoes}
              placeholder="1"
              onChange={(e) => setPorcoes(e.target.value)}
            />
          </label>
        </div>
        <p style={{ color: "var(--ink-3)", fontWeight: 600, fontSize: 12.5 }}>
          Cru soma <span className="num">{fmtGrams(cru)} g</span>. O peso depois de pronta muda com a água:
          arroz ganha, carne perde. É esse peso que o app usa na conta por grama.
        </p>

        <label className="grid gap-1.5">
          <span className="fld-label">Modo de fazer (opcional)</span>
          <textarea
            className="field"
            rows={3}
            value={modo}
            style={{ resize: "vertical" }}
            onChange={(e) => setModo(e.target.value)}
          />
        </label>

        {salvar.isError && (
          <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>
            {(salvar.error as Error).message}
          </p>
        )}

        {base && (
          <button
            className="btn btn-danger btn-sm"
            style={{ justifySelf: "start" }}
            disabled={arquivar.isPending}
            onClick={() => arquivar.mutate()}
          >
            Arquivar receita
          </button>
        )}
      </div>
    </Sheet>
  );
}
