/** Ajustes: perfil, refeições, meta e conta. A pessoa define; o app calcula e mostra a fórmula ao lado. */
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, patch, post, put } from "../lib/api";
import type { CurrentGoal, GoalPeriod, Profile, Slot, Targets } from "../lib/types";
import { fullDate, grams as fmtGrams, kcal as fmtKcal, todayISO } from "../lib/format";
import { ScreenHeader } from "../components/ScreenHeader";
import { Sheet } from "../components/Sheet";
import { Segmented } from "../components/Segmented";
import { MACROS } from "../components/MacroMeters";
import { useAuth } from "../lib/auth";
import { IconChevronRight, IconPlusCircle } from "../lib/icons";
import { Agentes } from "../components/Agentes";

const FORMULA_PT: Record<GoalPeriod["bmr_formula"], string> = {
  mifflin: "Mifflin-St Jeor",
  harris: "Harris-Benedict revisada",
  katch: "Katch-McArdle",
};

/** A régua de atividade, a mesma da sessão inicial. */
const FATORES: [string, string][] = [
  ["1.2", "parado"],
  ["1.375", "leve"],
  ["1.55", "moderado"],
  ["1.725", "intenso"],
  ["1.9", "muito intenso"],
];

function Line({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div
      className="flex items-baseline justify-between gap-3 py-2"
      style={{ borderTop: "1px solid var(--line)" }}
    >
      <span style={{ color: strong ? "var(--ink)" : "var(--ink-2)", fontWeight: strong ? 800 : 600 }}>
        {label}
      </span>
      <span className="num" style={{ fontWeight: strong ? 800 : 700, fontSize: strong ? 16 : 14.5 }}>
        {value}
      </span>
    </div>
  );
}

function CardHead({ title, action, onAction }: { title: string; action?: string; onAction?: () => void }) {
  return (
    <div className="flex items-center justify-between gap-3 pb-1">
      <h2 style={{ fontSize: 16, fontWeight: 800 }}>{title}</h2>
      {action && (
        <button className="btn btn-brand-ghost btn-sm" onClick={onAction}>
          {action}
        </button>
      )}
    </div>
  );
}

