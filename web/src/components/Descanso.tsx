/** O painel de descanso mora no encaixe de ação, acima de "Terminar treino": é o estado da
 *  sessão agora, não uma segunda ação flutuando sobre o conteúdo. A conta está em `lib/descanso`. */
import { useEffect, useState } from "react";
import { pedirPermissao, podePedirPermissao } from "../lib/aviso";
import { EXTRA_S, minSeg, type Descanso } from "../lib/descanso";
import { IconBell } from "../lib/icons";

export type ProximaSerie = { numero: number; total: number | null } | "concluido" | null;

export function PainelDescanso({ d, proxima }: { d: Descanso; proxima: ProximaSerie }) {
  const aviso = !d.ativo ? "" : d.acabou ? "Descanso acabou" : `Descanso de ${minSeg(d.totalS)}`;
  return (
    <>
      {/* a região fica sempre montada: leitor de tela não anuncia região que já nasce com texto */}
      <span className="sr-only" aria-live="polite">
        {aviso}
      </span>
      {d.ativo && <Painel d={d} proxima={proxima} />}
    </>
  );
}

/** Relógio do painel, a cada 250 ms enquanto conta; nasce com a hora certa porque o painel monta quando o
 *  descanso abre, e para no aviso de fim, que não tem mais o que contar. */
function useAgora(ligado: boolean) {
  const [agora, setAgora] = useState(() => Date.now());
  useEffect(() => {
    if (!ligado) return;
    const tique = () => setAgora(Date.now());
    const id = window.setInterval(tique, 250);
    document.addEventListener("visibilitychange", tique);
    return () => {
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", tique);
    };
  }, [ligado]);
  return agora;
}

function Painel({ d, proxima }: { d: Descanso; proxima: ProximaSerie }) {
  const agora = useAgora(!d.acabou);
  const totalMs = d.totalS * 1000;
  // até o primeiro tique depois de recomeçar, o relógio está um pouco atrás; o teto evita mostrar mais que o total
  const restanteMs = d.acabou ? 0 : Math.min(totalMs, Math.max(0, d.fim - agora));
  const fracao = totalMs > 0 ? restanteMs / totalMs : 0;
  // a permissão é pedida aqui, num toque, e o botão some com qualquer resposta (concedida, negada ou ignorada)
  const [oferta, setOferta] = useState(podePedirPermissao);
  const pedir = () => {
    setOferta(false);
    void pedirPermissao();
  };
  const numeroDaProxima = proxima && proxima !== "concluido" ? (
    <span className="num">{proxima.numero}{proxima.total !== null ? ` de ${proxima.total}` : ""}</span>
  ) : null;

  // no fim o painel troca de cor e de frase: verde de "pode ir", grande o bastante para ver de relance
  return (
    <div
      className="enter"
      style={{
        background: d.acabou ? "color-mix(in srgb, var(--ok) 14%, var(--card-2))" : "var(--card-2)",
        borderRadius: 14,
        padding: "10px 12px",
        transition: "background-color var(--base) var(--ease)",
      }}
    >
      <div className="flex items-center gap-2">
        <div className="min-w-0 grow">
          <div style={{ fontSize: 12.5, fontWeight: 700, color: d.acabou ? "var(--ink-2)" : "var(--ink-3)" }}>
            {d.acabou ? "Descanso acabou" : <>Descanso{numeroDaProxima && <> · próxima: {numeroDaProxima}</>}</>}
          </div>
          {/* o tempo é número de olhar de longe (Display do DESIGN.md); a frase do fim é Title, na mesma altura */}
          {d.acabou ? (
            <div style={{ fontSize: proxima ? 17 : 19, fontWeight: 800, lineHeight: "34px", letterSpacing: "-0.01em", color: "var(--ok)" }}>
              {proxima === "concluido" ? "Exercício concluído" : <>Próxima série{numeroDaProxima && <> · {numeroDaProxima}</>}</>}
            </div>
          ) : (
            <div role="timer" className="num" style={{ fontSize: 34, fontWeight: 800, lineHeight: 1, letterSpacing: "-0.02em" }}>
              {minSeg(Math.ceil(restanteMs / 1000))}
            </div>
          )}
        </div>
        {!d.acabou && (
          <button className="btn btn-sm" onClick={d.mais} aria-label={`+${EXTRA_S} s de descanso`}>
            +{EXTRA_S} s
          </button>
        )}
        <button
          className="btn btn-ghost btn-sm"
          onClick={d.fechar}
          aria-label={d.acabou ? "fechar o aviso de descanso" : "pular o descanso"}
        >
          {d.acabou ? "Fechar" : "Pular"}
        </button>
      </div>
      <div className="meter" style={{ marginTop: 8 }} aria-hidden="true">
        <i
          style={{
            background: d.acabou ? "var(--ok)" : "var(--brand)",
            transform: `scaleX(${d.acabou ? 1 : fracao})`,
          }}
        />
      </div>
      {oferta && (
        <button
          className="btn"
          style={{ width: "100%", minHeight: 44, marginTop: 12, background: "var(--brand-wash)", color: "var(--brand-on-card)", fontWeight: 800 }}
          onClick={pedir}
        >
          <IconBell size={18} /> Avisar com a tela bloqueada
        </button>
      )}
    </div>
  );
}
