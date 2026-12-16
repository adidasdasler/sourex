// Регистрируем service worker: push-уведомления и установка на главный экран (PWA).
export default defineNuxtPlugin(() => {
  if (!('serviceWorker' in navigator)) return
  const register = () => navigator.serviceWorker.register('/sw.js').catch(() => {})
  if (document.readyState === 'complete') register()
  else window.addEventListener('load', register, { once: true })
})