export default function Settings() {
  const { user, logout } = useAuth();
  const [deleting, setDeleting] = useState(false);
  const [editProfile, setEditProfile] = useState(false);
  const [newGoal, setNewGoal] = useState(false);
  const [changePw, setChangePw] = useState(false);
  const [actionSlot, setActionSlot] = useState<HTMLElement | null>(null);
  useEffect(() => setActionSlot(document.getElementById("action-slot")), []);

  const profile = useQuery({ queryKey: ["profile"], queryFn: () => get<Profile>("/profile"), retry: false });
  const current = useQuery({
    queryKey: ["goal-current"],
    queryFn: () => get<CurrentGoal>("/goals/current"),
    retry: false,
  });
  const history = useQuery({ queryKey: ["goals"], queryFn: () => get<GoalPeriod[]>("/goals") });

  const t: Targets | undefined = current.data?.targets;
  const p = current.data?.period;

  return (
    <>
      <ScreenHeader title="Ajustes" sub="perfil, refeições e metas" />

      <main className="mx-auto px-4 pb-36" style={{ maxWidth: 560, marginTop: -14 }}>
        {/* meta de hoje, com a cadeia da fórmula */}
        <section className="card card-pad enter" aria-label="meta de hoje">
          <CardHead title="Meta de hoje" action="Nova meta" onAction={() => setNewGoal(true)} />
          {current.isError ? (
            <p style={{ color: "var(--ink-2)", fontWeight: 600 }}>
              Ainda não há meta para hoje. Crie um período e o app passa a calcular o saldo do dia.
            </p>
          ) : t && p ? (
            <>
              <Line label={`TMB · ${FORMULA_PT[p.bmr_formula]}`} value={`${fmtKcal(t.bmr)} kcal`} />
              <Line
                label={`× fator de atividade ${String(p.activity_factor).replace(".", ",")}`}
                value={`${fmtKcal(t.tdee)} kcal`}
              />
              <Line label="o que a fórmula dá" value={`${fmtKcal(t.computed_kcal)} kcal`} />
              <Line
                label={t.overridden ? "Meta escolhida por você" : "Meta (a própria fórmula)"}
                value={`${fmtKcal(t.kcal)} kcal`}
                strong
              />
              <div className="grid grid-cols-3 gap-2 pt-3">
                {MACROS.map((m) => (
                  <div
                    key={m.key}
                    className="card-pad"
                    style={{ background: "var(--card-2)", borderRadius: 14, textAlign: "center" }}
                  >
                    <div className="num" style={{ fontSize: 18, fontWeight: 800, color: `var(${m.texto})` }}>
                      {fmtGrams(t[m.key], 1)}
                    </div>
                    <div style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ink-3)" }}>{m.nome}</div>
                  </div>
                ))}
              </div>
              <p className="pt-3" style={{ fontSize: 13, color: "var(--ink-3)", fontWeight: 600 }}>
                Vigente desde {fullDate(p.starts_on)} · peso de cálculo {String(p.weight_kg).replace(".", ",")} kg.
                Trocar a meta cria um período novo; os dias já fechados guardam a meta antiga.
              </p>
            </>
          ) : (
            <div className="skeleton" style={{ height: 120 }} />
          )}
        </section>

        {/* perfil */}
        <section className="card card-pad mt-4 enter" aria-label="perfil">
          <CardHead title="Perfil" action="Editar" onAction={() => setEditProfile(true)} />
          {profile.isError ? (
            <p style={{ color: "var(--ink-2)", fontWeight: 600 }}>
              Sem perfil ainda. Ele entra só na conta da TMB: sexo, nascimento e altura.
            </p>
          ) : profile.data ? (
            <>
              <Line label="sexo" value={profile.data.sex === "male" ? "masculino" : "feminino"} />
              <Line label="nascimento" value={fullDate(profile.data.birth_date)} />
              <Line label="altura" value={`${String(profile.data.height_cm).replace(".", ",")} cm`} />
            </>
          ) : (
            <div className="skeleton" style={{ height: 80 }} />
          )}
        </section>

        <MealSlots />

        {/* conta */}
        <section className="card card-pad mt-4 enter" aria-label="conta">
          <CardHead title="Conta" action="Trocar a senha" onAction={() => setChangePw(true)} />
          <Line label="e-mail" value={user?.email ?? "—"} />
          <TimezoneSetting />
          <div className="flex flex-wrap gap-2 pt-3" style={{ borderTop: "1px solid var(--line)" }}>
            <button className="btn btn-ghost btn-sm" onClick={() => void logout()}>
              Sair
            </button>
            <button className="btn btn-danger btn-sm" onClick={() => setDeleting(true)}>
              Excluir conta
            </button>
          </div>
        </section>

        <Agentes />

        {/* histórico */}
        {history.data && history.data.length > 0 && (
          <section className="card card-pad mt-4 enter" aria-label="histórico de metas">
            <CardHead title="Períodos de meta" />
            {history.data.map((g) => (
              <div
                key={g.id}
                className="flex items-baseline justify-between gap-3 py-2"
                style={{ borderTop: "1px solid var(--line)" }}
              >
                <span className="min-w-0">
                  <span className="block truncate" style={{ fontWeight: 700 }}>
                    {fullDate(g.starts_on)}
                    {g.ends_on ? ` até ${fullDate(g.ends_on)}` : " · vigente"}
                  </span>
                  <span className="block truncate" style={{ fontSize: 12.5, color: "var(--ink-3)", fontWeight: 600 }}>
                    {FORMULA_PT[g.bmr_formula]} × {String(g.activity_factor).replace(".", ",")} ·{" "}
                    {String(g.weight_kg).replace(".", ",")} kg
                  </span>
                </span>
                <span className="num" style={{ fontWeight: 700, whiteSpace: "nowrap" }}>
                  {g.target_kcal_override != null ? `${fmtKcal(g.target_kcal_override)} kcal` : "fórmula"}
                </span>
              </div>
            ))}
          </section>
        )}
      </main>

      {actionSlot &&
        createPortal(
          <button className="btn btn-primary" style={{ minHeight: 48 }} onClick={() => setNewGoal(true)}>
            <IconPlusCircle size={20} /> Nova meta
          </button>,
          actionSlot,
        )}

      {editProfile && <ProfileSheet profile={profile.data ?? null} onClose={() => setEditProfile(false)} />}
      {newGoal && <GoalSheet current={p ?? null} onClose={() => setNewGoal(false)} />}
      {changePw && <PasswordSheet onClose={() => setChangePw(false)} />}
      {deleting && <DeleteAccountSheet soGoogle={user?.has_password === false} onClose={() => setDeleting(false)} />}
    </>
  );
}

