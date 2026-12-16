<script setup lang="ts">
import type { Tariff } from '~/components/TariffGrid.vue'
const tariffs = ref<Tariff[]>([])
const stats = ref<{ ready: boolean; clients_year: number; avg_savings_year: number; total_savings: number; orders: number } | null>(null)
onMounted(async () => {
  ;[tariffs.value, stats.value] = await Promise.all([
    api<Tariff[]>('/tariffs').catch(() => []),
    api<typeof stats.value>('/public/stats').catch(() => null),
  ])
})
const personal = computed(() => tariffs.value.filter((t) => t.kind !== 'business'))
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
          <template v-if="stats?.ready">
            <div class="fact"><b>{{ rub(stats.avg_savings_year) }}</b><span>в среднем сэкономил клиент за год</span></div>
            <div class="fact"><b>{{ rub(stats.total_savings) }}</b><span>сэкономили все клиенты против розницы</span></div>
          </template>
          <template v-else>
            <div class="fact"><b>1–3 дня</b><span>до пункта выдачи</span></div>
            <div class="fact"><b>от 416 ₽</b><span>в месяц при годовой подписке</span></div>
          </template>
        </div>
      </div>
    </section>

    <section class="container section">
      <div class="cards">
        <NuxtLink to="/calculator" class="card tease"><b>Сколько стоит ваша машина в год?</b><span class="muted">Посчитайте ТО и расходники по нашим ценам и в рознице.</span><span class="go">Посчитать →</span></NuxtLink>
        <NuxtLink to="/selection" class="card tease"><b>Подбор под ключ</b><span class="muted">Пришлите VIN и задачу, эксперт соберёт корзину за вас.</span><span class="go">Оставить заявку →</span></NuxtLink>
        <NuxtLink to="/services" class="card tease"><b>Установка и шины</b><span class="muted">Запишитесь в сервис-партнёр или на шиномонтаж с хранением.</span><span class="go">Выбрать сервис →</span></NuxtLink>
        <NuxtLink to="/tariffs#business" class="card tease"><b>Для сервисов и автопарков</b><span class="muted">Клиенты, все машины и расходы, сметы с вашей наценкой.</span><span class="go">Бизнес-тариф →</span></NuxtLink>
        <NuxtLink to="/diagnosis" class="card tease"><b>Стучит, скрипит, горит ошибка?</b><span class="muted">Опишите словами или введите код OBD: подскажем причины и детали.</span><span class="go">Разобраться →</span></NuxtLink>
        <NuxtLink to="/check" class="card tease"><b>Покупаете машину с рук?</b><span class="muted">По VIN: что проверить на осмотре, отзывные кампании, расходы на первый год.</span><span class="go">Проверить →</span></NuxtLink>
        <NuxtLink to="/clubs" class="card tease"><b>Клубы владельцев</b><span class="muted">Советы по вашей марке, что берут другие, совместные закупки.</span><span class="go">Найти свой клуб →</span></NuxtLink>
        <NuxtLink to="/gift" class="card tease"><b>Подписка в подарок</b><span class="muted">Сертификат на 1–12 месяцев оптовых цен с вашим поздравлением.</span><span class="go">Подарить →</span></NuxtLink>
      </div>
    </section>

    <section class="container section stack top0">
      <h2>Тарифы</h2>
      <p class="muted">Одна подписка на весь каталог и на любое число машин. Оплата картой или СБП, чек на почту.</p>
      <TariffGrid :tariffs="personal" />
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
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }
.tease { display: flex; flex-direction: column; gap: 6px; text-decoration: none; color: var(--ink); }
.tease:hover { border-color: var(--ink); }
.tease b { font-size: 18px; }
.go { margin-top: auto; color: var(--link); font-weight: 700; padding-top: 6px; }
.top0 { padding-top: 0; }
</style>
