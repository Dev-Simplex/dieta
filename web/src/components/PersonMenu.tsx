/** A pessoa no cabeçalho: abre um menu curto (quem, tema, ajustes, sair com confirmação). */
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import type { User } from "../lib/types";
import { applyTheme, readTheme, type ThemeMode } from "../lib/theme";
import { IconMore } from "../lib/icons";

type Props = { user: User | null; onLogout: () => Promise<void> | void };

const MODES: { value: ThemeMode; label: string }[] = [
  { value: "system", label: "Sistema" },
  { value: "light", label: "Claro" },
  { value: "dark", label: "Escuro" },
];

export function PersonMenu({ user, onLogout }: Props) {
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [mode, setMode] = useState<ThemeMode>(() => readTheme());
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) {
      setConfirm(false);
      return;
    }
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        className="topbar-btn"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={user ? `${user.name}: conta, tema e ajustes` : "conta"}
        onClick={() => setOpen((o) => !o)}
      >
        <IconMore size={20} />
      </button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 z-40 grid gap-3 enter"
          style={{
            top: "calc(100% + 8px)",
            width: 232,
            background: "var(--card)",
            color: "var(--ink)",
            borderRadius: 16,
            padding: 14,
            boxShadow: "var(--shadow-lift)",
          }}
        >
          <div>
            <div style={{ fontWeight: 800 }}>{user?.name}</div>
            <div className="num" style={{ fontSize: 12, color: "var(--ink-3)", fontWeight: 600 }}>
              {user?.email}
            </div>
          </div>
          <div className="grid gap-1.5">
            <span style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-3)" }}>Tema</span>
            <div className="seg" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
              {MODES.map((m) => (
                <button
                  key={m.value}
                  role="menuitemradio"
                  aria-checked={mode === m.value}
                  aria-pressed={mode === m.value}
                  onClick={() => {
                    setMode(m.value);
                    applyTheme(m.value);
                  }}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>
          <button
            role="menuitem"
            className="btn btn-sm"
            onClick={() => {
              setOpen(false);
              nav("/ajustes");
            }}
          >
            Metas e perfil
          </button>
          {!confirm ? (
            <button role="menuitem" className="btn btn-sm btn-ghost" onClick={() => setConfirm(true)}>
              Sair
            </button>
          ) : (
            <button role="menuitem" className="btn btn-sm btn-danger" onClick={() => onLogout()}>
              Confirmar saída
            </button>
          )}
        </div>
      )}
    </div>
  );
}
