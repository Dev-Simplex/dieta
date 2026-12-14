/** Seletor de faixa de refeição. */
import type { Slot } from "../lib/types";
import { Segmented } from "./Segmented";

const SHORT: Record<string, string> = {
  "Café da Manhã": "Café",
  "Café da manhã": "Café",
  "Pré-treino": "Pré",
};

export function SlotPicker({
  slots,
  value,
  onChange,
}: {
  slots: Slot[];
  value: string;
  onChange: (id: string) => void;
}) {
  return (
    <Segmented
      label="Faixa da refeição"
      columns={Math.min(slots.length, 6)}
      value={value}
      onChange={onChange}
      options={slots.map((s) => ({ value: s.id, label: SHORT[s.name] ?? s.name }))}
    />
  );
}
