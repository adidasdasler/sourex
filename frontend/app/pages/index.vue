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
// Пример для витрины: розница = опт + 30 %, как в счётчике экономии
const sample = [
  { name: 'Масло 5W-30, 4 л', code: 'Shell Helix HX8', price: 2890 },
  { name: 'Фильтр масляный', code: 'KNECHT OC90', price: 739 },
  { name: 'Фильтр воздушный', code: 'MANN C2433', price: 864 },
  { name: 'Колодки передние', code: 'TRW GDB3332', price: 2310 },
].map((r) => ({ ...r, retail: Math.round((r.price * 1.3) / 10) * 10 }))
const priceTotal = sample.reduce((a, r) => a + r.price, 0)
const retailTotal = sample.reduce((a, r) => a + r.retail, 0)
const steps = [
  { t: 'Оформите подписку', d: 'От суток до года. Оптовые цены сразу открываются во всём каталоге.' },
  { t: 'Найдите деталь', d: 'По артикулу, голосом или через подбор по VIN. Видно склад, срок и возврат.' },
  { t: 'Получите заказ', d: 'Курьером до двери или в пункте выдачи. Цену доставки видно до оплаты.' },
]
const groups = [
  { title: 'Разобраться с машиной', links: [
    { to: '/diagnosis', t: 'Диагностика', d: 'Причины по симптомам и коды OBD' },
    { to: '/check', t: 'Проверка перед покупкой', d: 'Что смотреть, отзывные кампании, расходы' },
    { to: '/calculator', t: 'Сколько стоит машина в год', d: 'ТО и расходники по нашим ценам' },
  ] },
  { title: 'Сделаем за вас', links: [
    { to: '/selection', t: 'Подбор под ключ', d: 'Эксперт соберёт корзину по VIN' },
    { to: '/services', t: 'Установка и шины', d: 'Сервисы-партнёры и шиномонтаж' },
    { to: '/clubs', t: 'Клубы владельцев', d: 'Советы по марке и совместные закупки' },
  ] },
  { title: 'Бизнесу и в подарок', links: [
    { to: '/tariffs#business', t: 'Для сервисов и автопарков', d: 'Клиенты, сметы с наценкой, склад' },
    { to: '/corporate', t: 'Для компаний', d: 'Доступ сотрудникам, один счёт' },
    { to: '/gift', t: 'Подписка в подарок', d: 'Сертификат с поздравлением' },
  ] },
]
</script>

<template>
  <div>
    <section class="hero">
      <div class="container inner">
        <div class="left">
          <p class="kicker rise">Подписка на оптовые цены</p>
          <h1 class="rise" style="--i: 1">Запчасти по цене, по которой их покупают автосервисы</h1>
          <p class="lead rise" style="--i: 2">Те же склады и сроки, только без наценки магазина. Одна подписка на весь каталог и на все ваши машины.</p>
          <div class="search rise" style="--i: 3">
            <SearchBox big />
          </div>
          <p class="hint rise" style="--i: 4">Не знаете номер детали? <NuxtLink to="/selection">Подберём по VIN</NuxtLink> или <NuxtLink to="/diagnosis">разберёмся по симптомам</NuxtLink>.</p>
        </div>

        <figure class="receipt rise" style="--i: 3" aria-label="Пример: цены в магазине и с подпиской">
          <figcaption><span>ТО на Kia Rio</span><span class="ex">пример</span></figcaption>
          <div v-for="(r, i) in sample" :key="r.name" class="line rise" :style="{ '--i': 4 + i }">
            <span class="nm">{{ r.name }}<small>{{ r.code }}</small></span>
            <s class="old">{{ rub(r.retail) }}</s>
            <b>{{ rub(r.price) }}</b>
          </div>
          <div class="tot">
            <span>В магазине</span><s>{{ rub(retailTotal) }}</s>
            <span>С подпиской</span><b>{{ rub(priceTotal) }}</b>
          </div>
          <div class="save">
            <span>Остаётся у вас</span>
            <b>{{ rub(retailTotal - priceTotal) }}</b>
          </div>
          <p class="fine">{{ stats?.ready ? `В среднем клиент экономит ${rub(stats.avg_savings_year)} в год` : 'Подписка от 416 ₽ в месяц окупается с первого ТО' }}</p>
        </figure>
      </div>
    </section>

    <section class="container section how">
      <div v-for="(st, i) in steps" :key="st.t" class="step rise" :style="{ '--i': i }">
        <span class="n">{{ i + 1 }}</span>
        <div><b>{{ st.t }}</b><p class="muted">{{ st.d }}</p></div>
      </div>
    </section>

    <section class="container section groups">
      <div v-for="g in groups" :key="g.title" class="group">
        <h2>{{ g.title }}</h2>
        <NuxtLink v-for="l in g.links" :key="l.to" :to="l.to" class="lnk">
          <span><b>{{ l.t }}</b><span class="muted">{{ l.d }}</span></span>
          <span class="arr" aria-hidden="true">→</span>
        </NuxtLink>
      </div>
    </section>

    <section class="container section stack">
      <div class="row head">
        <h2 class="grow">Тарифы</h2>
        <NuxtLink to="/tariffs" class="more">Все тарифы и бизнес →</NuxtLink>
      </div>
      <p class="muted">Одна подписка на весь каталог и на любое число машин. Оплата картой или СБП, чек на почту.</p>
      <TariffGrid :tariffs="personal" />
    </section>
  </div>
