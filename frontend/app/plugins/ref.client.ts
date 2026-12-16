// Партнёрская ссылка ?ref=КОД: запоминаем промокод, чтобы применить его при покупке подписки.
export default defineNuxtPlugin(() => {
  const ref = new URLSearchParams(window.location.search).get('ref')
  if (ref && /^[A-Za-z0-9_]{3,32}$/.test(ref)) localStorage.setItem('sourex:promo', ref.toUpperCase())
})
