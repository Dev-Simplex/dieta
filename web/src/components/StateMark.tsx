import type { EntryStatus } from "../lib/types";
import { IconCheck, IconMinus } from "../lib/icons";

type Props = { status: EntryStatus; estimated?: boolean; silent?: boolean };

const NOMES: Record<EntryStatus, string> = {
  planned: "previsto",
  eaten_as_planned: "comi como planejado",
  adjusted: "comi com ajuste",
  skipped: "pulei",
  extra: "fora do plano",
};

/** A marca diz uma coisa só: já entrou na conta ou não. A procedência vem na linha de baixo. */
export function StateMark({ status, estimated, silent }: Props) {
  const consumed = status === "eaten_as_planned" || status === "adjusted" || status === "extra";
  const skipped = status === "skipped";

  return (
    <span
      // dentro de um botão quem fala é o rótulo do botão; aqui o símbolo cala
      role={silent ? undefined : "img"}
      aria-hidden={silent || undefined}
      aria-label={silent ? undefined : `${NOMES[status]}${estimated ? ", estimado" : ""}`}
      style={{
        width: 24,
        height: 24,
        borderRadius: 999,
        display: "grid",
        placeItems: "center",
        flex: "none",
        background: consumed ? "var(--brand)" : "transparent",
        color: consumed ? "var(--brand-ink)" : "var(--ink-3)",
        border: consumed
          ? "none"
          : `2px ${estimated ? "dashed" : "solid"} ${skipped ? "var(--line-strong)" : "var(--line-strong)"}`,
        boxShadow: estimated && consumed ? "0 0 0 2px var(--card), 0 0 0 4px var(--fat)" : "none",
        transition: "background-color var(--base) var(--ease), border-color var(--base) var(--ease)",
      }}
    >
      {consumed && <IconCheck size={15} />}
      {skipped && <IconMinus size={14} />}
    </span>
  );
}
