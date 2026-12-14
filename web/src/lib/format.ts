const kcalFmt = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
const gFmt = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });
const g0Fmt = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });

export const kcal = (n: number | null | undefined) => (n == null ? "—" : kcalFmt.format(n));
export const grams = (n: number | null | undefined, dp: 0 | 1 = 0) =>
  n == null ? "—" : (dp ? gFmt : g0Fmt).format(n);
export const signed = (n: number) => (n > 0 ? `+${kcalFmt.format(n)}` : kcalFmt.format(n));

const WEEKDAYS = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
const WEEKDAYS_LONG = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];

/** Data civil de hoje no fuso do aparelho (o app é usado em Cuiabá; a API decide o dia pelo mesmo fuso). */
export function todayISO(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function parseISO(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function shiftISO(iso: string, days: number): string {
  const d = parseISO(iso);
  d.setDate(d.getDate() + days);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export const weekdayShort = (iso: string) => WEEKDAYS[parseISO(iso).getDay()];
export const weekdayLong = (iso: string) => WEEKDAYS_LONG[parseISO(iso).getDay()];
export const dayMonth = (iso: string) => {
  const d = parseISO(iso);
  return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}`;
};
export const fullDate = (iso: string) => {
  const d = parseISO(iso);
  return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}/${d.getFullYear()}`;
};
