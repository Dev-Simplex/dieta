/** Sessão inicial: dois passos que dão ao app a base para fazer a conta. Tudo mudável depois em Ajustes. */
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, post, put } from "../lib/api";
import type { CurrentGoal, GoalPeriod, Profile, SetupState, Slot, Targets } from "../lib/types";
import { grams as fmtGrams, kcal as fmtKcal, todayISO } from "../lib/format";
import { Segmented } from "../components/Segmented";
import { CountUp } from "../components/CountUp";
import { MACROS } from "../components/MacroMeters";
import { IconCheck, IconMinus, IconPlus } from "../lib/icons";

type SlotDraft = { id?: string; name: string; time: string };

const DEFAULT_SLOTS: SlotDraft[] = [
  { name: "Café da manhã", time: "06:00" },
  { name: "Pré-treino", time: "09:30" },
  { name: "Almoço", time: "12:00" },
  { name: "Lanche", time: "15:30" },
  { name: "Jantar", time: "19:00" },
  { name: "Ceia", time: "21:00" },
];

const FACTORS = [
  { value: "1.2", label: "parado" },
  { value: "1.375", label: "leve" },
  { value: "1.55", label: "moderado" },
  { value: "1.725", label: "intenso" },
  { value: "1.9", label: "muito intenso" },
];

type GoalDraft = {
  weight_kg: string;
  bmr_formula: "mifflin" | "harris" | "katch";
  body_fat_pct: string;
  activity_factor: string;
  adjustment_kcal: string;
  target_kcal_override: string;
  split_mode: "percent" | "g_per_kg";
  carb_pct: string;
  protein_pct: string;
  fat_pct: string;
  protein_g_per_kg: string;
  fat_g_per_kg: string;
  fiber_g: string;
  water_ml: string;
};

const numOrNull = (v: string) => (v.trim() === "" ? null : Number(v.replace(",", ".")));

function goalPayload(g: GoalDraft) {
  const percent = g.split_mode === "percent";
  return {
    weight_kg: numOrNull(g.weight_kg) ?? 0,
    bmr_formula: g.bmr_formula,
    body_fat_pct: g.bmr_formula === "katch" ? numOrNull(g.body_fat_pct) : null,
    activity_factor: numOrNull(g.activity_factor) ?? 1.2,
    adjustment_kcal: numOrNull(g.adjustment_kcal) ?? 0,
    adjustment_pct: 0,
    target_kcal_override: numOrNull(g.target_kcal_override),
    split_mode: g.split_mode,
    carb_pct: percent ? numOrNull(g.carb_pct) : null,
    protein_pct: percent ? numOrNull(g.protein_pct) : null,
    fat_pct: percent ? numOrNull(g.fat_pct) : null,
    protein_g_per_kg: percent ? null : numOrNull(g.protein_g_per_kg),
    fat_g_per_kg: percent ? null : numOrNull(g.fat_g_per_kg),
    fiber_g: numOrNull(g.fiber_g),
    water_ml: numOrNull(g.water_ml),
  };
}

const FORMULA_PT: Record<GoalDraft["bmr_formula"], string> = {
  mifflin: "Mifflin-St Jeor",
  harris: "Harris-Benedict revisada",
  katch: "Katch-McArdle",
};

