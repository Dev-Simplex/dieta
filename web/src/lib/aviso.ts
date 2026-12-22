/** Aviso de fim do descanso com a tela bloqueada.
 *
 *  É uma notificação local, mostrada pelo service worker: não há push pelo servidor. Quem dispara é o
 *  alarme da própria página (`lib/descanso`), então é melhor esforço: depende de o navegador manter a
 *  página viva com a tela bloqueada. Aqui fica toda a API do navegador num lugar só; nada lança erro, e
 *  onde falta suporte (sem `Notification`, sem service worker, `npm run dev`, iPhone sem o app
 *  instalado) as funções não fazem nada. O clique na notificação é tratado em `public/sw-aviso.js`.
 */

const TAG = "descanso-fim";
/** Quanto esperar o service worker ficar pronto; sem registro ele nunca fica, e o aviso desiste. */
const PRONTO_MS = 3000;

/** Conta de quantas vezes o aviso foi fechado: uma notificação que ainda estava a caminho quando o
 *  descanso fechou não pode aparecer depois. */
let geracao = 0;

type Aviso = NotificationOptions & { vibrate?: number[]; renotify?: boolean };

/** O aparelho sabe mostrar notificação pelo service worker? No `npm run dev` não há service worker. */
export function podeAvisar(): boolean {
  try {
    return (
      import.meta.env.PROD &&
      typeof window !== "undefined" &&
      window.isSecureContext &&
      "Notification" in window &&
      "serviceWorker" in navigator
    );
  } catch {
    return false;
  }
}

/** Ainda vale mostrar a linha que pede a permissão: há suporte e a pessoa nunca respondeu. */
export function podePedirPermissao(): boolean {
  try {
    return podeAvisar() && Notification.permission === "default";
  } catch {
    return false;
  }
}

/** Pede a permissão. Só chamar num toque da pessoa, nunca ao abrir o app. */
export async function pedirPermissao(): Promise<NotificationPermission | null> {
  if (!podeAvisar()) return null;
  try {
    // navegadores antigos usam callback no lugar da promessa
    return await new Promise<NotificationPermission>((resolve, reject) => {
      const r = Notification.requestPermission(resolve);
      if (r && typeof r.then === "function") r.then(resolve, reject);
    });
  } catch {
    return null;
  }
}

async function registro(): Promise<ServiceWorkerRegistration | null> {
  let id = 0;
  const limite = new Promise<null>((resolve) => {
    id = window.setTimeout(() => resolve(null), PRONTO_MS);
  });
  try {
    return await Promise.race([navigator.serviceWorker.ready, limite]);
  } finally {
    window.clearTimeout(id);
  }
}

/** Mostra "Descanso acabou" com vibração, se a pessoa deixou. */
export async function avisarFimDoDescanso(): Promise<void> {
  try {
    if (!podeAvisar() || Notification.permission !== "granted") return;
    const minha = ++geracao;
    const reg = await registro();
    if (!reg || minha !== geracao) return;
    const opcoes: Aviso = {
      body: "Próxima série",
      tag: TAG,
      renotify: true, // sem isto, uma notificação velha com a mesma tag é trocada sem vibrar
      icon: "/icon.svg",
      vibrate: [200, 100, 200],
    };
    await reg.showNotification("Descanso acabou", opcoes);
    // fechou enquanto a notificação subia: tira de volta
    if (minha !== geracao) await fecharAviso();
  } catch {
    // melhor esforço
  }
}

/** Fecha a notificação do descanso, se estiver na tela, e cancela a que ainda estiver a caminho. */
export async function fecharAviso(): Promise<void> {
  geracao++;
  try {
    if (!podeAvisar()) return;
    const reg = await navigator.serviceWorker.getRegistration();
    if (!reg) return;
    const abertas = await reg.getNotifications({ tag: TAG });
    abertas.forEach((n) => n.close());
  } catch {
    // melhor esforço
  }
}
