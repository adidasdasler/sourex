// Фронтенд Sourex. SPA-режим: все данные берутся из API бэкенда по /api.
// В разработке /api проксируется на бэкенд (по умолчанию http://localhost:8000),
// в продакшене /api отдаёт веб-сервер перед приложением.
const apiTarget = process.env.SOUREX_API_URL || 'http://localhost:8000'

export default defineNuxtConfig({
  compatibilityDate: '2026-12-01',
  ssr: false,
  devtools: { enabled: false },
  css: ['~/assets/main.css'],
  app: {
    pageTransition: { name: 'page', mode: 'out-in' },
    head: {
      htmlAttrs: { lang: 'ru' },
      title: 'Sourex — запчасти по оптовым ценам',
      meta: [
        { name: 'viewport', content: 'width=device-width, initial-scale=1' },
        { name: 'description', content: 'Подписка открывает оптовые цены на автозапчасти.' },
        { name: 'theme-color', content: '#1C1F23' },
        { name: 'apple-mobile-web-app-capable', content: 'yes' },
        { name: 'apple-mobile-web-app-title', content: 'Sourex' },
      ],
      link: [
        { rel: 'manifest', href: '/manifest.webmanifest' },
        { rel: 'icon', type: 'image/svg+xml', href: '/icons/icon.svg' },
        { rel: 'apple-touch-icon', href: '/icons/apple-touch-icon.png' },
        { rel: 'preconnect', href: 'https://fonts.googleapis.com' },
        {
          rel: 'stylesheet',
          href: 'https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap',
        },
      ],
    },
  },
  nitro: {
    devProxy: { '/api': { target: `${apiTarget}/api`, changeOrigin: true } },
  },
})
