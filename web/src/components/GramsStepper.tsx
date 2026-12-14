/** Quantas gramas: dois botões redondos e o número grande no meio. */
import { CampoNumero } from "./CampoNumero";
import { IconMinus, IconPlus } from "../lib/icons";

export function GramsStepper({ grams, onChange }: { grams: number; onChange: (g: number) => void }) {
  const step = grams >= 100 ? 25 : 10;
  // O painel em volta é --card-2: se o botão também fosse, ele sumia. Aqui ele é
  // cartão com contorno, e aparece tanto no branco quanto no painel claro.
  const round = {
    width: 52,
    height: 52,
    borderRadius: 999,
    display: "grid",
    placeItems: "center",
    background: "var(--card)",
    border: "1.5px solid var(--line-strong)",
    color: "var(--ink)",
  } as const;

  return (
    <div className="flex items-center justify-between gap-3">
      <button style={round} onClick={() => onChange(Math.max(0, grams - step))} aria-label="menos">
        <IconMinus size={22} />
      </button>
      <label className="grid justify-items-center flex-1">
        <span className="sr-only">gramas</span>
        <CampoNumero
          className="num"
          style={{
            width: "100%",
            textAlign: "center",
            fontSize: 38,
            fontWeight: 800,
            letterSpacing: "-0.02em",
            background: "none",
            border: 0,
            outline: "none",
            color: "var(--ink)",
          }}
          value={grams}
          onChange={onChange}
        />
        <span style={{ fontSize: 12.5, fontWeight: 700, color: "var(--ink-3)", marginTop: -4 }}>gramas</span>
      </label>
      <button style={round} onClick={() => onChange(grams + step)} aria-label="mais">
        <IconPlus size={22} />
      </button>
    </div>
  );
}