function TimezoneSetting() {
  const qc = useQueryClient();
  const deviceTimezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const timezone = useQuery({
    queryKey: ["auth-timezone"],
    queryFn: () => get<{ timezone: string }>("/auth/timezone"),
  });
  const save = useMutation({
    mutationFn: () => patch<{ timezone: string }>("/auth/timezone", { timezone: deviceTimezone }),
    onSuccess: () => {
      for (const key of ["auth-timezone", "training-calendar", "training-calendar-frequency", "training-summary"]) {
        qc.invalidateQueries({ queryKey: [key] });
      }
    },
  });
  return (
    <div className="py-3" style={{ borderTop: "1px solid var(--line)" }}>
      <div className="flex items-center justify-between gap-3">
        <span style={{ fontWeight: 600, color: "var(--ink-2)" }}>Fuso dos treinos</span>
        <span style={{ fontWeight: 700, textAlign: "right" }}>
          {timezone.data?.timezone.replaceAll("_", " ") ?? "Carregando…"}
        </span>
      </div>
      {timezone.data && deviceTimezone && timezone.data.timezone !== deviceTimezone && (
        <button type="button" className="btn btn-brand-ghost btn-sm mt-2"
          disabled={save.isPending} onClick={() => save.mutate()}>
          Usar fuso deste aparelho ({deviceTimezone.replaceAll("_", " ")})
        </button>
      )}
      {timezone.data && timezone.data.timezone === deviceTimezone && (
        <p className="pt-1" style={{ fontSize: 12.5, color: "var(--ink-3)" }}>
          O calendário usa o fuso deste aparelho.
        </p>
      )}
      {(timezone.isError || save.isError) && (
        <p role="alert" style={{ fontSize: 12.5, color: "var(--over)" }}>
          {save.error instanceof Error ? save.error.message : "Não foi possível carregar o fuso. Reabra Ajustes."}
        </p>
      )}
    </div>
  );
}

