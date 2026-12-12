<script setup lang="ts">
import type { Tariff } from '~/components/TariffGrid.vue'
const tariffs = ref<Tariff[]>([])
onMounted(async () => {
  tariffs.value = await api<Tariff[]>('/tariffs').catch(() => [])
})
</script>

<template>
  <div>
    <section class="hero">
      <div class="container inner">
        <div class="left stack">
          <h1>Запчасти по оптовым ценам. Без автосервиса и наценки.</h1>
          <p class="lead">Подписка открывает те же цены, по которым закупаются сервисы. Ищите по артикулу, а машины храните в гараже.</p>
          <div class="search card">
            <SearchBox big />
          </div>
        </div>
        <div class="right">
          <div class="fact"><b>1–3 дня</b><span>до пункта выдачи</span></div>
          <div class="fact"><b>от 416 ₽</b><span>в месяц при годовой подписке</span></div>
        </div>
      </div>
    </section>

    <section class="container section stack">
      <h2>Тарифы</h2>
      <p class="muted">Одна подписка на весь каталог. Оплата картой или СБП, чек на почту.</p>
      <TariffGrid :tariffs="tariffs" />
      <div><NuxtLink to="/tariffs" class="btn">Выбрать тариф</NuxtLink></div>
    </section>
  </div>
</template>

<style scoped>
.hero { background: var(--brand); color: var(--brand-ink); }
.inner { display: flex; flex-wrap: wrap; gap: 32px; align-items: center; padding-top: 32px; padding-bottom: 56px; }
.left { flex: 1 1 520px; gap: 18px; }
.lead { margin: 0; font-size: 18px; max-width: 560px; opacity: 0.9; }
.search { color: var(--ink); }
.right { flex: 1 1 300px; display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.fact { border-radius: var(--r-lg); padding: 18px; background: var(--brand-soft); display: flex; flex-direction: column; }
.fact b { font-size: 24px; }
.fact span { opacity: 0.9; }
</style>
