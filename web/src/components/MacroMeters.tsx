/** Os três macros no alto: nome na cor do macro, valor sobre meta, e a barra do consumido
 *  com o previsto atrás em transparência. Caloria vem embaixo, em tinta, sem disputar matiz. */
import type { Nutrients, Targets } from "../lib/types";
import { grams as fmtGrams, kcal as fmtKcal } from "../lib/format";
import { CountUp } from "./CountUp";

export const MACROS = [
  { key: "carb_g", nome: "Carboidratos", cor: "--carb", texto: "--carb-text" },
  { key: "protein_g", nome: "Proteína", cor: "--protein", texto: "--protein-text" },
  { key: "fat_g", nome: "Gordura", cor: "--fat", texto: "--fat-text" },
] as const;

/** O previsto: listras a 45° na cor do macro, reveladas só na faixa que lhe cabe. */
const listras = (cor: string) => ({
  background: `repeating-linear-gradient(45deg, color-mix(in srgb, ${cor} 55%, transparent) 0 3px, transparent 3px 6px)`,
});
const recorte = (inicio: number, largura: number) =>
  `inset(0 ${Math.max(0, 100 - inicio - largura)}% 0 ${inicio}%)`;

export function MacroMeters({
  consumed,
  pending,
  target,
}: {
  consumed: Nutrients;
  pending: Nutrients;
  target: Targets;
}) {
  const kc = target.kcal > 0 ? Math.min((consumed.kcal / target.kcal) * 100, 100) : 0;
  const kp = target.kcal > 0 ? Math.min((pending.kcal / target.kcal) * 100, 100 - kc) : 0;

  return (
    <div className="grid gap-3">
      <div className="grid gap-3" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
        {MACROS.map((m) => {
          const c = consumed[m.key];
          const p = pending[m.key];
          const t = target[m.key];
          const pc = t > 0 ? Math.min((c / t) * 100, 100) : 0;
          const pp = t > 0 ? Math.min((p / t) * 100, 100 - pc) : 0;
          const over = t > 0 && c > t;
          return (
            <div className="macro" key={m.key}>
              <div className="macro-name" style={{ color: `var(${m.texto})` }}>
                {m.nome}
              </div>
              <div className="macro-val num" style={{ color: over ? "var(--over)" : "var(--ink)" }}>
                <CountUp value={c} format={(n) => fmtGrams(n)} />
                <span style={{ color: "var(--ink-3)", fontWeight: 700 }}> / {fmtGrams(t)} g</span>
              </div>
              <div className="meter">
                <span style={{ ...listras(`var(${m.cor})`), clipPath: recorte(pc, pp) }} />
                <i
                  style={{
                    transform: `scaleX(${pc / 100})`,
                    background: over ? "var(--over)" : `var(${m.cor})`,
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>

      <div className="grid gap-1.5">
        <div className="meter">
          <span style={{ ...listras("var(--ink)"), clipPath: recorte(kc, kp) }} />
          <i
            style={{
              transform: `scaleX(${kc / 100})`,
              background: consumed.kcal > target.kcal ? "var(--over)" : "var(--ink)",
            }}
          />
        </div>
        <div className="text-center num" style={{ fontSize: 14, fontWeight: 800 }}>
          <CountUp value={consumed.kcal} format={(n) => fmtKcal(n)} />
          <span style={{ color: "var(--ink-3)" }}> / {fmtKcal(target.kcal)} kcal</span>
        </div>
      </div>
    </div>
  );
}