/** Trocar a senha: exige a atual e derruba o que estiver aberto em outro aparelho. */
function PasswordSheet({ onClose }: { onClose: () => void }) {
  const [atual, setAtual] = useState("");
  const [nova, setNova] = useState("");
  const [repetida, setRepetida] = useState("");
  const [pronto, setPronto] = useState(false);

  const troca = useMutation({
    mutationFn: () => post("/auth/password", { current_password: atual, new_password: nova }),
    onSuccess: () => setPronto(true),
  });

  const curta = nova.length > 0 && nova.length < 8;
  const diferem = repetida.length > 0 && nova !== repetida;
  const pode = !!atual && nova.length >= 8 && nova === repetida && !troca.isPending;

  return (
    <Sheet
      title={pronto ? "Senha trocada" : "Trocar a senha"}
      subtitle={pronto ? "as outras sessões foram desconectadas" : "a atual, e a nova duas vezes"}
      onClose={onClose}
      footer={
        pronto ? (
          <button className="btn btn-primary" style={{ minHeight: 50 }} onClick={onClose}>
            Fechar
          </button>
        ) : (
          <button className="btn btn-primary" style={{ minHeight: 50 }} disabled={!pode} onClick={() => troca.mutate()}>
            {troca.isPending ? "Trocando…" : "Trocar"}
          </button>
        )
      }
    >
      <div className="px-5 pb-4 grid gap-4">
        {pronto ? (
          <p style={{ color: "var(--ink-2)", fontWeight: 600 }}>
            Pronto. Você continua conectado aqui; quem estava em outro aparelho vai precisar entrar de novo.
          </p>
        ) : (
          <>
            <Campo label="Senha atual">
              <input className="field" type="password" autoComplete="current-password" value={atual} autoFocus onChange={(e) => setAtual(e.target.value)} />
            </Campo>
            <Campo label="Senha nova" hint="pelo menos 8 caracteres" hintBad={curta}>
              <input className="field" type="password" autoComplete="new-password" value={nova} onChange={(e) => setNova(e.target.value)} />
            </Campo>
            <Campo label="Repita a senha nova" hint={diferem ? "as duas não batem" : undefined} hintBad={diferem}>
              <input className="field" type="password" autoComplete="new-password" value={repetida} onChange={(e) => setRepetida(e.target.value)} />
            </Campo>
            {troca.isError && <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>{(troca.error as Error).message}</p>}
          </>
        )}
      </div>
    </Sheet>
  );
}

/** Excluir a conta: apaga tudo da pessoa, sem volta. Confirma com a senha (ou a palavra EXCLUIR). */
function DeleteAccountSheet({ soGoogle, onClose }: { soGoogle: boolean; onClose: () => void }) {
  const { logout } = useAuth();
  const [valor, setValor] = useState("");
  const apaga = useMutation({
    mutationFn: () => post("/auth/account/delete", soGoogle ? { confirm: valor } : { password: valor }),
    onSuccess: () => void logout(),
  });
  const pode = soGoogle ? valor.trim().toUpperCase() === "EXCLUIR" : valor.length > 0;

  return (
    <Sheet
      title="Excluir a conta"
      subtitle="isto não tem volta"
      onClose={onClose}
      footer={
        <button className="btn btn-danger" style={{ minHeight: 50 }} disabled={!pode || apaga.isPending} onClick={() => apaga.mutate()}>
          {apaga.isPending ? "Excluindo…" : "Excluir para sempre"}
        </button>
      }
    >
      <div className="px-5 pb-4 grid gap-4">
        <p style={{ color: "var(--ink-2)", fontWeight: 600 }}>
          Apagamos a sua conta e tudo que é seu: diário, plano, peso, medidas, treinos e chaves de agente. Se você faz parte
          de uma casa com outras pessoas, a casa continua com elas.
        </p>
        <Campo label={soGoogle ? "Digite EXCLUIR para confirmar" : "Sua senha"}>
          <input
            className="field"
            type={soGoogle ? "text" : "password"}
            autoComplete={soGoogle ? "off" : "current-password"}
            value={valor}
            autoFocus
            onChange={(e) => setValor(e.target.value)}
          />
        </Campo>
        {apaga.isError && <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>{(apaga.error as Error).message}</p>}
      </div>
    </Sheet>
  );
}

function Campo({
  label,
  hint,
  hintBad,
  children,
}: {
  label: string;
  hint?: string;
  hintBad?: boolean;
  children: React.ReactNode;
}) {
  return (
    <label className="grid gap-1.5">
      <span className="fld-label">{label}</span>
      {children}
      {hint && (
        <span style={{ fontSize: 12.5, fontWeight: 600, color: hintBad ? "var(--over)" : "var(--ink-3)" }}>
          {hint}
        </span>
      )}
    </label>
  );
}

