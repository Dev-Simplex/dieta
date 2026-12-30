/** Hoje: os macros no alto, o que ainda cabe, e as refeições em cartões. */
import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, post } from "../lib/api";
import type { CopilotSummary, DiaryDay, DiaryEntry, DiaryResponse, DiarySlot, HistoryDay, PlanDay, Slot } from "../lib/types";
import {
  dayMonth,
  fullDate,
  grams as fmtGrams,
  kcal as fmtKcal,
  shiftISO,
  todayISO,
  weekdayLong,
} from "../lib/format";
import { ScreenHeader } from "../components/ScreenHeader";
import { MacroMeters, MACROS } from "../components/MacroMeters";
import { CountUp } from "../components/CountUp";
import { Histogram } from "../components/Histogram";
import { StateMark } from "../components/StateMark";
import { RegisterSheet } from "../components/RegisterSheet";
import { CampoNumero } from "../components/CampoNumero";
import { CopilotQuote } from "../components/Copiloto";
import { IconCheck, IconPlusCircle, IconSpark, IconUndo, IconWater } from "../lib/icons";

export default function Today() {
  const qc = useQueryClient();
  const today = todayISO();
  const [date, setDate] = useState(today);
  const [sheet, setSheet] = useState<{ slotId?: string } | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [details, setDetails] = useState(false);
  const [actionSlot, setActionSlot] = useState<HTMLElement | null>(null);
  useEffect(() => setActionSlot(document.getElementById("action-slot")), []);

  const day = useQuery({ queryKey: ["diary", date], queryFn: () => get<DiaryResponse>(`/diary/${date}`) });
  const slots = useQuery({ queryKey: ["slots"], queryFn: () => get<Slot[]>("/plan/slots") });
  const history = useQuery({
    queryKey: ["history", date],
    queryFn: () => get<{ days: HistoryDay[] }>(`/history/days?n=7&until=${date}`),
  });
  const copilot = useQuery({
    queryKey: ["copilot-summary"],
    queryFn: () => get<CopilotSummary>("/copilot/summary"),
    enabled: date === today,
  });

  const refresh = (data?: DiaryDay) => {
    if (data) qc.setQueryData(["diary", date], data);
    else qc.invalidateQueries({ queryKey: ["diary", date] });
    qc.invalidateQueries({ queryKey: ["history"] });
    qc.invalidateQueries({ queryKey: ["copilot-summary"] });
  };

  const act = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "eaten" | "skip" | "reset" }) =>
      post<DiaryDay>(`/diary/entries/${id}/${action}`),
    onSuccess: (data) => refresh(data),
  });
  const adjust = useMutation({
    mutationFn: ({ id, grams, estimated }: { id: string; grams: number; estimated?: boolean }) =>
      post<DiaryDay>(`/diary/entries/${id}/adjust`, { consumed_grams: grams, estimated: estimated ?? false }),
    onSuccess: (data) => refresh(data),
  });
  const remove = useMutation({
    mutationFn: (id: string) => del<DiaryDay>(`/diary/entries/${id}`),
    onSuccess: (data) => refresh(data),
  });
  const water = useMutation({
    mutationFn: (ml: number) => post<{ water_ml: number }>(`/diary/${date}/water`, { ml }),
    onSuccess: () => refresh(),
  });
  const close = useMutation({
    mutationFn: () => post<DiaryDay>(`/diary/${date}/close`),
    onSuccess: (data) => refresh(data),
  });

  useEffect(() => {
    setExpanded(null);
    setDetails(false);
  }, [date]);

  const opened = day.data?.opened ? (day.data as DiaryDay) : null;
  const target = opened?.target ?? (day.data && !day.data.opened ? day.data.targets : null);

  /** A refeição de agora: a primeira que ainda tem coisa prevista. */
  const now = useMemo(() => {
    if (!opened) return null;
    for (const s of opened.slots) if (s.entries.some((e) => e.status === "planned")) return s;
    return null;
  }, [opened]);

  const busy = act.isPending || adjust.isPending || remove.isPending;
  const sobra = opened ? opened.balance.remaining_if_skip.kcal : (target?.kcal ?? 0);
  const passou = sobra < 0;
  const planoPassa = opened ? -Math.min(opened.balance.remaining.kcal, 0) : 0;

  // O aviso tem de nascer ao lado do controle que falhou: um parágrafo no fim da
  // rolagem é invisível para quem tocou "Comi" no primeiro cartão.
  const falha = act.isError
    ? { id: act.variables.id, msg: (act.error as Error).message }
    : adjust.isError
      ? { id: adjust.variables.id, msg: (adjust.error as Error).message }
      : remove.isError
        ? { id: remove.variables, msg: (remove.error as Error).message }
        : null;

  const comerTudo = (slot: DiarySlot) => {
    for (const e of slot.entries) if (e.status === "planned") act.mutate({ id: e.id, action: "eaten" });
  };

  return (
    <>
      <ScreenHeader
        // fora de hoje o título é a data: repetir o dia da semana em cima e embaixo não diz nada
        title={date === today ? "Hoje" : dayMonth(date)}
        sub={`${weekdayLong(date)} · ${fullDate(date)}${opened?.closed_at ? " · fechado" : ""}`}
        onPrev={() => setDate((d) => shiftISO(d, -1))}
        onNext={() => setDate((d) => shiftISO(d, 1))}
        nextDisabled={date >= today}
      />

      <main className="mx-auto px-4 pb-36" style={{ maxWidth: 560, marginTop: -14 }}>
        {/* resumo do dia */}
        <section className="card card-pad enter grid gap-3.5" aria-label="resumo do dia">
          {day.isPending || !target ? (
            <div className="grid gap-3">
              <div className="skeleton" style={{ height: 52 }} />
              <div className="skeleton" style={{ height: 24 }} />
            </div>
          ) : (
            <>
              <MacroMeters
                consumed={opened?.balance.consumed ?? EMPTY}
                pending={opened?.balance.pending ?? EMPTY}
                target={target}
              />
              <div style={{ borderTop: "1px solid var(--line)" }} />
              <div className="flex items-center justify-between gap-3">
                <span className={`pill ${passou ? "pill-over" : "pill-brand"}`}>
                  <IconSpark size={15} />
                  <span>
                    {passou ? "passou" : "cabe"}{" "}
                    <span className="num">
                      <CountUp value={Math.abs(sobra)} format={(n) => fmtKcal(n)} />
                    </span>{" "}
                    kcal
                  </span>
                </span>
                <button className="btn btn-brand-ghost btn-sm" onClick={() => setDetails((d) => !d)}>
                  {details ? "Menos" : "Detalhes"}
                </button>
              </div>
              {details && (
                <dl className="grid gap-1.5 enter" style={{ fontSize: 13.5 }}>
                  <Detail label="Meta do dia" value={`${fmtKcal(target.kcal)} kcal`} />
                  <Detail
                    label="Ainda previsto no plano"
                    value={`${fmtKcal(opened?.balance.pending.kcal ?? 0)} kcal`}
                  />
                  <Detail
                    label="Se comer tudo o que está no plano"
                    value={
                      planoPassa > 0 ? `passa ${fmtKcal(planoPassa)} kcal` : `sobram ${fmtKcal(opened?.balance.remaining.kcal ?? 0)} kcal`
                    }
                  />
                  {opened && (
                    <Detail
                      label="Refeições do plano cumpridas"
                      value={`${opened.adherence.done} de ${opened.adherence.planned}`}
                    />
                  )}
                  <Detail
                    label={target.overridden ? "Meta escolhida por você" : "Meta pela fórmula"}
                    value={
                      target.overridden
                        ? `a fórmula daria ${fmtKcal(target.computed_kcal)}`
                        : `${fmtKcal(target.bmr)} × ${(target.tdee / target.bmr).toFixed(2).replace(".", ",")}`
                    }
                  />
                </dl>
              )}
            </>
          )}
        </section>

        {date === today && copilot.isPending && (
          <div className="card card-pad mt-4" aria-label="carregando Copiloto">
            <div className="skeleton" style={{ height: 42 }} />
          </div>
        )}
        {date === today && copilot.data?.day.to === date && copilot.data.day.message.kind !== "empty" && (
          <Link to="/treino" className="card card-pad mt-4 block" style={{ minHeight: 48 }}>
            <span className="flex items-center gap-2" style={{ color: copilot.data.day.message.kind === "improved" ? "var(--ok)" : "var(--ink)", fontSize: 13.5, fontWeight: 800 }}>
              {copilot.data.day.message.kind === "improved" && <IconCheck size={17} />}
              {copilot.data.day.message.title}
            </span>
            <span className="block" style={{ color: "var(--ink-2)", fontSize: 12.5, fontWeight: 600, paddingTop: 2 }}>
              {copilot.data.day.message.text}
            </span>
            <CopilotQuote quote={copilot.data.day.quote} />
          </Link>
        )}

        {/* abrir o dia */}
        {day.data && !day.data.opened && (
          <OpenDay date={date} hasTargets={!!target} onOpened={(d) => refresh(d)} />
        )}

        {/* refeições */}
        {opened &&
          opened.slots.map((slot) => (
            <MealCard
              key={slot.id}
              slot={slot}
              isNow={slot.id === now?.id}
              closed={!!opened.closed_at}
              busy={busy}
              expanded={expanded}
              erro={falha && slot.entries.some((e) => e.id === falha.id) ? falha.msg : null}
              onExpand={(id) => setExpanded((x) => (x === id ? null : id))}
              onAdd={() => setSheet({ slotId: slot.id })}
              onEatAll={() => comerTudo(slot)}
              onEaten={(id) => act.mutate({ id, action: "eaten" })}
              onSkip={(id) => act.mutate({ id, action: "skip" })}
              onReset={(id) => act.mutate({ id, action: "reset" })}
              onAdjust={(id, g, est) => adjust.mutate({ id, grams: g, estimated: est })}
              onRemove={(id) => remove.mutate(id)}
            />
          ))}

        {falha && !opened?.slots.some((s) => s.entries.some((e) => e.id === falha.id)) && (
          <p role="alert" className="pt-3" style={{ color: "var(--over)", fontWeight: 600 }}>
            {falha.msg}
          </p>
        )}

        {/* últimos sete dias: depois das refeições. A primeira tela é da comida de agora;
            o gráfico da semana é olhar para trás, e olhar para trás pode rolar. */}
        <section className="card card-pad mt-4 enter" aria-label="últimos sete dias">
          <div className="flex items-baseline justify-between pb-2">
            <h2 style={{ fontSize: 15, fontWeight: 800 }}>Últimos 7 dias</h2>
            <span style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-3)" }}>tracejado = meta</span>
          </div>
          {history.data ? (
            <Histogram days={history.data.days} today={date} />
          ) : (
            <div className="skeleton" style={{ height: 118 }} />
          )}
        </section>

        {/* água e fechamento */}
        {opened && (
          <section className="card card-pad mt-4 grid gap-3" aria-label="água e fechamento">
            <div className="flex items-center justify-between gap-3">
              <span className="flex items-center gap-2" style={{ fontWeight: 800 }}>
                <IconWater size={19} style={{ color: "var(--protein)" }} /> Água
              </span>
              <span className="num" style={{ fontWeight: 700 }}>
                {fmtKcal(opened.water_ml)}
                {opened.target.water_ml ? ` / ${fmtKcal(opened.target.water_ml)}` : ""} ml
              </span>
              <div className="flex gap-2">
                <button className="btn btn-sm btn-pill" onClick={() => water.mutate(250)} disabled={water.isPending}>
                  +250
                </button>
                <button className="btn btn-sm btn-pill" onClick={() => water.mutate(500)} disabled={water.isPending}>
                  +500
                </button>
              </div>
            </div>
            {!opened.closed_at ? (
              <>
                <button className="btn" style={{ minHeight: 48 }} onClick={() => close.mutate()} disabled={close.isPending}>
                  Fechar o dia
                </button>
                {opened.balance.has_estimates && (
                  <p style={{ fontSize: 13, color: "var(--ink-3)", fontWeight: 600 }}>
                    Há quantidade estimada. Confirme antes de fechar.
                  </p>
                )}
                {close.isError && (
                  <p role="alert" style={{ fontSize: 13.5, color: "var(--over)", fontWeight: 600 }}>
                    {(close.error as Error).message}
                  </p>
                )}
              </>
            ) : (
              <p className="pill pill-ok" style={{ justifySelf: "start" }}>
                <IconCheck size={15} /> dia fechado · {opened.adherence.done}/{opened.adherence.planned} do plano
              </p>
            )}
          </section>
        )}
      </main>

      {opened && !opened.closed_at && actionSlot &&
        createPortal(
          <button className="btn btn-primary" style={{ minHeight: 48 }} onClick={() => setSheet({})}>
            <IconPlusCircle size={20} /> Comi fora do plano
          </button>,
          actionSlot,
        )}

      {sheet && opened && slots.data && (
        <RegisterSheet
          day={opened}
          slots={slots.data}
          initialSlotId={sheet.slotId ?? now?.id ?? opened.slots[0]?.id}
          onClose={() => setSheet(null)}
        />
      )}
    </>
  );
}

