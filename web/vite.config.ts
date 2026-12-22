import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { VitePWA } from "vite-plugin-pwa";

// Em DEV a API roda em 8042; o front fala com /api e o proxy reescreve, igual ao
// Caddy em produção. O cookie de refresh sai com path=/, então vale nos dois.
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: "autoUpdate",
      manifest: {
        name: "Dieta",
        short_name: "Dieta",
        description: "O que eu como agora, quanto ainda cabe hoje, e está funcionando?",
        lang: "pt-BR",
        display: "standalone",
        background_color: "#f4f5f7",
        theme_color: "#f0564b",
        icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" }],
      },
      workbox: {
        // clique na notificação de fim do descanso (public/sw-aviso.js): abre o app em /treino
        importScripts: ["sw-aviso.js"],
        // /api e as rotas do conector MCP (OAuth e /mcp) são da API: sem isto o service worker serve a
        // tela do app no lugar da tela de permissão e quem já instalou o app não consegue ligar o Claude.
        navigateFallbackDenylist: [/^\/(api|mcp|authorize|token|register|revoke|oauth|\.well-known)(\/|\?|$)/],
        // As faces do mundo (public/fonts, woff2) entram no precache: às 04h30 sem rede a letra é a mesma.
        globPatterns: ["**/*.{js,css,html,svg,woff2}"],
        // Os desenhos de movimento (~420 arquivos) ficam fora do pré-cache: só baixa o que a pessoa
        // chega a ver. O cache é feito na hora do uso e vale para as próximas vezes, até sem rede.
        globIgnores: ["exercicios/**"],
        runtimeCaching: [
          {
            urlPattern: ({ url }) => url.pathname.startsWith("/exercicios/"),
            handler: "CacheFirst",
            options: {
              // troque a versão quando um desenho mudar: o nome do arquivo não muda
              cacheName: "exercicios-v1",
              expiration: { maxEntries: 500, maxAgeSeconds: 60 * 60 * 24 * 365 },
              cacheableResponse: { statuses: [200] },
            },
          },
        ],
      },
    }),
  ],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8042",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