/** As faixas do dia. Renomear é seguro; tirar só vale para faixa que nunca foi usada. */
function MealSlots() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState({ name: "", time: "" });
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const slots = useQuery({ queryKey: ["slots"], queryFn: () => get<Slot[]>("/plan/slots") });
  const done = () => {
    qc.invalidateQueries({ queryKey: ["slots"] });
    qc.invalidateQueries({ queryKey: ["diary"] });
    qc.invalidateQueries({ queryKey: ["plan-days"] });
    setEditing(null);
    setAdding(false);
    setError(null);
  };

  const save = useMutation({
    mutationFn: (s: { id?: string; name: string; time: string }) =>
      s.id
        ? patch(`/plan/slots/${s.id}`, { name: s.name.trim(), default_time: s.time || null })
        : post("/plan/slots", {
            name: s.name.trim(),
            default_time: s.time || null,
            position: (slots.data?.length ?? 0) * 10,
          }),
    onSuccess: done,
    onError: (e: Error) => setError(e.message),
  });
  const remove = useMutation({
    mutationFn: (id: string) => del(`/plan/slots/${id}`),
    onSuccess: done,
    onError: (e: Error) => setError(e.message),
  });

  return (
    <section className="card card-pad mt-4 enter" aria-label="refeições">
      <CardHead
        title="Refeições"
        action="+ refeição"
        onAction={() => {
          setAdding(true);
          setEditing(null);
          setDraft({ name: "", time: "" });
        }}
      />
      {(slots.data ?? []).map((s) =>
        editing === s.id ? (
          <SlotForm
            key={s.id}
            draft={draft}
            setDraft={setDraft}
            busy={save.isPending}
            onSave={() => save.mutate({ id: s.id, ...draft })}
            onCancel={() => {
              setEditing(null);
              setError(null);
            }}
            onRemove={() => remove.mutate(s.id)}
          />
        ) : (
          <button
            key={s.id}
            className="w-full flex items-baseline justify-between gap-3 py-2.5 text-left"
            style={{ borderTop: "1px solid var(--line)" }}
            onClick={() => {
              setEditing(s.id);
              setAdding(false);
              setError(null);
              setDraft({ name: s.name, time: s.default_time?.slice(0, 5) ?? "" });
            }}
          >
            <span style={{ fontWeight: 700 }}>{s.name}</span>
            {/* o traço sozinho não dizia nada e a linha não parecia tocável */}
            <span className="flex items-center gap-1" style={{ color: "var(--ink-3)", fontWeight: 700 }}>
              <span className="num">{s.default_time?.slice(0, 5) ?? "sem horário"}</span>
              <IconChevronRight size={16} />
            </span>
          </button>
        ),
      )}
      {adding && (
        <SlotForm
          draft={draft}
          setDraft={setDraft}
          busy={save.isPending}
          onSave={() => save.mutate(draft)}
          onCancel={() => {
            setAdding(false);
            setError(null);
          }}
        />
      )}
      {error && (
        <p role="alert" className="pt-2" style={{ fontSize: 13.5, color: "var(--over)", fontWeight: 600 }}>
          {error}
        </p>
      )}
    </section>
  );
}

function SlotForm({
  draft,
  setDraft,
  busy,
  onSave,
  onCancel,
  onRemove,
}: {
  draft: { name: string; time: string };
  setDraft: (d: { name: string; time: string }) => void;
  busy: boolean;
  onSave: () => void;
  onCancel: () => void;
  onRemove?: () => void;
}) {
  return (
    <div className="grid gap-2.5 py-3" style={{ borderTop: "1px solid var(--line)" }}>
      <div className="grid items-center gap-2" style={{ gridTemplateColumns: "1fr 108px" }}>
        <input
          className="field"
          value={draft.name}
          aria-label="nome da refeição"
          autoFocus
          onChange={(e) => setDraft({ ...draft, name: e.target.value })}
        />
        <input
          className="field num"
          type="time"
          value={draft.time}
          aria-label="horário"
          onChange={(e) => setDraft({ ...draft, time: e.target.value })}
        />
      </div>
      <div className="flex gap-2">
        <button className="btn btn-primary btn-sm" disabled={!draft.name.trim() || busy} onClick={onSave}>
          Salvar
        </button>
        <button className="btn btn-ghost btn-sm" onClick={onCancel}>
          cancelar
        </button>
        {onRemove && (
          <button className="btn btn-danger btn-sm" disabled={busy} onClick={onRemove}>
            tirar
          </button>
        )}
      </div>
    </div>
  );
}