const EMPTY = { kcal: 0, carb_g: 0, protein_g: 0, fat_g: 0, fiber_g: null, sodium_mg: null, missing: [] };

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt style={{ color: "var(--ink-2)", fontWeight: 600 }}>{label}</dt>
      <dd className="num" style={{ fontWeight: 700 }}>
        {value}
      </dd>
    </div>
  );
}

function MealCard({
  slot,
  isNow,
  closed,
  busy,
  expanded,
  erro,
  onExpand,
  onAdd,
  onEatAll,
  onEaten,
  onSkip,
  onReset,
  onAdjust,
  onRemove,
}: {
  slot: DiarySlot;
  isNow: boolean;
  closed: boolean;
  busy: boolean;
  expanded: string | null;
  erro: string | null;
  onExpand: (id: string) => void;
  onAdd: () => void;
  onEatAll: () => void;
  onEaten: (id: string) => void;
  onSkip: (id: string) => void;
  onReset: (id: string) => void;
  onAdjust: (id: string, grams: number, estimated?: boolean) => void;
  onRemove: (id: string) => void;
}) {
  const comido = slot.entries.reduce(
    (a, e) => (e.status === "planned" || e.status === "skipped" ? a : a + e.nutrients.kcal),
    0,
  );
  const totais = MACROS.map((m) => ({
    ...m,
    valor: slot.entries.reduce(
      (a, e) => (e.status === "planned" || e.status === "skipped" ? a : a + e.nutrients[m.key]),
      0,
    ),
  }));
  const soma = totais.reduce((a, t) => a + t.valor, 0);
  const previsto = slot.entries.reduce((a, e) => (e.status === "planned" ? a + e.nutrients.kcal : a), 0);
  const previstos = slot.entries.filter((e) => e.status === "planned").length;
  // Com um previsto só, a marca de 44 px ao lado do item já faz exatamente isto:
  // dois controles de tamanhos diferentes prometendo a mesma coisa confundem.
  const comiTudo = isNow && previstos > 1 && !closed;

  return (
    <section className={`card mt-4 enter${isNow ? " is-now" : ""}`} aria-label={slot.name}>
      <div className="card-pad" style={{ paddingBottom: 10 }}>
        <div className="flex items-center justify-between gap-3">
          <h2 style={{ fontSize: 17, fontWeight: 800, letterSpacing: "-0.01em" }}>
            {slot.name}
            {isNow && <span className="pill pill-brand ml-2">agora</span>}
          </h2>
          {/* o que já entrou, e atrás dele o tamanho da refeição inteira: sem isso um
              cartão cheio de previsto aparece como um zero solitário */}
          <span className="num" style={{ fontSize: 17, fontWeight: 800, whiteSpace: "nowrap" }}>
            <CountUp value={comido} format={(n) => fmtKcal(n)} />
            {previsto > 0 && (
              <span style={{ color: "var(--ink-3)", fontSize: 14 }}> de {fmtKcal(comido + previsto)}</span>
            )}
          </span>
        </div>
        <div className="macro-rule mt-2.5">
          {totais.map((t) => (
            <i
              key={t.key}
              style={{ width: soma > 0 ? `${(t.valor / soma) * 100}%` : "0%", background: `var(${t.cor})` }}
            />
          ))}
        </div>
      </div>

      <div className="px-4">
        {slot.entries.length === 0 && (
          <p className="pb-3" style={{ color: "var(--ink-3)", fontWeight: 600, fontSize: 13.5 }}>
            Nada planejado aqui.
          </p>
        )}
        {slot.entries.map((e) => (
          <EntryRow
            key={e.id}
            entry={e}
            open={expanded === e.id}
            closed={closed}
            busy={busy}
            onToggle={() => onExpand(e.id)}
            onEaten={() => onEaten(e.id)}
            onSkip={() => onSkip(e.id)}
            onReset={() => onReset(e.id)}
            onAdjust={(g, est) => onAdjust(e.id, g, est)}
            onRemove={() => onRemove(e.id)}
          />
        ))}
      </div>

      {/* rodapé: os quatro totais da refeição, como na referência */}
      {slot.entries.length > 0 && (
        <div
          className="grid grid-cols-4 gap-2 px-4 py-3"
          style={{ borderTop: "1px solid var(--line)", textAlign: "center" }}
        >
          {totais.map((t) => (
            <div key={t.key}>
              <div className="num" style={{ fontSize: 16, fontWeight: 800, color: `var(${t.texto})` }}>
                {fmtGrams(t.valor)}
              </div>
              <div style={{ fontSize: 11, fontWeight: 700, color: "var(--ink-3)" }}>{t.nome}</div>
            </div>
          ))}
          <div>
            <div className="num" style={{ fontSize: 16, fontWeight: 800 }}>
              {fmtKcal(comido)}
            </div>
            <div style={{ fontSize: 11, fontWeight: 700, color: "var(--ink-3)" }}>Calorias</div>
          </div>
        </div>
      )}

      {erro && (
        <p role="alert" className="px-4 pb-2" style={{ color: "var(--over)", fontWeight: 700, fontSize: 13.5 }}>
          {erro}
        </p>
      )}

      <div className="grid gap-2 px-4 pb-4" style={{ gridTemplateColumns: comiTudo ? "1fr 1fr" : "1fr" }}>
        {comiTudo && (
          <button className="btn btn-primary" onClick={onEatAll} disabled={busy}>
            <IconCheck size={18} /> Comi tudo
          </button>
        )}
        {/* lado a lado o rótulo longo quebraria em duas linhas; sozinho, ele cabe inteiro */}
        <button className="btn btn-brand-ghost" onClick={onAdd} disabled={closed}>
          <IconPlusCircle size={19} /> {comiTudo ? "Adicionar" : "Adicionar alimentos"}
        </button>
      </div>
    </section>
  );
}

