/** Tema: sistema (padrão), claro ou escuro. Guardado no aparelho. */

export type ThemeMode = "system" | "light" | "dark";
const KEY = "dieta.theme";

export function readTheme(): ThemeMode {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

export function applyTheme(mode: ThemeMode) {
  const root = document.documentElement;
  if (mode === "system") delete root.dataset.theme;
  else root.dataset.theme = mode;
  try {
    if (mode === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, mode);
  } catch {
    /* sem armazenamento: vale só nesta visita */
  }
}

export function applyStoredTheme() {
  const mode = readTheme();
  if (mode !== "system") document.documentElement.dataset.theme = mode;
}
