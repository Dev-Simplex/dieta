/** Últimos sete dias: barra arredondada por dia, a meta como linha tracejada. */
import type { HistoryDay } from "../lib/types";
import { kcal, weekdayShort } from "../lib/format";

const ALTURA = 92; // px da área do gráfico — o piso da barra é escrito em % dessa altura

export function Histogram({ days, today }: { days: HistoryDay[]; today: string }) {
  const targets = days.map((d) => d.target_kcal ?? 0);
  const values = days.map((d) => (d.consumed_kcal ?? 0) + (d.date === today ? (d.pending_kcal ?? 0) : 0));
  const max = Math.max(...targets, ...values, 1) * 1.12;

  return (
    <div aria-label="consumo dos últimos dias">
      <div
        className="grid items-end gap-2"
        style={{ gridTemplateColumns: `repeat(${days.length}, 1fr)`, height: ALTURA }}
      >
        {days.map((d) => {
          const consumed = d.consumed_kcal ?? 0;
          const pending = d.date === today ? (d.pending_kcal ?? 0) : 0;
          const target = d.target_kcal ?? 0;
          const piso = ((d.opened ? 4 : 3) / ALTURA) * 100; // dia sem nada ainda aparece
          const hC = Math.max((consumed / max) * 100, piso);
          const hP = (pending / max) * 100;
          const yT = 100 - (target / max) * 100;
          const over = target > 0 && consumed > target;
          const isToday = d.date === today;
          return (
            <div key={d.date} className="relative h-full">
              {d.opened && target > 0 && (
                <span
                  aria-hidden="true"
                  style={{
                    position: "absolute",
                    left: -2,
                    right: -2,
                    top: `${yT}%`,
                    borderTop: "2px dashed var(--line-strong)",
                  }}
                />
              )}
              {/* As três faixas são linhas da grade: animar grid-template-rows sobe a barra
                  sem alterar a altura de ninguém, e o vazio de cima empurra tudo para baixo. */}
              <div
                className="absolute inset-x-0 bottom-0 grid"
                style={{
                  height: "100%",
                  gridTemplateRows: `${Math.max(0, 100 - hC - hP)}% ${hP}% ${hC}%`,
                  transition: "grid-template-rows var(--slow) var(--ease)",
                }}
              >
                <span aria-hidden="true" />
                {/* o previsto de hoje: listras na cor da marca, leves, atrás do que já foi comido */}
                <span
                  style={{
                    background: `repeating-linear-gradient(45deg, color-mix(in srgb, var(--brand) 38%, transparent) 0 3px, transparent 3px 6px)`,
                    borderRadius: "8px 8px 0 0",
                  }}
                />
                <span
                  style={{
                    background: !d.opened
                      ? "var(--line)"
                      : over
                        ? "var(--over)"
                        : isToday
                          ? "var(--brand)"
                          : "var(--ink-2)",
                    borderRadius: pending > 0 ? "0 0 8px 8px" : 8,
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>
      <div className="grid gap-2 pt-2" style={{ gridTemplateColumns: `repeat(${days.length}, 1fr)` }}>
        {days.map((d) => (
          <div key={d.date} className="text-center">
            <div
              style={{
                fontSize: 11.5,
                fontWeight: 700,
                color: d.date === today ? "var(--brand)" : "var(--ink-3)",
              }}
            >
              {weekdayShort(d.date)}
            </div>
            <div className="num" style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ink-3)" }}>
              {d.opened ? kcal(d.consumed_kcal) : "·"}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