function EntryRow({
  entry: e,
  open,
  closed,
  busy,
  onToggle,
  onEaten,
  onSkip,
  onReset,
  onAdjust,
  onRemove,
}: {
  entry: DiaryEntry;
  open: boolean;
  closed: boolean;
  busy: boolean;
  onToggle: () => void;
  onEaten: () => void;
  onSkip: () => void;
  onReset: () => void;
  onAdjust: (grams: number, estimated?: boolean) => void;
  onRemove: () => void;
}) {
  const [g, setG] = useState<number>(e.consumed_grams ?? e.planned_grams ?? 0);
  useEffect(() => setG(e.consumed_grams ?? e.planned_grams ?? 0), [e.consumed_grams, e.planned_grams]);

  const mostradas = e.status === "planned" || e.status === "skipped" ? e.planned_grams : e.consumed_grams;
  const kcalMostrada = e.status === "skipped" ? 0 : e.nutrients.kcal;
  const classe = e.status === "planned" ? "is-planned" : e.status === "skipped" ? "is-skipped" : "";

  // A marca é o toque único que o produto promete: prevista vira comida, comida volta atrás.
  // Fora do plano não tem para onde voltar, então lá ela é só um símbolo.
  const marca =
    e.status === "planned"
      ? { acao: onEaten, rotulo: `${e.name}: previsto. Marcar como comido.` }
      : e.status === "skipped"
        ? { acao: onReset, rotulo: `${e.name}: pulei. Voltar a previsto.` }
        : e.status === "eaten_as_planned" || e.status === "adjusted"
          ? { acao: onReset, rotulo: `${e.name}: comido. Desfazer.` }
          : null;

  return (
    <div className={classe} style={{ background: open ? "var(--card-2)" : undefined, borderRadius: 12, margin: "0 -6px", padding: "0 6px" }}>
      <div className="food-row" style={{ gridTemplateColumns: "40px 1fr", alignItems: "center", gap: 4 }}>
        {marca && !closed ? (
          <button
            aria-label={marca.rotulo}
            disabled={busy}
            onClick={marca.acao}
            style={{ display: "grid", placeItems: "center", height: 44, marginLeft: -8 }}
          >
            <StateMark status={e.status} estimated={e.estimated} silent />
          </button>
        ) : (
          <span style={{ display: "grid", placeItems: "center", height: 44, marginLeft: -8 }}>
            <StateMark status={e.status} estimated={e.estimated} />
          </span>
        )}
        <button
          className="w-full text-left grid items-center"
          style={{ gridTemplateColumns: "1fr auto", gap: 12 }}
          aria-expanded={open}
          // sem isto o nome acessível sai "Batata Doce 50 g 39 9,2 0,3 0,1"
          aria-label={`${e.name}, ${fmtGrams(mostradas)} g, ${fmtKcal(kcalMostrada)} kcal. Abrir ajustes.`}
          onClick={onToggle}
        >
          <span className="min-w-0">
            <span className="food-name block truncate">{e.name}</span>
            <span className="food-sub">
              <span className="num">{fmtGrams(mostradas)} g</span>
              {e.status === "adjusted" && e.planned_grams != null && (
                <> · plano <span className="num">{fmtGrams(e.planned_grams)}</span></>
              )}
              {e.status === "extra" && " · fora do plano"}
              {e.estimated && " · estimado"}
            </span>
          </span>
          <span className="text-right">
            <span className="food-kcal num block">{fmtKcal(kcalMostrada)}</span>
            {/* a inicial junto do número: cor sozinha morre no sol e não chega a quem não a vê */}
            <span className="food-macros" style={{ justifyContent: "flex-end" }} aria-hidden="true">
              {MACROS.map((m) => (
                <span key={m.key} style={{ color: `var(${m.texto})` }}>
                  {m.nome[0]} <span className="num">{fmtGrams(e.nutrients[m.key], 1)}</span>
                </span>
              ))}
            </span>
          </span>
        </button>
      </div>

      {open && !closed && (
        <div className="grid gap-2.5 pb-3" style={{ paddingLeft: 30 }}>
          {e.status === "planned" && (
            <div className="flex gap-2">
              <button className="btn btn-primary btn-sm" style={{ flex: 1 }} onClick={onEaten} disabled={busy}>
                Comi
              </button>
              <button className="btn btn-sm" onClick={() => onAdjust(g)} disabled={busy || g === e.planned_grams}>
                Ajustar
              </button>
              <button className="btn btn-ghost btn-sm" onClick={onSkip} disabled={busy}>
                Pular
              </button>
            </div>
          )}
          {(e.status === "planned" || e.status === "adjusted" || e.status === "extra") && (
            <div className="flex items-center gap-2">
              <span style={{ fontSize: 13, fontWeight: 700, color: "var(--ink-3)" }}>gramas</span>
              <CampoNumero
                className="field num"
                style={{ width: 104, padding: "8px 10px" }}
                value={g}
                onChange={setG}
                aria-label="gramas"
              />
              {e.status !== "planned" && (
                <button className="btn btn-sm" onClick={() => onAdjust(g, false)} disabled={busy || g === e.consumed_grams}>
                  {e.estimated ? "Confirmar" : "Salvar"}
                </button>
              )}
            </div>
          )}
          <div className="flex gap-2">
            {(e.status === "eaten_as_planned" || e.status === "adjusted" || e.status === "skipped") && (
              <button className="btn btn-ghost btn-sm" onClick={onReset} disabled={busy}>
                <IconUndo size={15} /> voltar a previsto
              </button>
            )}
            {e.status === "extra" && (
              <button className="btn btn-danger btn-sm" onClick={onRemove} disabled={busy}>
                apagar
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function OpenDay({
  date,
  hasTargets,
  onOpened,
}: {
  date: string;
  hasTargets: boolean;
  onOpened: (d: DiaryDay) => void;
}) {
  const plans = useQuery({ queryKey: ["plan-days"], queryFn: () => get<PlanDay[]>("/plan/days") });
  const [choice, setChoice] = useState<string | null | undefined>(undefined);
  const open = useMutation({
    mutationFn: () => post<DiaryDay>(`/diary/${date}/open`, { plan_day_id: choice === undefined ? null : (choice ?? "") }),
    onSuccess: (d) => onOpened(d),
  });

  if (!hasTargets) {
    return (
      <section className="card card-pad mt-4 grid gap-2 enter">
        <h2 style={{ fontSize: 16, fontWeight: 800 }}>Sem meta para este dia</h2>
        <p style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 14 }}>
          Defina o perfil e um período de meta em Ajustes antes de abrir o dia.
        </p>
      </section>
    );
  }

  return (
    <section className="card card-pad mt-4 grid gap-3 enter" aria-label="abrir o dia">
      <div>
        <h2 style={{ fontSize: 16, fontWeight: 800 }}>Abrir {dayMonth(date)}</h2>
        <p style={{ color: "var(--ink-2)", fontWeight: 600, fontSize: 14 }}>
          Abrir congela a meta do dia e traz o dia-modelo como refeições previstas.
        </p>
      </div>
      <div className="grid gap-1.5">
        <Radio checked={choice === undefined} onChange={() => setChoice(undefined)} label="Da semana-padrão" />
        {(plans.data ?? []).map((p) => (
          <Radio
            key={p.id}
            checked={choice === p.id}
            onChange={() => setChoice(p.id)}
            label={p.name}
            right={`${fmtKcal(p.total.kcal)} kcal`}
          />
        ))}
        <Radio checked={choice === null} onChange={() => setChoice(null)} label="Sem plano (registro livre)" />
      </div>
      {open.isError && <p role="alert" style={{ color: "var(--over)", fontWeight: 600 }}>{(open.error as Error).message}</p>}
      <button className="btn btn-primary" style={{ minHeight: 48 }} onClick={() => open.mutate()} disabled={open.isPending}>
        Abrir o dia
      </button>
    </section>
  );
}

function Radio({
  checked,
  onChange,
  label,
  right,
}: {
  checked: boolean;
  onChange: () => void;
  label: string;
  right?: string;
}) {
  return (
    <label
      className="flex items-center justify-between gap-3"
      style={{
        padding: "10px 12px",
        borderRadius: 12,
        background: checked ? "var(--brand-wash)" : "var(--card-2)",
        cursor: "pointer",
        fontWeight: 700,
      }}
    >
      <span className="flex items-center gap-2.5">
        <input type="radio" name="plan" checked={checked} onChange={onChange} style={{ width: 18, height: 18 }} />
        {label}
      </span>
      {right && (
        <span className="num" style={{ color: "var(--ink-3)", fontWeight: 700 }}>
          {right}
        </span>
      )}
    </label>
  );
}
