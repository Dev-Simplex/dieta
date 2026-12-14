/** Plano: dias-modelo, semana-padrão e a troca por equivalência de grupo. */
import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, post, put } from "../lib/api";
import type { CurrentGoal, Food, PlanDay, PlanSlot, Slot, Substitutes, Week } from "../lib/types";
import { grams as fmtGrams, kcal as fmtKcal, signed, todayISO } from "../lib/format";
import { ScreenHeader } from "../components/ScreenHeader";
import { Sheet } from "../components/Sheet";
import { SlotPicker } from "../components/SlotPicker";
import { FoodResults, FoodSearchField, useFoodSearch } from "../components/FoodSearch";
import { GramsStepper } from "../components/GramsStepper";
import { CampoNumero } from "../components/CampoNumero";
import { MACROS } from "../components/MacroMeters";
import { PreparoSheet } from "../components/Preparo";
import { IconChevronLeft, IconPlusCircle } from "../lib/icons";

const WEEKDAYS = ["D", "S", "T", "Q", "Q", "S", "S"];
const WEEKDAY_NAMES = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];

type Row = { key: string; slot_id: string; food_id: string | null; recipe_id: string | null; grams: number };

function rowsOf(day: PlanDay): Row[] {
  return day.slots.flatMap((s) =>
    s.items.map((i) => ({
      key: i.id,
      slot_id: s.id,
      food_id: i.food_id,
      recipe_id: i.recipe_id,
      grams: i.grams,
    })),
  );
}
const payloadOf = (rows: Row[]) =>
  rows.map(({ slot_id, food_id, recipe_id, grams }) => ({ slot_id, food_id, recipe_id, grams }));

