<template>
  <div class="layout">
    <SiteHeader />
    <main class="main"><slot /></main>
    <footer class="container foot muted">
      <span>Sourex · ИП</span>
      <span>Поддержка: Telegram</span>
    </footer>
  </div>
</template>

<style scoped>
.layout { min-height: 100vh; display: flex; flex-direction: column; }
.main { flex: 1; }
.foot { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding-top: 24px; padding-bottom: 24px; font-size: 14px; }
</style>
