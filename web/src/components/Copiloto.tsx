/** Training summary with comparisons over equally elapsed periods. */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { get } from "../lib/api";
import type { CopilotQuoteData, CopilotSummary } from "../lib/types";
import { IconCheck } from "../lib/icons";
import { Segmented } from "./Segmented";

type Period = keyof CopilotSummary;
const OPTIONS: { value: Period; label: string }[] = [
  { value: "day", label: "Hoje" },
  { value: "week", label: "Semana" },
  { value: "month", label: "Mês" },
  { value: "year", label: "Ano" },
];
const volume = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });

function difference(value: number, previous: number, unit: string, plural: string): string {
  const delta = Math.abs(value - previous);
  if (delta === 0) return `Mesmo número de ${plural}`;
  return `${volume.format(delta)} ${delta === 1 ? unit : plural} a ${value > previous ? "mais" : "menos"}`;
}

function volumeDifference(value: number, previous: number): string {
  const delta = Math.abs(value - previous);
  if (delta === 0) return "Mesmo volume";
  return `${volume.format(delta)} kg a ${value > previous ? "mais" : "menos"}`;
}

function Metric({ title, value, comparison }: { title: string; value: string; comparison?: string }) {
  return (
    <div style={{ background: "var(--card-2)", borderRadius: 14, padding: "10px 9px", minWidth: 0 }}>
      <div style={{ fontSize: 11.5, fontWeight: 800, color: "var(--ink-3)" }}>{title}</div>
      <div className="num" style={{ fontSize: 17, fontWeight: 800, paddingTop: 2 }}>{value}</div>
      {comparison && <div style={{ color: "var(--ink-2)", fontSize: 11.5, lineHeight: 1.3, paddingTop: 3 }}>{comparison}</div>}
    </div>
  );
}

export function CopilotQuote({ quote }: { quote?: CopilotQuoteData }) {
  if (!quote) return null;
  return (
    <figure style={{ borderTop: "1px solid var(--line)", margin: "12px 0 0", paddingTop: 10, overflowWrap: "break-word" }}>
      <blockquote style={{ color: "var(--ink-2)", fontSize: 12.5, fontWeight: 600, lineHeight: 1.45 }}>
        “{quote.text}”
      </blockquote>
      <figcaption style={{ color: "var(--ink-3)", fontSize: 11.5, fontWeight: 700, paddingTop: 4 }}>
        {quote.author} · {quote.source}
      </figcaption>
    </figure>
  );
}

export function Copiloto({ weekVolumeByMuscle }: { weekVolumeByMuscle?: Record<string, number> }) {
  const [selected, setSelected] = useState<Period>("day");
  const summary = useQuery({ queryKey: ["copilot-summary"], queryFn: () => get<CopilotSummary>("/copilot/summary") });
  const period = summary.data?.[selected];
  const positive = period?.message.kind === "improved" || period?.message.kind === "ahead";
  const current = period?.current;
  const previous = period?.previous;

  return (
    <section className="card card-pad enter copiloto" aria-label="copiloto">
      <h2 style={{ fontSize: 17, fontWeight: 800, marginBottom: 12 }}>Copiloto</h2>
      <Segmented options={OPTIONS} value={selected} onChange={setSelected} label="Período do Copiloto" />
      {summary.isPending ? (
        <div className="grid gap-2 pt-4" aria-label="carregando Copiloto">
          <div className="skeleton" style={{ height: 56 }} />
          <div className="skeleton" style={{ height: 82 }} />
        </div>
      ) : summary.isError ? (
        <p className="pt-4" role="status" style={{ color: "var(--ink-2)", fontSize: 13.5 }}>
          Não foi possível carregar o Copiloto agora.
        </p>
      ) : period && current && previous && (
        <>
          <div className="pt-4" aria-live="polite">
            <h3 className="flex items-center gap-2" style={{ color: positive ? "var(--ok)" : "var(--ink)", fontSize: 17, fontWeight: 800 }}>
              {positive && <IconCheck size={19} />}{period.message.title}
            </h3>
            <p style={{ color: "var(--ink-2)", fontSize: 13.5, fontWeight: 600, paddingTop: 4 }}>
              {period.message.text}
            </p>
            {selected === "day" && <CopilotQuote quote={summary.data.day.quote} />}
          </div>
          <div className="grid grid-cols-3 gap-2 pt-4">
            {selected === "day" ? (
              <>
                <Metric title="Séries" value={String(current.sets_done)} />
                <Metric title="Volume" value={`${volume.format(current.volume_kg)} kg`} />
                <Metric title="Superou" value={String(summary.data.day.improved_exercises.length)}
                  comparison={summary.data.day.improved_exercises.length === 1 ? "exercício" : "exercícios"} />
              </>
            ) : (
              <>
                <Metric title="Treinos" value={String(current.training_days)}
                  comparison={difference(current.training_days, previous.training_days, "treino", "treinos")} />
                <Metric title="Séries" value={String(current.sets_done)}
                  comparison={difference(current.sets_done, previous.sets_done, "série", "séries")} />
                <Metric title="Volume" value={`${volume.format(current.volume_kg)} kg`}
                  comparison={volumeDifference(current.volume_kg, previous.volume_kg)} />
              </>
            )}
          </div>
          {selected === "week" && weekVolumeByMuscle && Object.keys(weekVolumeByMuscle).length > 0 && (
            <div className="flex flex-wrap gap-2 pt-3" aria-label="volume por músculo nesta semana">
              {Object.entries(weekVolumeByMuscle).sort((a, b) => b[1] - a[1]).map(([muscle, kg]) => (
                <span key={muscle} className="pill">{muscle} <span className="num">{volume.format(kg)} kg</span></span>
              ))}
            </div>
          )}
          <p style={{ color: "var(--ink-3)", fontSize: 12.5, fontWeight: 600, paddingTop: 14 }}>
            Comida registrada em {current.diary_days} {current.diary_days === 1 ? "dia" : "dias"}
          </p>
        </>
      )}
    </section>
  );
}
