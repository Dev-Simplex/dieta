/** O painel de descanso mora no encaixe de ação, acima de "Terminar treino": é o estado da
 *  sessão agora, não uma segunda ação flutuando sobre o conteúdo. A conta está em `lib/descanso`. */
import { useEffect, useState } from "react";
import { EXTRA_S, minSeg, type Descanso } from "../lib/descanso";

export function PainelDescanso({ d }: { d: Descanso }) {
  const aviso = !d.ativo ? "" : d.acabou ? "Descanso acabou" : `Descanso de ${minSeg(d.totalS)}`;
  return (
    <>
      {/* a região fica sempre montada: leitor de tela não anuncia região que já nasce com texto */}
      <span className="sr-only" aria-live="polite">
        {aviso}
      </span>
      {d.ativo && <Painel d={d} />}
    </>
  );
}

/** Relógio do painel, a cada 250 ms; nasce com a hora certa porque o painel monta quando o descanso abre. */
function useAgora() {
  const [agora, setAgora] = useState(() => Date.now());
  useEffect(() => {
    const tique = () => setAgora(Date.now());
    const id = window.setInterval(tique, 250);
    document.addEventListener("visibilitychange", tique);
    return () => {
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", tique);
    };
  }, []);
  return agora;
}

function Painel({ d }: { d: Descanso }) {
  const agora = useAgora();
  const totalMs = d.totalS * 1000;
  // até o primeiro tique depois de recomeçar, o relógio está um pouco atrás; o teto evita mostrar mais que o total
  const restanteMs = d.acabou ? 0 : Math.min(totalMs, Math.max(0, d.fim - agora));
  const fracao = totalMs > 0 ? restanteMs / totalMs : 0;

  return (
    <div className="enter" style={{ background: "var(--card-2)", borderRadius: 14, padding: "10px 12px" }}>
      <div className="flex items-center gap-2">
        <div className="min-w-0 grow">
          <div style={{ fontSize: 12.5, fontWeight: 700, color: d.acabou ? "var(--ink)" : "var(--ink-3)" }}>
            {d.acabou ? "Descanso acabou: próxima série" : "Descanso"}
          </div>
          <div
            role="timer"
            className="num"
            style={{ fontSize: 30, fontWeight: 800, lineHeight: 1.05, letterSpacing: "-0.02em" }}
          >
            {minSeg(Math.ceil(restanteMs / 1000))}
          </div>
        </div>
        <button
          className="btn btn-sm"
          disabled={d.acabou}
          onClick={d.mais}
          aria-label={`mais ${EXTRA_S} segundos de descanso`}
        >
          +{EXTRA_S} s
        </button>
        <button
          className="btn btn-ghost btn-sm"
          onClick={d.fechar}
          aria-label={d.acabou ? "fechar o aviso de descanso" : "pular o descanso"}
        >
          {d.acabou ? "Fechar" : "Pular"}
        </button>
      </div>
      <div className="meter" style={{ marginTop: 8 }} aria-hidden="true">
        <i style={{ background: "var(--brand)", transform: `scaleX(${fracao})` }} />
      </div>
    </div>
  );
}
