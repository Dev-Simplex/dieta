/** Descanso entre séries.
 *
 *  O timer guarda a hora em que o descanso termina, não quantos segundos faltam. É isso que o
 *  deixa certo quando o navegador desacelera a aba em segundo plano e quando a pessoa troca de
 *  aba no app e a tela de treino é desmontada: ao voltar, falta o que falta no relógio.
 *
 *  Este hook não tem relógio por segundo: a tela de treino só redesenha quando o descanso começa,
 *  acaba ou fecha. Quem conta os segundos é o painel (`components/Descanso`).
 */
import { useCallback, useEffect, useState } from "react";

const CHAVE = "dieta.descanso";
export const DESCANSO_PADRAO_S = 90;
export const EXTRA_S = 15;
/** Quanto tempo o aviso "Descanso acabou" fica na tela antes de fechar sozinho: na academia ninguém
 *  olha o celular no segundo exato, então ele espera até a próxima série, "Fechar" ou 1 minuto. */
const AVISO_MS = 60_000;
/** Alarme que dispara mais tarde que isso (aba em segundo plano, tela voltando) não vibra. */
const VIBRA_ATE_MS = 1500;

type Estado = { workoutId: string; setId: string; fim: number; total: number };

function ler(): Estado | null {
  try {
    const v = JSON.parse(localStorage.getItem(CHAVE) ?? "null");
    if (
      v &&
      typeof v.workoutId === "string" &&
      typeof v.setId === "string" &&
      typeof v.fim === "number" &&
      typeof v.total === "number"
    ) {
      return v;
    }
  } catch {
    // aparelho sem armazenamento: o timer vale só enquanto a tela está aberta
  }
  return null;
}

function gravar(e: Estado | null) {
  try {
    if (e) localStorage.setItem(CHAVE, JSON.stringify(e));
    else localStorage.removeItem(CHAVE);
  } catch {
    // idem
  }
}

/** 75 → "1:15" */
export function minSeg(segundos: number) {
  const s = Math.max(0, Math.round(segundos));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Descanso salvo que ainda vale: correndo, ou acabado há menos de `AVISO_MS` (volta mostrando o aviso). */
function inicial(): Estado | null {
  const e = ler();
  if (e && Date.now() < e.fim + AVISO_MS) return e;
  if (e) gravar(null);
  return null;
}

export type Descanso = ReturnType<typeof useDescanso>;

export function useDescanso(workoutId: string | null) {
  const [estado, setEstado] = useState<Estado | null>(inicial);
  const [acabou, setAcabou] = useState(() => !!estado && Date.now() >= estado.fim);

  const trocar = useCallback((e: Estado | null) => {
    gravar(e);
    setEstado(e);
    setAcabou(false);
  }, []);

  // o fim e o fechamento são dois alarmes, não um relógio
  useEffect(() => {
    if (!estado) return;
    const noFim = window.setTimeout(
      () => {
        const atraso = Date.now() - estado.fim;
        if (atraso >= AVISO_MS) {
          trocar(null);
          return;
        }
        setAcabou(true);
        // só vibra na hora certa e com a tela à vista; quem volta depois vê o aviso, sem susto atrasado
        if (atraso < VIBRA_ATE_MS && document.visibilityState === "visible" && "vibrate" in navigator) {
          navigator.vibrate([200, 100, 200]);
        }
      },
      Math.max(0, estado.fim - Date.now()),
    );
    const fecha = window.setTimeout(() => trocar(null), Math.max(0, estado.fim + AVISO_MS - Date.now()));
    const aoVoltar = () => {
      if (document.visibilityState === "visible" && Date.now() >= estado.fim + AVISO_MS) trocar(null);
    };
    document.addEventListener("visibilitychange", aoVoltar);
    return () => {
      window.clearTimeout(noFim);
      window.clearTimeout(fecha);
      document.removeEventListener("visibilitychange", aoVoltar);
    };
  }, [estado, trocar]);

  /** Marcar uma série abre o descanso dela; alvo zero quer dizer sem descanso e fecha o que corria. */
  const iniciar = useCallback(
    (setId: string, segundos: number) => {
      if (!workoutId) return;
      trocar(segundos > 0 ? { workoutId, setId, fim: Date.now() + segundos * 1000, total: segundos } : null);
    },
    [workoutId, trocar],
  );

  /** Desfazer a série que abriu o descanso cancela o descanso. */
  const cancelarDa = useCallback(
    (setId: string) => {
      if (estado?.setId === setId) trocar(null);
    },
    [estado, trocar],
  );

  const mais = useCallback(() => {
    if (estado && Date.now() < estado.fim) {
      trocar({ ...estado, fim: estado.fim + EXTRA_S * 1000, total: estado.total + EXTRA_S });
    }
  }, [estado, trocar]);

  const fechar = useCallback(() => trocar(null), [trocar]);

  // só vale o descanso desta sessão: o de outra (terminada em outro aparelho, por exemplo) fica
  // escondido até o alarme de fechamento ou o próximo `iniciar` o apagarem
  const ativo = !!estado && !!workoutId && estado.workoutId === workoutId;
  return {
    ativo,
    acabou: ativo && acabou,
    fim: estado?.fim ?? 0,
    totalS: estado?.total ?? 0,
    iniciar,
    cancelarDa,
    mais,
    fechar,
  };
}
