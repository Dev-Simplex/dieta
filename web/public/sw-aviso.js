// Clique na notificação de fim do descanso (ver src/lib/aviso.ts). O vite-plugin-pwa o carrega no
// service worker com `workbox.importScripts`.
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((janelas) => {
      const aberta = janelas.find((j) => "focus" in j);
      if (aberta) return aberta.focus();
      return self.clients.openWindow("/treino");
    }),
  );
});
