<script setup lang="ts">
const { user, canSeePrices, logout } = useAuth()
const { biz } = useBusiness()
const { count, refresh } = useCart()
const unread = useState('unread', () => 0)
async function loadUnread() {
  unread.value = (await api<{ unread: number }>('/notifications').catch(() => ({ unread: 0 }))).unread
}
const { load: loadBiz } = useBusiness()
watch(user, (u) => { loadBiz(); if (u) { refresh(); loadUnread() } }, { immediate: true })
</script>

<template>
  <header class="hdr">
    <div class="container inner">
      <Logo />
      <nav class="nav">
        <NuxtLink to="/search">Поиск</NuxtLink>
        <NuxtLink to="/selection">Подбор</NuxtLink>
        <NuxtLink to="/diagnosis">Диагностика</NuxtLink>
        <NuxtLink to="/clubs">Клубы</NuxtLink>
        <NuxtLink to="/tariffs">Тарифы</NuxtLink>
        <NuxtLink v-if="biz" to="/business">Бизнес</NuxtLink>
        <NuxtLink v-if="user?.is_admin" to="/admin">Админка</NuxtLink>
      </nav>
      <template v-if="user">
        <NuxtLink to="/notifications" class="me" aria-label="Уведомления">Уведомления<span v-if="unread" class="cnt">{{ unread }}</span></NuxtLink>
        <NuxtLink to="/cart" class="me">Корзина<span v-if="count" class="cnt">{{ count }}</span></NuxtLink>
        <NuxtLink to="/cabinet" class="me">{{ user.name || user.email }}</NuxtLink>
        <button class="btn btn-ghost btn-sm on-dark" @click="logout">Выйти</button>
      </template>
      <NuxtLink v-else to="/login" class="me">Войти</NuxtLink>
      <NuxtLink v-if="!canSeePrices" to="/tariffs" class="btn cta"><span class="long">Открыть оптовые цены</span><span class="short">Подписка</span></NuxtLink>
    </div>
  </header>
</template>

<style scoped>
.hdr { background: var(--brand); color: var(--brand-ink); }
.inner { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 20px; padding-top: 14px; padding-bottom: 14px; }
.nav { display: flex; gap: 6px 18px; flex: 1; font-weight: 700; flex-wrap: wrap; }
.nav a, .me { color: var(--brand-ink); text-decoration: none; font-weight: 700; }
.nav a { position: relative; padding: 4px 0; opacity: 0.86; transition: opacity var(--dur-fast) var(--ease-out); }
.nav a:hover { opacity: 1; }
.nav a::after { content: ''; position: absolute; left: 0; right: 0; bottom: -2px; height: 2px; background: var(--accent); transform: scaleX(0); transform-origin: left; transition: transform var(--dur) var(--ease-out); }
.nav a:hover::after, .nav a.router-link-active::after { transform: scaleX(1); }
.nav a.router-link-active { opacity: 1; }
.hdr { position: sticky; top: 0; z-index: 20; }
.cnt { margin-left: 6px; background: var(--accent); color: var(--accent-ink); border-radius: 10px; padding: 0 7px; font-size: 13px; }
.on-dark { color: var(--brand-ink); border-color: rgba(255, 255, 255, 0.25); }
.on-dark:hover { background: var(--brand-soft); }
.short { display: none; }
/* Телефон: логотип и действия в первой строке, меню отдельной строкой с прокруткой */
@media (max-width: 720px) {
  .hdr { position: static; }
  .inner { gap: 10px 14px; padding-top: 10px; padding-bottom: 0; }
  .inner > :first-child { margin-right: auto; }
  .nav { order: 10; flex: 0 0 100%; flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; gap: 18px; padding: 4px 0 10px; }
  .nav a { white-space: nowrap; }
  .nav { mask-image: linear-gradient(90deg, #000 85%, transparent); }
  .cta { height: 36px; padding: 0 14px; font-size: 14px; }
  .cta .long { display: none; }
  .cta .short { display: inline; }
  .me[aria-label="Уведомления"] { display: none; }
}
</style>