export default function Plan() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [openItem, setOpenItem] = useState<string | null>(null);
  const [swapFor, setSwapFor] = useState<string | null>(null);
  const [addTo, setAddTo] = useState<string | null>(null);
  const [newDay, setNewDay] = useState(false);
  const [preparo, setPreparo] = useState(false);
  const [weekday, setWeekday] = useState<number | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [actionSlot, setActionSlot] = useState<HTMLElement | null>(null);
  useEffect(() => setActionSlot(document.getElementById("action-slot")), []);

  const days = useQuery({ queryKey: ["plan-days"], queryFn: () => get<PlanDay[]>("/plan/days") });
  const slots = useQuery({ queryKey: ["slots"], queryFn: () => get<Slot[]>("/plan/slots") });
  const week = useQuery({ queryKey: ["plan-week"], queryFn: () => get<Week>("/plan/week") });
  const goal = useQuery({
    queryKey: ["goal-current"],
    queryFn: () => get<CurrentGoal>("/goals/current"),
    retry: false,
  });

  const day = useMemo(
    () => days.data?.find((d) => d.id === selectedId) ?? days.data?.[0] ?? null,
    [days.data, selectedId],
  );

  const saveItems = useMutation({
    mutationFn: ({ dayId, rows }: { dayId: string; rows: Row[] }) =>
      put<PlanDay>(`/plan/days/${dayId}/items`, payloadOf(rows)),
    onSuccess: (updated) =>
      qc.setQueryData<PlanDay[]>(["plan-days"], (old) => old?.map((d) => (d.id === updated.id ? updated : d))),
  });

  const assign = useMutation({
    mutationFn: (payload: Record<string, string | null>) => put("/plan/week", { assignments: payload }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["plan-week"] });
      setWeekday(null);
    },
  });

  const createDay = useMutation({
    mutationFn: async ({ name, copyFrom }: { name: string; copyFrom: PlanDay | null }) => {
      const created = await post<PlanDay>("/plan/days", { name });
      if (copyFrom && copyFrom.slots.some((s) => s.items.length > 0)) {
        return put<PlanDay>(`/plan/days/${created.id}/items`, payloadOf(rowsOf(copyFrom)));
      }
      return created;
    },
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ["plan-days"] });
      setSelectedId(created.id);
      setNewDay(false);
    },
  });

  const applyToday = useMutation({
    mutationFn: (planDayId: string) => post(`/diary/${todayISO()}/open`, { plan_day_id: planDayId }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["diary"] });
      nav("/");
    },
    onError: (e: Error) => setNote(e.message),
  });

  const send = (rows: Row[]) => day && saveItems.mutate({ dayId: day.id, rows });
  const busy = saveItems.isPending;
  const delta = goal.data && day ? goal.data.targets.kcal - day.total.kcal : null;

  return (
    <>
      <ScreenHeader title="Plano" sub="dias-modelo e semana-padrão" />

      <main className="mx-auto px-4 pb-36" style={{ maxWidth: 560, marginTop: -14 }}>
        {/* semana-padrão */}
        <section className="card card-pad enter" aria-label="semana-padrão">
          <div className="flex items-baseline justify-between pb-2.5">
            <h2 style={{ fontSize: 16, fontWeight: 800 }}>Semana-padrão</h2>
            <span style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-3)" }}>abrir o dia aplica sozinho</span>
          </div>
          <div className="grid gap-1.5" style={{ gridTemplateColumns: "repeat(7, 1fr)" }}>
            {WEEKDAYS.map((letra, wd) => {
              const a = week.data?.assignments[String(wd)] ?? null;
              const on = weekday === wd;
              return (
                <button
                  key={wd}
                  aria-label={`${WEEKDAY_NAMES[wd]}: ${a ? a.name : "sem dia-modelo"}`}
                  aria-pressed={on}
                  style={{
                    borderRadius: 14,
                    padding: "9px 0 7px",
                    background: on ? "var(--brand)" : a ? "var(--brand-wash)" : "var(--card-2)",
                    color: on ? "var(--brand-ink)" : a ? "var(--brand-strong)" : "var(--ink-3)",
                    textAlign: "center",
                  }}
                  onClick={() => setWeekday(on ? null : wd)}
                >
                  <span style={{ display: "block", fontWeight: 800, fontSize: 14 }}>{letra}</span>
                  <span style={{ display: "block", fontSize: 11, fontWeight: 700 }}>
                    {a ? a.name.replace(/^Dia\s+/, "") : "·"}
                  </span>
                </button>
              );
            })}
          </div>
          {weekday !== null && (
            <div className="grid gap-2 pt-3 enter">
              <span className="fld-label">
                {WEEKDAY_NAMES[weekday]} usa
              </span>
              <div className="flex flex-wrap gap-2">
                {(days.data ?? []).map((d) => (
                  <button
                    key={d.id}
                    className={`btn btn-sm btn-pill${week.data?.assignments[String(weekday)]?.plan_day_id === d.id ? " btn-primary" : ""}`}
                    disabled={assign.isPending}
                    onClick={() => assign.mutate({ [String(weekday)]: d.id })}
                  >
                    {d.name}
                  </button>
                ))}
                <button
                  className="btn btn-ghost btn-sm btn-pill"
                  disabled={assign.isPending}
                  onClick={() => assign.mutate({ [String(weekday)]: null })}
                >
                  sem plano
                </button>
              </div>
            </div>
          )}
        </section>

        {/* dias-modelo */}
        <section className="card card-pad mt-4 enter" aria-label="dias-modelo">
          <div className="flex items-baseline justify-between pb-2.5">
            <h2 style={{ fontSize: 16, fontWeight: 800 }}>Dias-modelo</h2>
            <button className="btn btn-brand-ghost btn-sm" onClick={() => setNewDay(true)}>
              + novo
            </button>
          </div>
          {days.isPending ? (
            <div className="skeleton" style={{ height: 40 }} />
          ) : days.data && days.data.length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {days.data.map((d) => (
                <button
                  key={d.id}
                  className={`btn btn-sm btn-pill${d.id === day?.id ? " btn-primary" : ""}`}
                  onClick={() => {
                    setSelectedId(d.id);
                    setOpenItem(null);
                    setSwapFor(null);
                  }}
                >
                  {d.name} · <span className="num">{fmtKcal(d.total.kcal)}</span>
                </button>
              ))}
            </div>
          ) : (
            <p style={{ color: "var(--ink-2)", fontWeight: 600 }}>
              Nenhum dia-modelo ainda. Crie um e monte as refeições; a semana passa a aplicá-lo sozinha.
            </p>
          )}
        </section>

        {/* o dia escolhido */}
        {day && (
          <section className="card mt-4 enter" aria-label={`dia-modelo ${day.name}`}>
            <div className="card-pad" style={{ paddingBottom: 12 }}>
              <div className="flex items-end justify-between gap-3">
                <div>
                  <h2 style={{ fontSize: 18, fontWeight: 800 }}>{day.name}</h2>
                  <div className="food-macros pt-1">
                    {MACROS.map((m) => (
                      <span key={m.key} style={{ color: `var(${m.texto})` }}>
                        {m.nome.slice(0, 4)} <span className="num">{fmtGrams(day.total[m.key])}</span> g
                      </span>
                    ))}
                  </div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <div className="num" style={{ fontSize: 22, fontWeight: 800 }}>
                    {fmtKcal(day.total.kcal)}
                  </div>
                  {delta !== null &&
                    (delta < 0 ? (
                      <span className="pill pill-over num">passa {fmtKcal(-delta)} kcal</span>
                    ) : (
                      <span className="pill num">faltam {fmtKcal(delta)} kcal</span>
                    ))}
                </div>
              </div>
            </div>

            {day.slots.map((slot) => (
              <PlanSlotRows
                key={slot.id}
                slot={slot}
                busy={busy}
                openItem={openItem}
                swapFor={swapFor}
                onToggleItem={(id) => {
                  setOpenItem((x) => (x === id ? null : id));
                  setSwapFor(null);
                }}
                onSwapFor={(id) => setSwapFor((x) => (x === id ? null : id))}
                onGrams={(key, g) => send(rowsOf(day).map((r) => (r.key === key ? { ...r, grams: g } : r)))}
                onRemove={(key) => {
                  setOpenItem(null);
                  send(rowsOf(day).filter((r) => r.key !== key));
                }}
                onSwap={(key, foodId, g) => {
                  setOpenItem(null);
                  setSwapFor(null);
                  send(rowsOf(day).map((r) => (r.key === key ? { ...r, food_id: foodId, grams: g } : r)));
                }}
                onAdd={() => setAddTo(slot.id)}
              />
            ))}

            {saveItems.isError && (
              <p role="alert" className="px-4 pb-2" style={{ color: "var(--over)", fontWeight: 600 }}>
                {(saveItems.error as Error).message}
              </p>
            )}

            <div className="grid gap-2 px-4 pb-4" style={{ gridTemplateColumns: "1fr 1fr" }}>
              <button
                className="btn"
                disabled={applyToday.isPending}
                onClick={() => {
                  setNote(null);
                  applyToday.mutate(day.id);
                }}
              >
                Aplicar a hoje
              </button>
              <button className="btn" onClick={() => setNewDay(true)}>
                Duplicar
              </button>
            </div>
            {note && (
              <p className="px-4 pb-4" style={{ fontSize: 13.5, color: "var(--ink-2)", fontWeight: 600 }}>
                {note}
              </p>
            )}
          </section>
        )}
        {/* preparo: nasce da semana-padrão, por isso mora aqui e não numa aba nova */}
        <section className="card card-pad mt-4 enter" aria-label="preparo e compras">
          <div className="flex items-center justify-between gap-3">
            <div className="min-w-0">
              <h2 style={{ fontSize: 16, fontWeight: 800 }}>Preparo e compras</h2>
              <p style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5, paddingTop: 2 }}>
                Quanto cozinhar da semana inteira, e a feira com check.
              </p>
            </div>
            <button className="btn btn-sm" onClick={() => setPreparo(true)}>
              Abrir
            </button>
          </div>
        </section>
      </main>

      {preparo && <PreparoSheet onClose={() => setPreparo(false)} />}

      {day && slots.data && actionSlot &&
        createPortal(
          <button
            className="btn btn-primary"
            style={{ minHeight: 48 }}
            onClick={() => setAddTo(day.slots[0]?.id ?? slots.data![0].id)}
          >
            <IconPlusCircle size={20} /> Alimento no plano
          </button>,
          actionSlot,
        )}

      {addTo && day && slots.data && (
        <PlanItemSheet
          dayName={day.name}
          slots={slots.data}
          initialSlotId={addTo}
          busy={busy}
          onClose={() => setAddTo(null)}
          onAdd={(slotId, food, g) => {
            send([
              ...rowsOf(day),
              { key: `novo-${Date.now()}`, slot_id: slotId, food_id: food.id, recipe_id: null, grams: g },
            ]);
            setAddTo(null);
          }}
        />
      )}

      {newDay && (
        <NewPlanDaySheet
          days={days.data ?? []}
          current={day}
          busy={createDay.isPending}
          error={createDay.isError ? (createDay.error as Error).message : null}
          onClose={() => setNewDay(false)}
          onCreate={(name, copyFrom) => createDay.mutate({ name, copyFrom })}
        />
      )}
    </>
  );
}