export default function Onboarding() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const [step, setStep] = useState<1 | 2>(1);

  // passo 1
  const [sex, setSex] = useState<"male" | "female">("male");
  const [birth, setBirth] = useState("");
  const [height, setHeight] = useState("");
  const [slots, setSlots] = useState<SlotDraft[]>(DEFAULT_SLOTS);

  // passo 2
  const [goal, setGoal] = useState<GoalDraft>({
    weight_kg: "",
    bmr_formula: "mifflin",
    body_fat_pct: "",
    activity_factor: "1.55",
    adjustment_kcal: "0",
    target_kcal_override: "",
    split_mode: "percent",
    carb_pct: "40",
    protein_pct: "30",
    fat_pct: "30",
    protein_g_per_kg: "2",
    fat_g_per_kg: "1",
    fiber_g: "",
    water_ml: "",
  });
  const [detailsOpen, setDetailsOpen] = useState(false);

  // o que já existe: quem volta aqui para atualizar a base vê os valores de hoje, não campos vazios
  const existing = useQuery({ queryKey: ["slots"], queryFn: () => get<Slot[]>("/plan/slots") });
  useEffect(() => {
    if (existing.data && existing.data.length > 0) {
      setSlots(
        existing.data.map((s) => ({ id: s.id, name: s.name, time: s.default_time?.slice(0, 5) ?? "" })),
      );
    }
  }, [existing.data]);

  const profile = useQuery({
    queryKey: ["profile"],
    queryFn: () => get<Profile>("/profile"),
    retry: false,
  });
  useEffect(() => {
    if (!profile.data) return;
    setSex(profile.data.sex);
    setBirth(profile.data.birth_date);
    setHeight(String(profile.data.height_cm));
  }, [profile.data]);

  const current = useQuery({
    queryKey: ["goal-current"],
    queryFn: () => get<CurrentGoal>("/goals/current"),
    retry: false,
  });
  useEffect(() => {
    const p = current.data?.period;
    if (!p) return;
    setDetailsOpen(true);
    const txt = (v: number | null) => (v == null ? "" : String(v));
    setGoal((g) => ({
      ...g,
      weight_kg: txt(p.weight_kg),
      bmr_formula: p.bmr_formula,
      body_fat_pct: txt(p.body_fat_pct),
      activity_factor: String(p.activity_factor),
      adjustment_kcal: String(p.adjustment_kcal),
      target_kcal_override: txt(p.target_kcal_override),
      split_mode: p.split_mode,
      carb_pct: txt(p.carb_pct) || g.carb_pct,
      protein_pct: txt(p.protein_pct) || g.protein_pct,
      fat_pct: txt(p.fat_pct) || g.fat_pct,
      protein_g_per_kg: txt(p.protein_g_per_kg) || g.protein_g_per_kg,
      fat_g_per_kg: txt(p.fat_g_per_kg) || g.fat_g_per_kg,
      fiber_g: txt(p.fiber_g),
      water_ml: txt(p.water_ml),
    }));
  }, [current.data]);

  const saveProfile = useMutation({
    mutationFn: async () => {
      await put("/profile", {
        sex,
        birth_date: birth,
        height_cm: numOrNull(height),
      });
      const keep = slots.filter((s) => s.name.trim());
      for (const [i, s] of keep.entries()) {
        await post("/plan/slots", {
          name: s.name.trim(),
          position: i * 10,
          default_time: s.time || null,
        });
      }
      for (const old of existing.data ?? []) {
        if (!keep.some((s) => s.id === old.id)) await del(`/plan/slots/${old.id}`).catch(() => null);
      }
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["slots"] });
      qc.invalidateQueries({ queryKey: ["setup"] });
      setStep(2);
      window.scrollTo(0, 0);
    },
  });

  const payload = useMemo(() => goalPayload(goal), [goal]);
  const splitSum =
    goal.split_mode === "percent"
      ? (numOrNull(goal.carb_pct) ?? 0) + (numOrNull(goal.protein_pct) ?? 0) + (numOrNull(goal.fat_pct) ?? 0)
      : 100;
  const splitOk = Math.abs(splitSum - 100) < 0.5;
  const detailsHaveError = !splitOk || (goal.bmr_formula === "katch" && !numOrNull(goal.body_fat_pct));
  const showDetails = detailsOpen || detailsHaveError;
  const changeDetail = (change: Partial<GoalDraft>) => {
    setDetailsOpen(true);
    setGoal((current) => ({ ...current, ...change }));
  };

  const preview = useQuery({
    queryKey: ["goal-preview", JSON.stringify(payload)],
    queryFn: () => post<{ targets: Targets }>("/goals/preview", payload),
    enabled: step === 2 && !!payload.weight_kg && splitOk,
    retry: false,
  });

  const createGoal = useMutation({
    mutationFn: () => post<{ period: GoalPeriod }>("/goals", { starts_on: todayISO(), ...payload }),
    onSuccess: () => {
      // marca a base como pronta antes de sair: o portão do Shell lê este cache e,
      // se ele ainda disser "falta", devolve a pessoa para cá no meio do caminho.
      qc.setQueryData<SetupState>(["setup"], (old) =>
        old ? { ...old, has_profile: true, has_slots: true, has_goal: true, done: true } : old,
      );
      for (const key of ["goal-current", "goals", "diary", "history", "slots", "plan-days"]) {
        qc.invalidateQueries({ queryKey: [key] });
      }
      nav("/", { replace: true });
    },
  });

  // uma meta antiga pode ter um fator fora da régua (1,7, por exemplo): ele entra na
  // lista como "o seu", senão a pessoa não vê o próprio número em lugar nenhum
  const fatores = FACTORS.some((f) => f.value === goal.activity_factor)
    ? FACTORS
    : [...FACTORS, { value: goal.activity_factor, label: "o seu" }];

  const step1Ok = !!birth && !!numOrNull(height) && slots.some((s) => s.name.trim());
  const step2Ok = !!payload.weight_kg && splitOk;

  return (
    <div style={{ minHeight: "100dvh", background: "var(--ground)" }}>
      <header
        style={{
          background: "var(--brand-surface)",
          color: "var(--brand-surface-ink)",
          padding: "26px 20px 34px",
          borderRadius: "0 0 26px 26px",
        }}
      >
        <div className="mx-auto" style={{ maxWidth: 560 }}>
          <div className="flex items-center gap-2.5">
            {/* o coral da marca sobre o coral do topo some: a marca ganha um chip claro */}
            <span
              style={{
                display: "inline-flex",
                background: "var(--card)",
                borderRadius: 11,
                padding: 4,
              }}
            >
              <img src="/icon.svg" alt="" width={26} height={26} />
            </span>
            <span style={{ fontWeight: 800, fontSize: 17, letterSpacing: "-0.01em" }}>Dieta</span>
          </div>
          <h1 style={{ fontSize: 26, fontWeight: 800, lineHeight: 1.15, paddingTop: 14 }}>
            {step === 1 ? "Vamos montar sua base" : "Agora a sua meta"}
          </h1>
          <p style={{ fontWeight: 600, opacity: 0.92, paddingTop: 6, fontSize: 14.5 }}>
            {step === 1
              ? "Duas telas rápidas. Depois é só registrar — e tudo isso muda quando você quiser."
              : "O app calcula e mostra. Quem decide o número é você."}
          </p>
          <div className="flex items-center gap-2" style={{ paddingTop: 16 }}>
            {[1, 2].map((n) => (
              <span
                key={n}
                aria-hidden="true"
                style={{
                  height: 5,
                  borderRadius: 999,
                  flex: n === step ? "1 1 0" : "0 0 26px",
                  background: n <= step ? "var(--brand-surface-ink)" : "color-mix(in srgb, var(--brand-surface-ink) 34%, transparent)",
                  transition: "flex-basis .32s var(--ease)",
                }}
              />
            ))}
            <span style={{ fontSize: 12.5, fontWeight: 700, opacity: 0.92, paddingLeft: 4 }}>
              passo {step} de 2
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto px-4 pb-28" style={{ maxWidth: 560, marginTop: -18 }}>
        {step === 1 ? (
          <>
            <section className="card card-pad grid gap-4 enter" aria-label="quem é você">
              <div>
                <h2 style={{ fontSize: 17, fontWeight: 800 }}>Quem é você</h2>
                <p style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5, paddingTop: 2 }}>
                  É o que a fórmula da taxa metabólica precisa. Fica só aqui.
                </p>
              </div>

              <div className="grid gap-1.5">
                <span className="fld-label">Sexo (para a fórmula)</span>
                <Segmented
                  label="Sexo"
                  value={sex}
                  onChange={setSex}
                  options={[
                    { value: "male", label: "Masculino" },
                    { value: "female", label: "Feminino" },
                  ]}
                />
              </div>

              <div className="grid gap-3" style={{ gridTemplateColumns: "1fr 1fr" }}>
                <label className="grid gap-1.5">
                  <span className="fld-label">Nascimento</span>
                  <input
                    className="field num"
                    type="date"
                    value={birth}
                    onChange={(e) => setBirth(e.target.value)}
                  />
                </label>
                <label className="grid gap-1.5">
                  <span className="fld-label">Altura (cm)</span>
                  <input
                    className="field num"
                    type="number"
                    inputMode="decimal"
                    placeholder="184"
                    value={height}
                    onChange={(e) => setHeight(e.target.value)}
                  />
                </label>
              </div>
            </section>

            <section className="card mt-4 enter" aria-label="suas refeições">
              <div className="card-pad" style={{ paddingBottom: 6 }}>
                <h2 style={{ fontSize: 17, fontWeight: 800 }}>Suas refeições</h2>
                <p style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5, paddingTop: 2 }}>
                  São as faixas do seu dia. Deixe as que você usa e renomeie à vontade.
                </p>
              </div>
              <div className="px-4">
                {slots.map((s, i) => (
                  <div
                    key={i}
                    className="grid items-center gap-2 py-2"
                    style={{
                      gridTemplateColumns: "1fr 96px 38px",
                      borderTop: i === 0 ? "none" : "1px solid var(--line)",
                    }}
                  >
                    <input
                      className="field"
                      style={{ padding: "9px 11px" }}
                      value={s.name}
                      placeholder="Nome da refeição"
                      aria-label={`nome da refeição ${i + 1}`}
                      onChange={(e) =>
                        setSlots((list) => list.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))
                      }
                    />
                    <input
                      className="field num"
                      style={{ padding: "9px 8px", fontSize: 14 }}
                      type="time"
                      value={s.time}
                      aria-label={`horário da refeição ${i + 1}`}
                      onChange={(e) =>
                        setSlots((list) => list.map((x, j) => (j === i ? { ...x, time: e.target.value } : x)))
                      }
                    />
                    <button
                      className="btn btn-ghost btn-sm btn-pill"
                      aria-label={`tirar ${s.name || "refeição"}`}
                      onClick={() => setSlots((list) => list.filter((_, j) => j !== i))}
                    >
                      <IconMinus size={16} />
                    </button>
                  </div>
                ))}
              </div>
              <div className="card-pad" style={{ paddingTop: 10 }}>
                <button
                  className="btn btn-brand-ghost btn-sm"
                  onClick={() => setSlots((list) => [...list, { name: "", time: "" }])}
                >
                  <IconPlus size={16} /> outra refeição
                </button>
              </div>
            </section>

            {saveProfile.isError && (
              <p role="alert" className="pt-3" style={{ color: "var(--over)", fontWeight: 600 }}>
                {(saveProfile.error as Error).message}
              </p>
            )}

            <button
              className="btn btn-primary mt-4"
              style={{ width: "100%", minHeight: 52 }}
              disabled={!step1Ok || saveProfile.isPending}
              onClick={() => saveProfile.mutate()}
            >
              {saveProfile.isPending ? "Salvando…" : "Continuar"}
            </button>
          </>
        ) : (
          <>
            {/* o resultado primeiro: a meta cresce enquanto os campos abaixo mudam */}
            <section className="card card-pad enter" aria-label="a meta que vai valer">
              <div className="flex items-baseline justify-between">
                <h2 style={{ fontSize: 17, fontWeight: 800 }}>Sua meta do dia</h2>
                <span className="pill pill-brand">{FORMULA_PT[goal.bmr_formula]}</span>
              </div>
              {preview.data ? (
                <>
                  <div className="flex items-baseline gap-2" style={{ paddingTop: 10 }}>
                    <CountUp
                      value={preview.data.targets.kcal}
                      format={(n) => fmtKcal(n)}
                      className="num"
                      style={{ fontSize: 42, fontWeight: 800, lineHeight: 1, letterSpacing: "-0.02em" }}
                    />
                    <span style={{ fontSize: 16, fontWeight: 700, color: "var(--ink-2)" }}>kcal</span>
                  </div>
                  <div
                    className="grid gap-2"
                    style={{ gridTemplateColumns: "repeat(3, 1fr)", paddingTop: 14 }}
                  >
                    {MACROS.map((m) => (
                      <div
                        key={m.key}
                        style={{ background: "var(--card-2)", borderRadius: 14, padding: "9px 10px" }}
                      >
                        <div style={{ fontSize: 11.5, fontWeight: 800, color: `var(${m.texto})` }}>
                          {m.nome}
                        </div>
                        <div className="num" style={{ fontSize: 17, fontWeight: 800, paddingTop: 2 }}>
                          {fmtGrams(preview.data.targets[m.key])}{" "}
                          <span style={{ fontSize: 12, color: "var(--ink-3)" }}>g</span>
                        </div>
                      </div>
                    ))}
                  </div>
                  <div
                    className="grid gap-1 mt-3"
                    style={{ borderTop: "1px solid var(--line)", paddingTop: 10 }}
                  >
                    <Linha
                      label="Taxa metabólica (TMB)"
                      value={`${fmtKcal(preview.data.targets.bmr)} kcal`}
                    />
                    <Linha
                      label={`Com atividade ${goal.activity_factor.replace(".", ",")}`}
                      value={`${fmtKcal(preview.data.targets.tdee)} kcal`}
                    />
                    <Linha
                      label="A fórmula dá"
                      value={`${fmtKcal(preview.data.targets.computed_kcal)} kcal`}
                    />
                    {payload.target_kcal_override != null && (
                      <Linha label="Meta escrita por você" value="vale acima da fórmula" />
                    )}
                  </div>
                </>
              ) : preview.isError ? (
                <p role="alert" className="pt-2" style={{ color: "var(--over)", fontWeight: 600, fontSize: 13.5 }}>
                  {(preview.error as Error).message}
                </p>
              ) : (
                <div className="grid gap-2" style={{ paddingTop: 12 }}>
                  <div className="skeleton" style={{ height: 42, width: "60%" }} />
                  <div className="skeleton" style={{ height: 52 }} />
                  <p style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5 }}>
                    Preencha o peso abaixo e o número aparece aqui.
                  </p>
                </div>
              )}
            </section>

            <section className="card card-pad mt-4 grid gap-4 enter" aria-label="peso e fator de atividade">
              <label className="grid gap-1.5">
                <span className="fld-label">Peso de hoje (kg)</span>
                <input
                  className="field num"
                  type="number"
                  inputMode="decimal"
                  placeholder="105"
                  value={goal.weight_kg}
                  onChange={(e) => setGoal({ ...goal, weight_kg: e.target.value })}
                />
              </label>
              <div className="grid gap-2">
                <span className="fld-label">Fator de atividade</span>
                <div className="flex flex-wrap gap-2">
                  {fatores.map((f) => (
                    <button
                      key={f.value}
                      className={`btn btn-sm btn-pill${goal.activity_factor === f.value ? " btn-primary" : ""}`}
                      onClick={() => setGoal({ ...goal, activity_factor: f.value })}
                    >
                      {f.label} <span className="num">{f.value.replace(".", ",")}</span>
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <p style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5 }}>
                  O resto já vem pronto. Você pode mudar agora ou depois, em Ajustes.
                </p>
                <button
                  type="button"
                  className="btn btn-brand-ghost mt-2"
                  style={{ minHeight: 44 }}
                  aria-expanded={showDetails}
                  aria-controls="goal-details"
                  onClick={() => setDetailsOpen(detailsHaveError || !showDetails)}
                >
                  Ajustar detalhes
                </button>
              </div>
            </section>

            <div id="goal-details" hidden={!showDetails}>
              <section className="card card-pad mt-4 grid gap-4 enter" aria-label="ajustes da meta">
                <label className="grid gap-1.5">
                  <span className="fld-label">Ajuste (kcal)</span>
                  <input
                    className="field num"
                    type="number"
                    inputMode="numeric"
                    value={goal.adjustment_kcal}
                    onChange={(e) => setGoal({ ...goal, adjustment_kcal: e.target.value })}
                  />
                </label>
                <div className="grid gap-1.5">
                  <span className="fld-label">Fórmula da TMB</span>
                  <Segmented
                    label="Fórmula da taxa metabólica"
                    value={goal.bmr_formula}
                    onChange={(v) => changeDetail({ bmr_formula: v })}
                    options={[
                      { value: "mifflin", label: "Mifflin" },
                      { value: "harris", label: "Harris" },
                      { value: "katch", label: "Katch" },
                    ]}
                  />
                </div>
                {goal.bmr_formula === "katch" && (
                  <label className="grid gap-1.5 enter">
                    <span className="fld-label">% de gordura (a Katch exige)</span>
                    <input
                      className="field num"
                      type="number"
                      inputMode="decimal"
                      placeholder="22"
                      value={goal.body_fat_pct}
                      onChange={(e) => changeDetail({ body_fat_pct: e.target.value })}
                    />
                  </label>
                )}
              </section>

              <section className="card card-pad mt-4 grid gap-4 enter" aria-label="divisão dos macros">
              <div className="grid gap-1.5">
                <span className="fld-label">Divisão dos macros</span>
                <Segmented
                  label="Divisão dos macros"
                  value={goal.split_mode}
                  onChange={(v) => changeDetail({ split_mode: v })}
                  options={[
                    { value: "percent", label: "Percentual" },
                    { value: "g_per_kg", label: "g por kg" },
                  ]}
                />
              </div>

              {goal.split_mode === "percent" ? (
                <>
                  <div className="grid gap-2.5" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
                    {(["carb_pct", "protein_pct", "fat_pct"] as const).map((k, i) => (
                      <label key={k} className="grid gap-1.5">
                        <span className="fld-label" style={{ color: `var(${MACROS[i].texto})` }}>
                          {["Carbo %", "Proteína %", "Gordura %"][i]}
                        </span>
                        <input
                          className="field num"
                          type="number"
                          inputMode="decimal"
                          value={goal[k]}
                          onChange={(e) => changeDetail({ [k]: e.target.value })}
                        />
                      </label>
                    ))}
                  </div>
                  <div className="flex items-center justify-between">
                    <span style={{ fontWeight: 700, color: "var(--ink-2)", fontSize: 13.5 }}>
                      Tem que somar 100
                    </span>
                    <span className={`pill ${splitOk ? "pill-ok" : "pill-over"}`}>
                      {splitOk && <IconCheck size={14} />}
                      <span className="num">{fmtGrams(splitSum)} %</span>
                    </span>
                  </div>
                </>
              ) : (
                <div className="grid gap-3" style={{ gridTemplateColumns: "1fr 1fr" }}>
                  <label className="grid gap-1.5">
                    <span className="fld-label" style={{ color: "var(--protein-text)" }}>
                      Proteína g/kg
                    </span>
                    <input
                      className="field num"
                      type="number"
                      inputMode="decimal"
                      value={goal.protein_g_per_kg}
                      onChange={(e) => setGoal({ ...goal, protein_g_per_kg: e.target.value })}
                    />
                  </label>
                  <label className="grid gap-1.5">
                    <span className="fld-label" style={{ color: "var(--fat-text)" }}>
                      Gordura g/kg
                    </span>
                    <input
                      className="field num"
                      type="number"
                      inputMode="decimal"
                      value={goal.fat_g_per_kg}
                      onChange={(e) => setGoal({ ...goal, fat_g_per_kg: e.target.value })}
                    />
                  </label>
                </div>
              )}

              <div className="grid gap-3" style={{ gridTemplateColumns: "1fr 1fr" }}>
                <label className="grid gap-1.5">
                  <span className="fld-label">Fibra (g)</span>
                  <input
                    className="field num"
                    type="number"
                    inputMode="decimal"
                    placeholder="opcional"
                    value={goal.fiber_g}
                    onChange={(e) => setGoal({ ...goal, fiber_g: e.target.value })}
                  />
                </label>
                <label className="grid gap-1.5">
                  <span className="fld-label">Água (ml)</span>
                  <input
                    className="field num"
                    type="number"
                    inputMode="numeric"
                    placeholder="opcional"
                    value={goal.water_ml}
                    onChange={(e) => setGoal({ ...goal, water_ml: e.target.value })}
                  />
                </label>
              </div>

              <label className="grid gap-1.5" style={{ borderTop: "1px solid var(--line)", paddingTop: 14 }}>
                <span className="fld-label">Prefere escrever a meta? (kcal)</span>
                <input
                  className="field num"
                  type="number"
                  inputMode="decimal"
                  placeholder="vazio = o que a fórmula dá"
                  value={goal.target_kcal_override}
                  onChange={(e) => setGoal({ ...goal, target_kcal_override: e.target.value })}
                />
              </label>
              </section>
            </div>

            {createGoal.isError && (
              <p role="alert" className="pt-3" style={{ color: "var(--over)", fontWeight: 600 }}>
                {(createGoal.error as Error).message}
              </p>
            )}

            <div className="grid gap-2 mt-4" style={{ gridTemplateColumns: "auto 1fr" }}>
              <button className="btn" style={{ minHeight: 52 }} onClick={() => setStep(1)}>
                Voltar
              </button>
              <button
                className="btn btn-primary"
                style={{ minHeight: 52 }}
                disabled={!step2Ok || createGoal.isPending}
                onClick={() => createGoal.mutate()}
              >
                {createGoal.isPending ? "Criando…" : "Começar"}
              </button>
            </div>
          </>
        )}
      </main>
    </div>
  );
}

function Linha({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 13.5 }}>{label}</span>
      <span className="num" style={{ fontWeight: 700, fontSize: 13.5 }}>
        {value}
      </span>
    </div>
  );
}
