<template>
  <div class="layout">
    <SiteHeader />
    <main class="main"><slot /></main>
    <footer class="foot">
      <div class="container cols">
        <div class="brandcol"><Logo /><p>Запчасти по оптовым ценам по подписке. Пермь и Москва.</p></div>
        <nav><b>Покупателям</b><NuxtLink to="/search">Поиск</NuxtLink><NuxtLink to="/selection">Подбор под ключ</NuxtLink><NuxtLink to="/diagnosis">Диагностика</NuxtLink><NuxtLink to="/check">Проверка авто перед покупкой</NuxtLink><NuxtLink to="/calculator">Калькулятор расходов</NuxtLink></nav>
        <nav><b>Сервис</b><NuxtLink to="/tariffs">Тарифы</NuxtLink><NuxtLink to="/services">Установка и шины</NuxtLink><NuxtLink to="/clubs">Клубы владельцев</NuxtLink><NuxtLink to="/gift">Подарить подписку</NuxtLink></nav>
        <nav><b>Сотрудничество</b><NuxtLink to="/tariffs#business">Сервисам и автопаркам</NuxtLink><NuxtLink to="/corporate">Компаниям</NuxtLink><NuxtLink to="/partner">Блогерам</NuxtLink><span>Поддержка: Telegram</span></nav>
      </div>
      <div class="container legal">© Sourex · ИП</div>
    </footer>
  </div>
</template>

<style scoped>
.layout { min-height: 100vh; display: flex; flex-direction: column; }
.main { flex: 1; }
.foot { background: var(--brand); color: rgba(255, 255, 255, 0.72); margin-top: 48px; font-size: 14px; }
.cols { display: grid; grid-template-columns: 1.3fr repeat(3, 1fr); gap: 32px; padding-top: 40px; padding-bottom: 32px; }
@media (max-width: 860px) { .cols { grid-template-columns: 1fr 1fr; } .brandcol { grid-column: 1 / -1; } }
.brandcol p { max-width: 30ch; margin: 12px 0 0; }
.cols nav { display: flex; flex-direction: column; gap: 8px; }
.cols b { color: #fff; margin-bottom: 4px; }
.cols a { color: rgba(255, 255, 255, 0.72); text-decoration: none; transition: color var(--dur-fast) var(--ease-out); }
.cols a:hover { color: #fff; }
.legal { border-top: 1px solid rgba(255, 255, 255, 0.1); padding-top: 16px; padding-bottom: 24px; font-size: 13px; }
</style>
