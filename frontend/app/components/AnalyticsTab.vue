<script setup lang="ts">
interface M {
  month: string; subscription_revenue: number; active_at_start: number; new_subscribers: number
  returned_subscribers: number; churned: number; churn_rate: number | null
  orders: number; orders_turnover: number; customer_savings: number
}
interface A {
  months: M[]; active_subscribers: number; mrr: number; avg_check: number | null; customer_savings_total: number
  tariff_mix: { tariff: string; title: string; count: number }[]
  top_parts: { brand: string; code: string; name: string; qty: number; orders: number; turnover: number }[]
}
const a = ref<A | null>(null)
const months = ref(12)
async function load() { a.value = await api<A>('/admin/analytics', { query: { months: months.value } }) }
onMounted(load)

const metric = ref<'subscription_revenue' | 'orders_turnover' | 'new_subscribers' | 'churned'>('subscription_revenue')
const metrics = [
  ['subscription_revenue', 'Выручка подписок'], ['orders_turnover', 'Оборот заказов'],
  ['new_subscribers', 'Новые подписчики'], ['churned', 'Ушли'],
] as const
const isMoney = computed(() => metric.value === 'subscription_revenue' || metric.value === 'orders_turnover')
const fmt = (n: number) => (isMoney.value ? rub(n) : n.toLocaleString('ru-RU'))
const monthName = (k: string) => {
  const [y, m] = k.split('-').map(Number)
  return new Date(y!, m! - 1, 1).toLocaleDateString('ru-RU', { month: 'short' }).replace('.', '')
}
const monthFull = (k: string) => {
  const [y, m] = k.split('-').map(Number)
  return new Date(y!, m! - 1, 1).toLocaleDateString('ru-RU', { month: 'long', year: 'numeric' })
}

// столбики: одна серия, один цвет, без легенды
const H = 180
const values = computed(() => a.value?.months.map((m) => m[metric.value]) ?? [])
const max = computed(() => niceMax(Math.max(1, ...values.value)))
function niceMax(v: number) {
  const p = 10 ** Math.floor(Math.log10(v))
  return [1, 2, 2.5, 5, 10].map((k) => k * p).find((x) => x >= v)!
}
const ticks = computed(() => [0, 0.5, 1].map((k) => k * max.value))
const hover = ref<number | null>(null)
const mixTotal = computed(() => a.value?.tariff_mix.reduce((n, t) => n + t.count, 0) || 1)
const showTable = ref(false)
</script>