</template>

<style scoped>
.hero { background: var(--brand); color: var(--brand-ink); overflow: hidden; }
.inner { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(320px, 0.75fr); gap: 56px; align-items: center; padding-top: 56px; padding-bottom: 72px; }
@media (max-width: 960px) { .inner { grid-template-columns: 1fr; gap: 32px; padding-top: 32px; padding-bottom: 40px; } }
.left { display: flex; flex-direction: column; gap: 20px; }
.kicker { margin: 0; color: #ffb08f; font-weight: 800; font-size: 14px; letter-spacing: 0.04em; }
h1 { font-size: clamp(34px, 5.2vw, 60px); line-height: 1.04; letter-spacing: -0.035em; max-width: 17ch; }
.lead { margin: 0; font-size: 18px; max-width: 46ch; color: rgba(255, 255, 255, 0.78); }
.search { background: var(--surface); color: var(--ink); border-radius: var(--r-lg); padding: 10px; box-shadow: 0 18px 40px rgba(0, 0, 0, 0.35); max-width: 640px; }
.hint { margin: 0; color: rgba(255, 255, 255, 0.7); font-size: 15px; }
.hint a { color: #fff; text-decoration-color: rgba(255, 255, 255, 0.4); text-underline-offset: 3px; }
.hint a:hover { text-decoration-color: #ffb08f; }

.receipt { margin: 0; background: #f7f5f1; color: var(--ink); border-radius: 4px; padding: 22px 22px 18px; position: relative; transform: rotate(1.2deg); box-shadow: 0 24px 50px rgba(0, 0, 0, 0.4); font-size: 15px;
  --scallop: radial-gradient(circle 6px at 12px 100%, transparent 6px, #000 6.5px) 0 0 / 24px 100% repeat-x;
  -webkit-mask: var(--scallop); mask: var(--scallop); padding-bottom: 28px; }
.receipt figcaption { display: flex; justify-content: space-between; font-weight: 800; padding-bottom: 12px; border-bottom: 2px dashed #cfcac2; margin-bottom: 8px; }
.ex { font-weight: 600; color: var(--muted); font-size: 13px; }
.line { display: grid; grid-template-columns: 1fr auto auto; gap: 12px; align-items: baseline; padding: 7px 0; }
.nm small { display: block; color: var(--muted); font-size: 12px; }
.old, .tot s { color: var(--muted); }
.tot { display: grid; grid-template-columns: 1fr auto; gap: 4px 12px; border-top: 2px dashed #cfcac2; margin-top: 8px; padding-top: 10px; }
.tot s { text-align: right; }
.tot b { text-align: right; }
.save { display: flex; justify-content: space-between; align-items: baseline; margin-top: 12px; padding: 12px 14px; background: var(--accent); color: var(--accent-ink); border-radius: 4px; }
.save b { font-size: 26px; letter-spacing: -0.02em; }
.fine { margin: 10px 0 0; color: var(--muted); font-size: 13px; }

.how { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 24px; padding-top: 48px; padding-bottom: 16px; }
@media (max-width: 860px) { .how { grid-template-columns: 1fr; gap: 16px; } }
.step { display: flex; gap: 14px; align-items: flex-start; }
.step p { margin: 4px 0 0; }
.n { flex: none; width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center; background: var(--brand); color: var(--brand-ink); font-weight: 800; }

.groups { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 32px; }
@media (max-width: 960px) { .groups { grid-template-columns: 1fr; gap: 24px; } }
.group { display: flex; flex-direction: column; }
.group h2 { font-size: 20px; padding-bottom: 10px; border-bottom: 2px solid var(--ink); margin-bottom: 4px; }
.lnk { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 14px 0; border-bottom: 1px solid var(--line); color: var(--ink); text-decoration: none; }
.lnk > span:first-child { display: flex; flex-direction: column; gap: 2px; }
.lnk .muted { font-size: 14px; }
.arr { color: var(--accent); font-weight: 800; transition: transform var(--dur) var(--ease-out); }
.lnk:hover .arr { transform: translateX(4px); }
.lnk:hover b { color: var(--accent-hover); }
.head { align-items: baseline; }
.more { font-weight: 800; text-decoration: none; }
</style>