function ProfileSheet({ profile, onClose }: { profile: Profile | null; onClose: () => void }) {
  const qc = useQueryClient();
  const [sex, setSex] = useState<"male" | "female">(profile?.sex ?? "male");
  const [birth, setBirth] = useState(profile?.birth_date ?? "");
  const [height, setHeight] = useState(profile ? String(profile.height_cm) : "");

  const save = useMutation({
    mutationFn: () =>
      put("/profile", { sex, birth_date: birth, height_cm: Number(height.replace(",", ".")) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["profile"] });
      qc.invalidateQueries({ queryKey: ["goal-current"] });
      onClose();
    },
  });

  const ok = !!birth && Number(height.replace(",", ".")) > 0;

  return (
    <Sheet
      title="Perfil"
      subtitle="entra só na conta da taxa metabólica"
      onClose={onClose}
      footer={
        <button className="btn btn-primary" style={{ minHeight: 50 }} disabled={!ok || save.isPending} onClick={() => save.mutate()}>
          {save.isPending ? "Salvando…" : "Salvar"}
        </button>
      }
    >
      <div className="px-5 pb-4 grid gap-4">
        <Campo label="Sexo (para a fórmula)">
          <Segmented
            value={sex}
            onChange={setSex}
            options={[
              { value: "male", label: "Masculino" },
              { value: "female", label: "Feminino" },
            ]}
          />
        </Campo>
        <div className="grid gap-4" style={{ gridTemplateColumns: "1fr 1fr" }}>
          <Campo label="Nascimento">
            <input className="field num" type="date" value={birth} onChange={(e) => setBirth(e.target.value)} />
          </Campo>
          <Campo label="Altura (cm)">
            <input
              className="field num"
              type="number"
              inputMode="decimal"
              value={height}
              onChange={(e) => setHeight(e.target.value)}
            />
          </Campo>
        </div>
        {save.isError && <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>{(save.error as Error).message}</p>}
      </div>
    </Sheet>
  );
}