function PlanSlotRows({
  slot,
  busy,
  openItem,
  swapFor,
  onToggleItem,
  onSwapFor,
  onGrams,
  onRemove,
  onSwap,
  onAdd,
}: {
  slot: PlanSlot;
  busy: boolean;
  openItem: string | null;
  swapFor: string | null;
  onToggleItem: (id: string) => void;
  onSwapFor: (id: string) => void;
  onGrams: (key: string, grams: number) => void;
  onRemove: (key: string) => void;
  onSwap: (key: string, foodId: string, grams: number) => void;
  onAdd: () => void;
}) {
  return (
    <div className="px-4 pb-1" style={{ borderTop: "1px solid var(--line)" }}>
      <div className="flex items-center justify-between gap-3 pt-3 pb-1">
        <h3 style={{ fontSize: 15, fontWeight: 800 }}>{slot.name}</h3>
        <div className="flex items-center gap-2">
          <span className="num" style={{ fontWeight: 800 }}>
            {fmtKcal(slot.total.kcal)}
          </span>
          <button className="btn btn-ghost btn-sm btn-pill" aria-label={`adicionar em ${slot.name}`} onClick={onAdd}>
            <IconPlusCircle size={18} />
          </button>
        </div>
      </div>
      {slot.items.length === 0 && (
        <p className="pb-2.5" style={{ color: "var(--ink-3)", fontWeight: 600, fontSize: 13.5 }}>
          Nada no plano.
        </p>
      )}
      {slot.items.map((item) => (
        <div key={item.id} style={{ background: openItem === item.id ? "var(--card-2)" : undefined, borderRadius: 12, margin: "0 -6px", padding: "0 6px" }}>
          <button
            className="food-row w-full text-left"
            style={{ alignItems: "center" }}
            aria-expanded={openItem === item.id}
            onClick={() => onToggleItem(item.id)}
          >
            <span className="min-w-0">
              <span className="food-name block truncate">{item.name}</span>
              <span className="food-sub num">{fmtGrams(item.grams)} g</span>
            </span>
            <span className="num food-kcal">{fmtKcal(item.nutrients.kcal)}</span>
          </button>
          {openItem === item.id && (
            <PlanItemActions
              item={item}
              busy={busy}
              showSwap={swapFor === item.id}
              onSwapFor={() => onSwapFor(item.id)}
              onGrams={(g) => onGrams(item.id, g)}
              onRemove={() => onRemove(item.id)}
              onSwap={(foodId, g) => onSwap(item.id, foodId, g)}
            />
          )}
        </div>
      ))}
    </div>
  );
}

