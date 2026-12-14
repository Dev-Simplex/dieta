/** Alimentos: as três camadas numa busca só, com cadastro e edição do que é da casa. */
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, patch, post } from "../lib/api";
import type { Food, FoodGroup, Recipe } from "../lib/types";
import { grams as fmtGrams, kcal as fmtKcal } from "../lib/format";
import { ScreenHeader } from "../components/ScreenHeader";
import { Sheet } from "../components/Sheet";
import { Segmented } from "../components/Segmented";
import { FoodResults, FoodSearchField, LAYER, STATE_PT, useFoodSearch } from "../components/FoodSearch";
import { Receitas, ReceitaSheet } from "../components/Receitas";
import { MACROS } from "../components/MacroMeters";
import { IconPlusCircle } from "../lib/icons";

type Layer = "all" | "user" | "family" | "global";
type Estado = "raw" | "cooked" | "dry" | "powder" | "other";

const ESTADOS: { value: Estado; label: string }[] = [
  { value: "cooked", label: "Cozido" },
  { value: "raw", label: "Cru" },
  { value: "powder", label: "Pó" },
  { value: "dry", label: "Seco" },
  { value: "other", label: "outro" },
];

export default function Foods() {
  const [aba, setAba] = useState<"alimentos" | "receitas">("alimentos");
  const [layer, setLayer] = useState<Layer>("all");
  const [picked, setPicked] = useState<Food | null>(null);
  const [form, setForm] = useState<{ base: Food | null } | null>(null);
  const [receita, setReceita] = useState<Recipe | { nova: true } | null>(null);
  const [actionSlot, setActionSlot] = useState<HTMLElement | null>(null);
  useEffect(() => setActionSlot(document.getElementById("action-slot")), []);

  const search = useFoodSearch(true, layer);

  return (
    <>
      <ScreenHeader
        title={aba === "alimentos" ? "Alimentos" : "Receitas"}
        sub={aba === "alimentos" ? "meus · casa · base TACO" : "pratos montados uma vez, lançados numa linha"}
      />

      <main className="mx-auto px-4 pb-36" style={{ maxWidth: 560, marginTop: -14 }}>
        <section className="card card-pad grid gap-3 enter">
          <Segmented
            label="O que procurar"
            value={aba}
            onChange={setAba}
            options={[
              { value: "alimentos", label: "Alimentos" },
              { value: "receitas", label: "Receitas" },
            ]}
          />
          {aba === "alimentos" && (
            <>
              <Segmented
                label="Camada"
                value={layer}
                onChange={setLayer}
                options={[
                  { value: "all", label: "Todos" },
                  { value: "user", label: "Meus" },
                  { value: "family", label: "Casa" },
                  { value: "global", label: "Base" },
                ]}
              />
              <FoodSearchField q={search.q} onChange={search.setQ} autoFocus />
            </>
          )}
        </section>

        {aba === "alimentos" ? (
          <section className="card card-pad mt-4 enter">
            <FoodResults
              results={search.results}
              pending={search.query.isPending}
              error={search.query.isError}
              onPick={setPicked}
              groupByLayer={layer === "all"}
            />
          </section>
        ) : (
          <Receitas onEditar={(r) => setReceita(r)} />
        )}
      </main>

      {actionSlot &&
        createPortal(
          aba === "alimentos" ? (
            <button className="btn btn-primary" style={{ minHeight: 48 }} onClick={() => setForm({ base: null })}>
              <IconPlusCircle size={20} /> Novo alimento
            </button>
          ) : (
            <button className="btn btn-primary" style={{ minHeight: 48 }} onClick={() => setReceita({ nova: true })}>
              <IconPlusCircle size={20} /> Nova receita
            </button>
          ),
          actionSlot,
        )}

      {receita && (
        <ReceitaSheet
          base={"nova" in receita ? null : receita}
          onClose={() => setReceita(null)}
        />
      )}

      {picked && (
        <FoodSheet
          food={picked}
          onClose={() => setPicked(null)}
          onEdit={(f) => {
            setPicked(null);
            setForm({ base: f });
          }}
        />
      )}
      {form && <FoodForm base={form.base} onClose={() => setForm(null)} />}
    </>
  );
}