function GoalSheet({ current, onClose }: { current: GoalPeriod | null; onClose: () => void }) {
  const qc = useQueryClient();
  const txt = (v: number | null | undefined) => (v == null ? "" : String(v));
  const [weight, setWeight] = useState(txt(current?.weight_kg));
  const [formula, setFormula] = useState<GoalPeriod["bmr_formula"]>(current?.bmr_formula ?? "mifflin");
  const [bodyFat, setBodyFat] = useState(txt(current?.body_fat_pct));
  const [factor, setFactor] = useState(current ? String(current.activity_factor) : "1.55");
  const [adjust, setAdjust] = useState(current ? String(current.adjustment_kcal) : "0");
  const [override, setOverride] = useState(txt(current?.target_kcal_override));
  const [mode, setMode] = useState<GoalPeriod["split_mode"]>(current?.split_mode ?? "percent");
  const [carb, setCarb] = useState(txt(current?.carb_pct) || "40");
  const [prot, setProt] = useState(txt(current?.protein_pct) || "30");
  const [fat, setFat] = useState(txt(current?.fat_pct) || "30");
  const [protKg, setProtKg] = useState(txt(current?.protein_g_per_kg) || "2");
  const [fatKg, setFatKg] = useState(txt(current?.fat_g_per_kg) || "1");
  const [fiber, setFiber] = useState(txt(current?.fiber_g));
  const [waterMl, setWaterMl] = useState(txt(current?.water_ml));

  const n = (v: string) => (v.trim() === "" ? null : Number(v.replace(",", ".")));
  const soma = mode === "percent" ? (n(carb) ?? 0) + (n(prot) ?? 0) + (n(fat) ?? 0) : 100;
  const body = {
    weight_kg: n(weight) ?? 0,
    bmr_formula: formula,
    body_fat_pct: formula === "katch" ? n(bodyFat) : null,
    activity_factor: n(factor) ?? 1.2,
    adjustment_kcal: n(adjust) ?? 0,
    adjustment_pct: 0,
    target_kcal_override: n(override),
    split_mode: mode,
    carb_pct: mode === "percent" ? n(carb) : null,
    protein_pct: mode === "percent" ? n(prot) : null,
    fat_pct: mode === "percent" ? n(fat) : null,
    protein_g_per_kg: mode === "percent" ? null : n(protKg),
    fat_g_per_kg: mode === "percent" ? null : n(fatKg),
    fiber_g: n(fiber),
    water_ml: n(waterMl),
  };

  const preview = useQuery({
    queryKey: ["goal-preview", JSON.stringify(body)],
    queryFn: () => post<{ targets: Targets }>("/goals/preview", body),
    enabled: !!body.weight_kg && Math.abs(soma - 100) < 0.5,
    retry: false,
  });

  const create = useMutation({
    mutationFn: () => post("/goals", { starts_on: todayISO(), ...body }),
    onSuccess: () => {
      qc.invalidateQueries();
      onClose();
    },
  });

  const ok = !!body.weight_kg && Math.abs(soma - 100) < 0.5 && !create.isPending;

  return (
    <Sheet
      title="Nova meta"
      subtitle="você define; o app calcula e mostra a fórmula ao lado"
      onClose={onClose}
      footer={
        <button className="btn btn-primary" style={{ minHeight: 50 }} disabled={!ok} onClick={() => create.mutate()}>
          {create.isPending ? "Criando…" : "Criar período"}
        </button>
      }
    >
      <div className="overflow-y-auto px-5 pb-4 grid gap-4">
        <div className="grid gap-4" style={{ gridTemplateColumns: "1fr 1fr" }}>
          <Campo label="Peso de cálculo (kg)">
            <input className="field num" type="number" inputMode="decimal" value={weight} onChange={(e) => setWeight(e.target.value)} />
          </Campo>
          <Campo label="Ajuste (kcal)">
            <input className="field num" type="number" inputMode="numeric" value={adjust} onChange={(e) => setAdjust(e.target.value)} />
          </Campo>
        </div>

        <Campo label="Fórmula da TMB">
          <Segmented
            value={formula}
            onChange={setFormula}
            options={[
              { value: "mifflin", label: "Mifflin" },
              { value: "harris", label: "Harris" },
              { value: "katch", label: "Katch" },
            ]}
          />
        </Campo>
        {formula === "katch" && (
          <Campo label="% de gordura (a Katch exige)">
            <input className="field num" type="number" inputMode="decimal" value={bodyFat} onChange={(e) => setBodyFat(e.target.value)} />
          </Campo>
        )}

        <Campo label="Fator de atividade">
          <div className="flex flex-wrap gap-2">
            {/* a mesma régua da sessão inicial, e o fator da meta antiga entra como "o seu"
                quando não bate com nenhum degrau — senão ele não aparece em lugar nenhum */}
            {(FATORES.some(([v]) => v === factor)
              ? FATORES
              : [...FATORES, [factor, "o seu"] as [string, string]]
            ).map(([v, nome]) => (
              <button
                key={v}
                className={`btn btn-sm btn-pill${factor === v ? " btn-primary" : ""}`}
                onClick={() => setFactor(v)}
              >
                {nome} <span className="num">{v.replace(".", ",")}</span>
              </button>
            ))}
          </div>
        </Campo>

        <Campo label="Divisão dos macros">
          <Segmented
            value={mode}
            onChange={setMode}
            options={[
              { value: "percent", label: "Percentual" },
              { value: "g_per_kg", label: "g por kg" },
            ]}
          />
        </Campo>
        {mode === "percent" ? (
          <>
            <div className="grid gap-3" style={{ gridTemplateColumns: "1fr 1fr 1fr" }}>
              {([
                ["Carbo %", carb, setCarb, MACROS[0].texto],
                ["Prot %", prot, setProt, MACROS[1].texto],
                ["Gord %", fat, setFat, MACROS[2].texto],
              ] as const).map(([label, val, set, cor]) => (
                <label key={label} className="grid gap-1.5">
                  <span style={{ fontSize: 12.5, fontWeight: 700, color: `var(${cor})` }}>{label}</span>
                  <input
                    className="field num"
                    type="number"
                    inputMode="decimal"
                    value={val}
                    onChange={(e) => set(e.target.value)}
                  />
                </label>
              ))}
            </div>
            <div className="flex items-center justify-between">
              <span style={{ fontWeight: 700, color: "var(--ink-2)" }}>Soma</span>
              <span className={`pill ${Math.abs(soma - 100) < 0.5 ? "pill-ok" : "pill-over"} num`}>
                {fmtGrams(soma)} %
              </span>
            </div>
          </>
        ) : (
          <div className="grid gap-3" style={{ gridTemplateColumns: "1fr 1fr" }}>
            <Campo label="Proteína g/kg">
              <input className="field num" type="number" inputMode="decimal" value={protKg} onChange={(e) => setProtKg(e.target.value)} />
            </Campo>
            <Campo label="Gordura g/kg">
              <input className="field num" type="number" inputMode="decimal" value={fatKg} onChange={(e) => setFatKg(e.target.value)} />
            </Campo>
          </div>
        )}

        <div className="grid gap-3" style={{ gridTemplateColumns: "1fr 1fr" }}>
          <Campo label="Fibra (g)">
            <input className="field num" type="number" inputMode="decimal" value={fiber} onChange={(e) => setFiber(e.target.value)} />
          </Campo>
          <Campo label="Água (ml)">
            <input className="field num" type="number" inputMode="numeric" value={waterMl} onChange={(e) => setWaterMl(e.target.value)} />
          </Campo>
        </div>

        <Campo label="Prefere escrever a meta? (kcal)">
          <input
            className="field num"
            type="number"
            inputMode="decimal"
            placeholder="vazio = usa o que a fórmula dá"
            value={override}
            onChange={(e) => setOverride(e.target.value)}
          />
        </Campo>

        <div className="card-pad" style={{ background: "var(--card-2)", borderRadius: 14 }}>
          {preview.data ? (
            <>
              <Line label="TMB" value={`${fmtKcal(preview.data.targets.bmr)} kcal`} />
              <Line label="com o fator" value={`${fmtKcal(preview.data.targets.tdee)} kcal`} />
              <Line label="Meta que vai valer" value={`${fmtKcal(preview.data.targets.kcal)} kcal`} strong />
              <div className="food-macros pt-2" style={{ justifyContent: "space-between" }}>
                {MACROS.map((m) => (
                  <span key={m.key} style={{ color: `var(${m.texto})` }}>
                    {m.nome} <span className="num">{fmtGrams(preview.data!.targets[m.key], 1)} g</span>
                  </span>
                ))}
              </div>
            </>
          ) : preview.isError ? (
            <p role="alert" style={{ color: "var(--over)", fontWeight: 600, fontSize: 13.5 }}>
              {(preview.error as Error).message}
            </p>
          ) : (
            <div className="skeleton" style={{ height: 88 }} />
          )}
        </div>

        {create.isError && <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>{(create.error as Error).message}</p>}
      </div>
    </Sheet>
  );
}