<template>
  <div v-if="a" class="stack">
    <div class="kpis">
      <div class="card kpi"><span class="muted">Активных подписчиков</span><b>{{ a.active_subscribers }}</b></div>
      <div class="card kpi"><span class="muted">MRR, выручка в месяц</span><b>{{ rub(a.mrr) }}</b><span class="muted small">оплаты подписок, разложенные по месяцам</span></div>
      <div class="card kpi"><span class="muted">Средний чек заказа</span><b>{{ a.avg_check ? rub(a.avg_check) : '—' }}</b></div>
      <div class="card kpi"><span class="muted">Клиенты сэкономили</span><b>{{ rub(a.customer_savings_total) }}</b><span class="muted small">против розницы, за всё время</span></div>
    </div>

    <div class="card stack">
      <div class="row">
        <div class="seg" role="tablist">
          <button v-for="[k, l] in metrics" :key="k" class="segb" :class="{ on: metric === k }" @click="metric = k">{{ l }}</button>
        </div>
        <span class="grow" />
        <select v-model.number="months" class="input sel" aria-label="Период" @change="load">
          <option :value="6">6 месяцев</option><option :value="12">12 месяцев</option><option :value="24">24 месяца</option>
        </select>
      </div>

      <div class="chart" @mouseleave="hover = null">
        <div class="yaxis"><span v-for="t in [...ticks].reverse()" :key="t">{{ isMoney ? (t >= 1000 ? `${Math.round(t / 1000)} тыс` : t) : t }}</span></div>
        <div class="plot" :style="{ height: `${H}px` }">
          <div v-for="t in ticks" :key="t" class="grid" :style="{ bottom: `${(t / max) * 100}%` }" />
          <div class="bars">
            <div v-for="(m, i) in a.months" :key="m.month" class="col" @mouseenter="hover = i" @focus="hover = i" tabindex="0" :aria-label="`${monthFull(m.month)}: ${fmt(values[i]!)}`">
              <div class="bar" :class="{ dim: hover != null && hover !== i }" :style="{ height: `${(values[i]! / max) * 100}%` }" />
              <div v-if="hover === i" class="tip" :class="{ left: i > a.months.length / 2 }">
                <b>{{ monthFull(m.month) }}</b>
                <div>{{ metrics.find((x) => x[0] === metric)![1] }}: <b>{{ fmt(values[i]!) }}</b></div>
                <div class="muted">Подписчиков на начало: {{ m.active_at_start }}<template v-if="m.churn_rate != null">, отток {{ m.churn_rate }}%</template></div>
              </div>
            </div>
          </div>
        </div>
        <div />
        <div class="xaxis"><span v-for="m in a.months" :key="m.month">{{ monthName(m.month) }}</span></div>
      </div>
      <div><button class="linkbtn" @click="showTable = !showTable">{{ showTable ? 'Скрыть таблицу' : 'Показать таблицей' }}</button></div>
      <div v-if="showTable" class="table-wrap">
        <table class="table">
          <thead><tr><th>Месяц</th><th class="num">Подписки</th><th class="num">На начало</th><th class="num">Новые</th><th class="num">Вернулись</th><th class="num">Ушли</th><th class="num">Отток</th><th class="num">Заказы</th><th class="num">Оборот</th><th class="num">Экономия клиентов</th></tr></thead>
          <tbody>
            <tr v-for="m in [...a.months].reverse()" :key="m.month">
              <td>{{ monthFull(m.month) }}</td><td class="num">{{ rub(m.subscription_revenue) }}</td><td class="num">{{ m.active_at_start }}</td>
              <td class="num">{{ m.new_subscribers }}</td><td class="num">{{ m.returned_subscribers }}</td><td class="num">{{ m.churned }}</td>
              <td class="num">{{ m.churn_rate != null ? `${m.churn_rate}%` : '—' }}</td><td class="num">{{ m.orders }}</td>
              <td class="num">{{ rub(m.orders_turnover) }}</td><td class="num">{{ rub(m.customer_savings) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="two">
      <div class="card stack">
        <h3>Какие тарифы берут сейчас</h3>
        <p v-if="!a.tariff_mix.length" class="muted">Активных подписок нет.</p>
        <div v-for="t in a.tariff_mix" :key="t.tariff" class="mix">
          <span>{{ t.title }}</span>
          <div class="track"><div class="fill" :style="{ width: `${(t.count / mixTotal) * 100}%` }" /></div>
          <b>{{ t.count }}</b>
        </div>
      </div>
      <div class="card stack">
        <h3>Популярные детали</h3>
        <p v-if="!a.top_parts.length" class="muted">Заказов пока нет.</p>
        <table v-else class="table">
          <tbody>
            <tr v-for="p in a.top_parts" :key="p.brand + p.code">
              <td><b>{{ p.brand }} {{ p.code }}</b><div class="muted small">{{ p.name }}</div></td>
              <td class="num">{{ p.qty }} шт.</td><td class="num">{{ rub(p.turnover) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<style scoped>
h3, p { margin: 0; }
.small { font-size: 13px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
.kpi { display: flex; flex-direction: column; gap: 4px; }
.kpi b { font-size: 26px; font-variant-numeric: tabular-nums; }
.seg { display: flex; gap: 2px; background: var(--soft); border-radius: var(--r); padding: 3px; flex-wrap: wrap; }
.segb { border: 0; background: none; padding: 6px 12px; border-radius: var(--r-sm); font: inherit; font-size: 14px; font-weight: 600; color: var(--muted); cursor: pointer; }
.segb.on { background: var(--surface); color: var(--ink); box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08); }
.sel { width: auto; }
.chart { display: grid; grid-template-columns: 56px 1fr; gap: 6px 8px; }
.yaxis { display: flex; flex-direction: column; justify-content: space-between; font-size: 12px; color: var(--muted); text-align: right; margin: -7px 0; }
.plot { position: relative; }
.grid { position: absolute; left: 0; right: 0; border-top: 1px solid var(--line); }
.bars { position: absolute; inset: 0; display: flex; gap: 2px; align-items: flex-end; }
.col { flex: 1; height: 100%; display: flex; align-items: flex-end; justify-content: center; position: relative; outline: none; }
.bar { width: min(70%, 36px); background: var(--accent); border-radius: 4px 4px 0 0; min-height: 0; transition: opacity 0.1s; }
.bar.dim { opacity: 0.45; }
.tip { position: absolute; bottom: 100%; left: 50%; z-index: 2; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r); padding: 8px 10px; font-size: 13px; white-space: nowrap; box-shadow: 0 4px 14px rgba(0, 0, 0, 0.1); pointer-events: none; }
.tip.left { left: auto; right: 50%; }
.xaxis { display: flex; font-size: 12px; color: var(--muted); }
.xaxis span { flex: 1; text-align: center; }
.linkbtn { background: none; border: 0; padding: 0; color: var(--link); font: inherit; font-size: 14px; font-weight: 600; cursor: pointer; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; align-items: start; }
@media (max-width: 860px) { .two { grid-template-columns: 1fr; } }
.mix { display: grid; grid-template-columns: 170px 1fr 36px; gap: 10px; align-items: center; font-size: 14px; }
.mix b { text-align: right; }
.track { height: 10px; background: var(--soft); border-radius: 4px; }
.fill { height: 100%; background: var(--accent); border-radius: 4px; }
</style>
