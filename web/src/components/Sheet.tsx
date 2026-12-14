/** A folha que sobe: uma por vez, fecha no toque fora ou no Esc.
 *
 *  `aria-modal` é uma promessa de que nada atrás existe enquanto ela está aberta.
 *  Quem promete, cumpre: o foco entra, o Tab circula dentro, o fundo não rola nem
 *  é tabulável, e ao fechar o foco volta para quem abriu.
 */
import { useEffect, useRef, type CSSProperties, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { IconClose } from "../lib/icons";

type Props = {
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  footerStyle?: CSSProperties;
};

const FOCAVEIS =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function Sheet({ title, subtitle, onClose, children, footer, footerStyle }: Props) {
  const folha = useRef<HTMLDivElement>(null);

  // trava o mundo de trás enquanto a folha está aberta
  useEffect(() => {
    const antes = document.activeElement as HTMLElement | null;
    const app = document.getElementById("root");
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    app?.setAttribute("inert", "");
    return () => {
      document.body.style.overflow = overflow;
      app?.removeAttribute("inert");
      antes?.focus?.();
    };
  }, []);

  // o foco entra na folha — e volta a entrar quando ela troca de passo, senão ele
  // cai no body no meio de um registro e o teclado recomeça do topo da página
  useEffect(() => {
    // se um campo lá dentro já tomou o foco (a busca faz isso), respeita.
    // Senão, o foco vai para a própria folha: ela se anuncia sem abrir teclado.
    if (folha.current?.contains(document.activeElement)) return;
    folha.current?.focus();
  }, [title]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") return onClose();
      if (e.key !== "Tab" || !folha.current) return;
      const lista = [...folha.current.querySelectorAll<HTMLElement>(FOCAVEIS)].filter(
        (el) => el.offsetParent !== null,
      );
      if (lista.length === 0) return;
      const primeiro = lista[0];
      const ultimo = lista[lista.length - 1];
      const atual = document.activeElement;
      if (e.shiftKey && (atual === primeiro || atual === folha.current)) {
        e.preventDefault();
        ultimo.focus();
      } else if (!e.shiftKey && atual === ultimo) {
        e.preventDefault();
        primeiro.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  // fora do #root para que o `inert` do app não desligue a própria folha
  return createPortal(
    <>
      <div className="sheet-backdrop" onClick={onClose} aria-hidden="true" />
      <div className="sheet" role="dialog" aria-modal="true" aria-label={title} ref={folha} tabIndex={-1}>
        <div className="sheet-grip" aria-hidden="true" />
        <div className="flex items-start justify-between gap-3 px-5 pt-2 pb-3">
          <div className="min-w-0">
            <h2 style={{ fontSize: 18, fontWeight: 800, letterSpacing: "-0.01em" }}>{title}</h2>
            {subtitle && (
              <p style={{ fontSize: 13, fontWeight: 600, color: "var(--ink-3)", lineHeight: 1.35 }}>
                {subtitle}
              </p>
            )}
          </div>
          <button className="btn btn-ghost btn-sm btn-pill" onClick={onClose} aria-label="Fechar">
            <IconClose size={18} />
          </button>
        </div>
        {children}
        {footer && (
          <div
            className="grid gap-2 px-5 pt-3 pb-4"
            style={{ flex: "none", borderTop: "1px solid var(--line)", ...footerStyle }}
          >
            {footer}
          </div>
        )}
      </div>
    </>,
    document.body,
  );
}
