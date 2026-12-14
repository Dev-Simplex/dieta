/** Peso: os pontos são o que a balança disse; a linha é a tendência.
 *
 *  O desenho existe para separar as duas coisas — a pesagem do dia sobe e desce com
 *  água e sal, e é a linha que responde se está funcionando.
 */
import type { Weighing } from "../lib/types";
import { dayMonth } from "../lib/format";

const W = 320;
const H = 120;
const PAD = 8;

export function WeightChart({ days }: { days: Weighing[] }) {
  const pontos = days.filter((d) => d.trend_kg != null);
  if (pontos.length < 2) {
    return (
      <p style={{ color: "var(--ink-3)", fontWeight: 600, fontSize: 13.5, padding: "18px 0" }}>
        Duas pesagens e a tendência aparece aqui.
      </p>
    );
  }

  const valores = pontos.flatMap((d) => [d.kg, d.trend_kg as number]);
  const min = Math.min(...valores);
  const max = Math.max(...valores);
  const span = max - min || 1;
  const t0 = new Date(pontos[0].date).getTime();
  const t1 = new Date(pontos[pontos.length - 1].date).getTime();
  const dt = t1 - t0 || 1;

  const x = (iso: string) => PAD + ((new Date(iso).getTime() - t0) / dt) * (W - PAD * 2);
  const y = (kg: number) => PAD + (1 - (kg - min) / span) * (H - PAD * 2);

  const linha = pontos.map((d) => `${x(d.date).toFixed(1)},${y(d.trend_kg as number).toFixed(1)}`).join(" ");
  const ultimo = pontos[pontos.length - 1];

  return (
    <div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        width="100%"
        height={H}
        role="img"
        aria-label={`tendência de peso de ${dayMonth(pontos[0].date)} a ${dayMonth(ultimo.date)}`}
        style={{ display: "block", overflow: "visible" }}
      >
        <polyline
          points={linha}
          fill="none"
          stroke="var(--brand)"
          strokeWidth={2.5}
          strokeLinecap="round"
          strokeLinejoin="round"
          vectorEffect="non-scaling-stroke"
        />
        {pontos.map((d) => (
          <circle key={d.date} cx={x(d.date)} cy={y(d.kg)} r={3} fill="var(--line-strong)" />
        ))}
        <circle
          cx={x(ultimo.date)}
          cy={y(ultimo.trend_kg as number)}
          r={5}
          fill="var(--brand)"
          stroke="var(--card)"
          strokeWidth={2.5}
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      <div className="flex justify-between pt-1" style={{ fontSize: 11.5, fontWeight: 700, color: "var(--ink-3)" }}>
        <span className="num">{dayMonth(pontos[0].date)}</span>
        <span style={{ color: "var(--brand-on-card)" }}>— tendência · • pesagem</span>
        <span className="num">{dayMonth(ultimo.date)}</span>
      </div>
    </div>
  );
}