function PlanItemActions({
  item,
  busy,
  showSwap,
  onSwapFor,
  onGrams,
  onRemove,
  onSwap,
}: {
  item: PlanSlot["items"][number];
  busy: boolean;
  showSwap: boolean;
  onSwapFor: () => void;
  onGrams: (grams: number) => void;
  onRemove: () => void;
  onSwap: (foodId: string, grams: number) => void;
}) {
  const [g, setG] = useState(item.grams);
  useEffect(() => setG(item.grams), [item.grams]);

  const swaps = useQuery({
    queryKey: ["substitutes", item.food_id, item.grams],
    queryFn: () => get<Substitutes>(`/foods/${item.food_id}/substitutes?grams=${item.grams}`),
    enabled: showSwap && !!item.food_id,
  });

  const macroPT = (m: string) => (m === "carb" ? "o carboidrato" : m === "protein" ? "a proteína" : "a gordura");

  return (
    <div className="grid gap-2.5 pb-3">
      <div className="flex items-center gap-2 flex-wrap">
        <CampoNumero
          className="field num"
          style={{ width: 104, padding: "8px 10px" }}
          value={g}
          aria-label="gramas"
          onChange={setG}
        />
        <button className="btn btn-sm" disabled={busy || g === item.grams} onClick={() => onGrams(g)}>
          Salvar
        </button>
        <button className="btn btn-sm" disabled={!item.food_id} onClick={onSwapFor}>
          Trocar por…
        </button>
        <button className="btn btn-danger btn-sm" disabled={busy} onClick={onRemove}>
          tirar
        </button>
      </div>

      {showSwap && (
        <div className="grid gap-1">
          {swaps.isPending && <div className="skeleton" style={{ height: 36 }} />}
          {swaps.data && !swaps.data.group && (
            <p style={{ fontSize: 13.5, color: "var(--ink-2)", fontWeight: 600 }}>
              Este alimento não está num grupo de substituição. Defina o grupo em Alimentos para trocar por
              equivalência.
            </p>
          )}
          {swaps.data?.group && (
            <>
              <div className="pill pill-brand" style={{ justifySelf: "start" }}>
                {swaps.data.group.name} · mantém {macroPT(swaps.data.group.reference_macro)}
              </div>
              {swaps.data.items.length === 0 && (
                <p style={{ fontSize: 13.5, color: "var(--ink-2)", fontWeight: 600 }}>Sem candidatos no grupo.</p>
              )}
              {swaps.data.items.map((s) => (
                <button
                  key={s.food.id}
                  className="food-row w-full text-left"
                  style={{ alignItems: "center" }}
                  disabled={busy}
                  onClick={() => onSwap(s.food.id, s.grams)}
                >
                  <span className="min-w-0 food-name truncate" style={{ fontWeight: 600 }}>
                    {s.food.name}
                  </span>
                  <span style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                    <span className="num" style={{ fontWeight: 800 }}>
                      {fmtGrams(s.grams)} g
                    </span>
                    <span className="num block" style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-3)" }}>
                      {signed(s.delta.kcal)} kcal
                    </span>
                  </span>
                </button>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}

function PlanItemSheet({
  dayName,
  slots,
  initialSlotId,
  busy,
  onClose,
  onAdd,
}: {
  dayName: string;
  slots: Slot[];
  initialSlotId: string;
  busy: boolean;
  onClose: () => void;
  onAdd: (slotId: string, food: Food, grams: number) => void;
}) {
  const [slotId, setSlotId] = useState(initialSlotId);
  const [food, setFood] = useState<Food | null>(null);
  const [grams, setGrams] = useState(100);
  const search = useFoodSearch(!food);

  const porcao = food
    ? {
        kcal: (food.kcal * grams) / 100,
        carb_g: (food.carb_g * grams) / 100,
        protein_g: (food.protein_g * grams) / 100,
        fat_g: (food.fat_g * grams) / 100,
      }
    : null;

  return (
    <Sheet
      title={food ? food.name : "Alimento no plano"}
      subtitle={food ? "quanto vai no plano?" : `${dayName} · busca em três camadas`}
      onClose={onClose}
      footer={
        food && (
          <button
            className="btn btn-primary"
            style={{ minHeight: 50 }}
            disabled={grams <= 0 || busy}
            onClick={() => onAdd(slotId, food, grams)}
          >
            Pôr no plano
          </button>
        )
      }
    >
      <div className="px-5 pb-3">
        <SlotPicker slots={slots} value={slotId} onChange={setSlotId} />
      </div>
      {!food ? (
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
                setFood(f);
                setGrams(100);
              }}
            />
          </div>
        </>
      ) : (
        <div className="overflow-y-auto px-5 pb-6 grid gap-4">
          <button className="btn btn-ghost btn-sm" style={{ justifySelf: "start", paddingLeft: 8 }} onClick={() => setFood(null)}>
            <IconChevronLeft size={17} /> outro alimento
          </button>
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
                    {m.nome.slice(0, 4)} <span className="num">{fmtGrams(porcao[m.key], 1)} g</span>
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </Sheet>
  );
}

function NewPlanDaySheet({
  days,
  current,
  busy,
  error,
  onClose,
  onCreate,
}: {
  days: PlanDay[];
  current: PlanDay | null;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onCreate: (name: string, copyFrom: PlanDay | null) => void;
}) {
  const [name, setName] = useState("");
  const [copyId, setCopyId] = useState<string | null>(current?.id ?? null);
  const copyFrom = days.find((d) => d.id === copyId) ?? null;

  return (
    <Sheet
      title="Novo dia-modelo"
      subtitle="um dia inteiro de refeições que a semana aplica"
      onClose={onClose}
      footer={
        <button
          className="btn btn-primary"
          style={{ minHeight: 50 }}
          disabled={!name.trim() || busy}
          onClick={() => onCreate(name.trim(), copyFrom)}
        >
          Criar
        </button>
      }
    >
      <div className="px-5 pb-4 grid gap-4">
        <label className="grid gap-1.5">
          <span className="fld-label">Nome</span>
          <input
            className="field"
            value={name}
            placeholder="Dia C, Treino, Domingo…"
            onChange={(e) => setName(e.target.value)}
            autoFocus
          />
        </label>
        <div className="grid gap-2">
          <span className="fld-label">Copiar de</span>
          <div className="flex flex-wrap gap-2">
            {days.map((d) => (
              <button
                key={d.id}
                className={`btn btn-sm btn-pill${copyId === d.id ? " btn-primary" : ""}`}
                onClick={() => setCopyId(d.id)}
              >
                {d.name}
              </button>
            ))}
            <button
              className={`btn btn-sm btn-pill${copyId === null ? " btn-primary" : ""}`}
              onClick={() => setCopyId(null)}
            >
              começar vazio
            </button>
          </div>
        </div>
        {error && <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>{error}</p>}
      </div>
    </Sheet>
  );
}