function FoodSheet({
  food,
  onClose,
  onEdit,
}: {
  food: Food;
  onClose: () => void;
  onEdit: (f: Food) => void;
}) {
  const qc = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const detail = useQuery({ queryKey: ["food", food.id], queryFn: () => get<Food>(`/foods/${food.id}`) });
  const groups = useQuery({ queryKey: ["food-groups"], queryFn: () => get<FoodGroup[]>("/foods/groups") });
  const f = detail.data ?? food;
  const editavel = f.scope !== "global";

  const archive = useMutation({
    mutationFn: () => del(`/foods/${f.id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["foods"] });
      onClose();
    },
  });

  const grupo = groups.data?.find((g) => g.id === f.group_id);

  return (
    <Sheet
      title={f.name}
      subtitle={`${LAYER[f.scope]}${f.state !== "other" ? ` · ${STATE_PT[f.state] ?? f.state}` : ""}`}
      onClose={onClose}
      footer={
        editavel ? (
          <div className="grid gap-2" style={{ gridTemplateColumns: "1fr auto" }}>
            <button className="btn btn-primary" style={{ minHeight: 48 }} onClick={() => onEdit(f)}>
              Editar
            </button>
            {!confirm ? (
              <button className="btn" style={{ minHeight: 48 }} onClick={() => setConfirm(true)}>
                Arquivar
              </button>
            ) : (
              <button className="btn btn-danger" style={{ minHeight: 48 }} onClick={() => archive.mutate()} disabled={archive.isPending}>
                Confirmar
              </button>
            )}
          </div>
        ) : undefined
      }
    >
      <div className="overflow-y-auto px-5 pb-5 grid gap-4">
        <div className="grid grid-cols-4 gap-2">
          <Bloco label="Calorias" valor={fmtKcal(f.kcal)} />
          {MACROS.map((m) => (
            <Bloco key={m.key} label={m.nome} valor={fmtGrams(f[m.key], 1)} cor={`var(${m.texto})`} />
          ))}
        </div>
        <p style={{ fontSize: 13, color: "var(--ink-3)", fontWeight: 600, marginTop: -6 }}>
          Tudo por 100 g. Porção caseira é só um atalho de conversão.
        </p>

        <div className="grid gap-1.5">
          {f.fiber_g != null && <LinhaInfo label="Fibra" valor={`${fmtGrams(f.fiber_g, 1)} g`} />}
          {f.sodium_mg != null && <LinhaInfo label="Sódio" valor={`${fmtGrams(f.sodium_mg, 1)} mg`} />}
          {grupo && <LinhaInfo label="Grupo de substituição" valor={grupo.name} />}
          {f.yield_factor != null && (
            <LinhaInfo label="Rendimento cru → cozido" valor={String(f.yield_factor).replace(".", ",")} />
          )}
          {f.notes && <LinhaInfo label="Nota" valor={f.notes} />}
        </div>

        {(f.portions ?? []).length > 0 && (
          <div className="grid gap-2">
            <span className="fld-label">Porções caseiras</span>
            <div className="flex flex-wrap gap-2">
              {(f.portions ?? []).map((p) => (
                <span key={p.id} className="pill num">
                  {p.label} · {fmtGrams(p.grams)} g
                </span>
              ))}
            </div>
          </div>
        )}

        {!editavel && (
          <p style={{ fontSize: 13, color: "var(--ink-3)", fontWeight: 600 }}>
            Este vem da base TACO, que é semente e não se edita. Para uma versão sua, cadastre um alimento
            novo com os valores que você usa.
          </p>
        )}
        {archive.isError && <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>{(archive.error as Error).message}</p>}
      </div>
    </Sheet>
  );
}

function Bloco({ label, valor, cor }: { label: string; valor: string; cor?: string }) {
  return (
    <div className="card-pad" style={{ background: "var(--card-2)", borderRadius: 14, textAlign: "center" }}>
      <div className="num" style={{ fontSize: 17, fontWeight: 800, color: cor }}>
        {valor}
      </div>
      <div style={{ fontSize: 11, fontWeight: 700, color: "var(--ink-3)" }}>{label}</div>
    </div>
  );
}

function LinhaInfo({ label, valor }: { label: string; valor: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1.5" style={{ borderTop: "1px solid var(--line)" }}>
      <span style={{ color: "var(--ink-2)", fontWeight: 600 }}>{label}</span>
      <span style={{ fontWeight: 700, textAlign: "right" }}>{valor}</span>
    </div>
  );
}

function FoodForm({ base, onClose }: { base: Food | null; onClose: () => void }) {
  const qc = useQueryClient();
  const groups = useQuery({ queryKey: ["food-groups"], queryFn: () => get<FoodGroup[]>("/foods/groups") });
  const txt = (v: number | null | undefined) => (v == null ? "" : String(v));

  const [name, setName] = useState(base?.name ?? "");
  const [scope, setScope] = useState<"user" | "family">(base?.scope === "family" ? "family" : "user");
  const [state, setState] = useState<Estado>((base?.state as Estado) ?? "other");
  const [groupId, setGroupId] = useState<string | null>(base?.group_id ?? null);
  const [kcal, setKcal] = useState(txt(base?.kcal));
  const [carb, setCarb] = useState(txt(base?.carb_g));
  const [prot, setProt] = useState(txt(base?.protein_g));
  const [fat, setFat] = useState(txt(base?.fat_g));
  const [fiber, setFiber] = useState(txt(base?.fiber_g));
  const [sodium, setSodium] = useState(txt(base?.sodium_mg));
  const [yieldF, setYieldF] = useState(txt(base?.yield_factor));
  const [portions, setPortions] = useState<{ label: string; grams: string }[]>(
    (base?.portions ?? []).map((p) => ({ label: p.label, grams: String(p.grams) })),
  );

  const n = (v: string) => (v.trim() === "" ? null : Number(v.replace(",", ".")));
  const body = {
    name: name.trim(),
    state,
    group_id: groupId,
    kcal: n(kcal) ?? 0,
    carb_g: n(carb) ?? 0,
    protein_g: n(prot) ?? 0,
    fat_g: n(fat) ?? 0,
    fiber_g: n(fiber),
    sodium_mg: n(sodium),
    yield_factor: n(yieldF),
    portions: portions
      .filter((p) => p.label.trim() && n(p.grams))
      .map((p) => ({ label: p.label.trim(), grams: n(p.grams) })),
  };

  const save = useMutation({
    mutationFn: () => (base ? patch(`/foods/${base.id}`, body) : post("/foods", { scope, ...body })),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["foods"] });
      qc.invalidateQueries({ queryKey: ["food"] });
      onClose();
    },
  });

  const ok = !!body.name && !save.isPending;

  return (
    <Sheet
      title={base ? "Editar alimento" : "Novo alimento"}
      subtitle="tudo por 100 g; porção caseira é rótulo de conversão"
      onClose={onClose}
      footer={
        <button className="btn btn-primary" style={{ minHeight: 50 }} disabled={!ok} onClick={() => save.mutate()}>
          {save.isPending ? "Salvando…" : "Salvar"}
        </button>
      }
    >
      <div className="overflow-y-auto px-5 pb-4 grid gap-4">
        <Campo label="Nome">
          <input className="field" value={name} autoFocus placeholder="Frango desfiado da marmita" onChange={(e) => setName(e.target.value)} />
        </Campo>

        {!base && (
          <Campo label="Camada">
            <Segmented
              value={scope}
              onChange={setScope}
              options={[
                { value: "user", label: "Meu" },
                { value: "family", label: "Casa" },
              ]}
            />
          </Campo>
        )}

        <Campo label="Estado">
          <Segmented value={state} onChange={setState} options={ESTADOS} />
        </Campo>

        <Campo label="Grupo de substituição">
          <div className="flex flex-wrap gap-2">
            {(groups.data ?? []).map((g) => (
              <button
                key={g.id}
                className={`btn btn-sm btn-pill${groupId === g.id ? " btn-primary" : ""}`}
                onClick={() => setGroupId(g.id)}
              >
                {g.name}
              </button>
            ))}
            <button
              className={`btn btn-sm btn-pill${groupId === null ? " btn-primary" : ""}`}
              onClick={() => setGroupId(null)}
            >
              sem grupo
            </button>
          </div>
        </Campo>

        <div className="grid gap-3" style={{ gridTemplateColumns: "1fr 1fr" }}>
          <Campo label="Calorias (kcal)">
            <input className="field num" type="number" inputMode="decimal" value={kcal} onChange={(e) => setKcal(e.target.value)} />
          </Campo>
          <Campo label="Carboidrato (g)" cor={`var(${MACROS[0].texto})`}>
            <input className="field num" type="number" inputMode="decimal" value={carb} onChange={(e) => setCarb(e.target.value)} />
          </Campo>
          <Campo label="Proteína (g)" cor={`var(${MACROS[1].texto})`}>
            <input className="field num" type="number" inputMode="decimal" value={prot} onChange={(e) => setProt(e.target.value)} />
          </Campo>
          <Campo label="Gordura (g)" cor={`var(${MACROS[2].texto})`}>
            <input className="field num" type="number" inputMode="decimal" value={fat} onChange={(e) => setFat(e.target.value)} />
          </Campo>
          <Campo label="Fibra (g)">
            <input className="field num" type="number" inputMode="decimal" value={fiber} onChange={(e) => setFiber(e.target.value)} />
          </Campo>
          <Campo label="Sódio (mg)">
            <input className="field num" type="number" inputMode="decimal" value={sodium} onChange={(e) => setSodium(e.target.value)} />
          </Campo>
        </div>

        <Campo label="Rendimento cru → cozido">
          <input
            className="field num"
            type="number"
            inputMode="decimal"
            placeholder="frango: 0,667"
            value={yieldF}
            onChange={(e) => setYieldF(e.target.value)}
          />
        </Campo>

        <div className="grid gap-2">
          <span className="fld-label">Porções caseiras</span>
          {portions.map((p, i) => (
            <div key={i} className="grid items-center gap-2" style={{ gridTemplateColumns: "1fr 96px auto" }}>
              <input
                className="field"
                placeholder="1 unid. média"
                value={p.label}
                aria-label={`rótulo da porção ${i + 1}`}
                onChange={(e) => setPortions((l) => l.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))}
              />
              <input
                className="field num"
                type="number"
                inputMode="decimal"
                placeholder="g"
                value={p.grams}
                aria-label={`gramas da porção ${i + 1}`}
                onChange={(e) => setPortions((l) => l.map((x, j) => (j === i ? { ...x, grams: e.target.value } : x)))}
              />
              <button
                className="btn btn-ghost btn-sm"
                aria-label={`tirar porção ${i + 1}`}
                onClick={() => setPortions((l) => l.filter((_, j) => j !== i))}
              >
                tirar
              </button>
            </div>
          ))}
          <button className="btn btn-sm" style={{ justifySelf: "start" }} onClick={() => setPortions((l) => [...l, { label: "", grams: "" }])}>
            + porção
          </button>
        </div>

        {save.isError && <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>{(save.error as Error).message}</p>}
      </div>
    </Sheet>
  );
}

function Campo({
  label,
  cor,
  children,
}: {
  label: string;
  cor?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="grid gap-1.5">
      <span style={{ fontSize: 13, fontWeight: 700, color: cor ?? "var(--ink-2)" }}>{label}</span>
      {children}
    </label>
  );
}
