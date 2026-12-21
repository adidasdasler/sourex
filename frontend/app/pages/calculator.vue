<script setup lang="ts">
interface Line { title: string; per_year: number; price: number; retail_price: number; year_cost: number; year_retail: number }
interface Calc { car_class: string; mileage_per_year: number; lines: Line[]; total: number; retail_total: number; savings: number; subscription: number; net_savings: number; classes: Record<string, string>; retail_markup_percent: number }
const route = useRoute()
const carClass = ref((route.query.class as string) || 'economy')
const mileage = ref(Number(route.query.km) || 15000)
const c = ref<Calc | null>(null)
let timer: ReturnType<typeof setTimeout> | undefined
async function load() {
  c.value = await api<Calc>('/calculator', { query: { car_class: carClass.value, mileage_per_year: mileage.value } })
  navigateTo({ query: { class: carClass.value, km: mileage.value } }, { replace: true })
}
onMounted(load)
watch([carClass, mileage], () => { clearTimeout(timer); timer = setTimeout(load, 200) })
function times(n: number) {
  const f = (x: number) => x.toLocaleString('ru-RU', { maximumFractionDigits: 1 })
  if (n >= 1) {
    const r = Math.round(n * 10) / 10
    return Number.isInteger(r) && r % 10 >= 2 && r % 10 <= 4 ? `${r} раза в год` : r === 1 ? 'раз в год' : `${f(r)} раза в год`
  }
  const y = Math.round((1 / n) * 10) / 10
  return `раз в ${f(y)} ${Number.isInteger(y) && y >= 5 ? 'лет' : 'года'}`
}
const short: Record<string, string> = { economy: 'Эконом', middle: 'Средний', premium: 'Премиум' }
</script>

<template>
  <div class="container section stack">
    <PageHead kicker="Калькулятор" title="Сколько стоит содержать машину" lead="Плановое ТО и детали, которые изнашиваются: сколько уйдёт за год по нашим ценам и в обычном магазине. Цены типичные для класса машины." />

    <div class="card stack ctl">
      <div class="seg" role="radiogroup" aria-label="Класс машины">
        <button v-for="(t, k) in c?.classes || short" :key="k" class="segb" :class="{ on: carClass === k }" :title="t" @click="carClass = k as string">{{ short[k as string] }}</button>
      </div>
      <p v-if="c" class="muted small">{{ c.classes[carClass] }}</p>
      <label class="field">Пробег в год: {{ mileage.toLocaleString('ru-RU') }} км
        <input v-model.number="mileage" type="range" min="5000" max="60000" step="1000" class="range" />
      </label>
    </div>

    <template v-if="c">
      <div class="kpis">
        <div class="card kpi"><span class="muted">В обычном магазине</span><b class="strike">{{ rub(c.retail_total) }}</b><span class="muted small">в год</span></div>
        <div class="card kpi"><span class="muted">С подпиской Sourex</span><b>{{ rub(c.total) }}</b><span class="muted small">в год, плюс подписка {{ rub(c.subscription) }}</span></div>
        <div class="card kpi win"><span>Останется у вас</span><b>{{ rub(c.net_savings) }}</b><span class="small">в год, уже за вычетом подписки</span></div>
      </div>

      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>Что меняем</th><th>Как часто</th><th class="num">За раз у нас</th><th class="num">В год у нас</th><th class="num">В год в рознице</th></tr></thead>
          <tbody>
            <tr v-for="l in c.lines" :key="l.title">
              <td>{{ l.title }}</td><td class="muted">{{ times(l.per_year) }}</td>
              <td class="num">{{ rub(l.price) }}</td><td class="num"><b>{{ rub(l.year_cost) }}</b></td><td class="num muted">{{ rub(l.year_retail) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="muted small">Розница посчитана как наша цена плюс {{ c.retail_markup_percent }}%. Работа сервиса не входит. Точные цены на вашу машину покажет поиск по артикулу.</p>
      <div class="row">
        <NuxtLink to="/tariffs" class="btn">Открыть оптовые цены</NuxtLink>
        <NuxtLink to="/selection" class="btn btn-ghost">Подобрать детали на ТО под ключ</NuxtLink>
      </div>
    </template>
  </div>
</template>

<style scoped>
h1, p { margin: 0; }
.lead { max-width: 720px; font-size: 17px; }
.small { font-size: 13px; }
.ctl { max-width: 720px; }
.seg { display: flex; gap: 2px; background: var(--soft); border-radius: var(--r); padding: 3px; width: fit-content; }
.segb { border: 0; background: none; padding: 8px 16px; border-radius: var(--r-sm); font: inherit; font-weight: 700; color: var(--muted); cursor: pointer; }
.segb.on { background: var(--surface); color: var(--ink); box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08); }
.range { accent-color: var(--accent); width: 100%; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
.kpi { display: flex; flex-direction: column; gap: 4px; }
.kpi b { font-size: 30px; font-variant-numeric: tabular-nums; }
.strike { text-decoration: line-through; color: var(--muted); }
.win { background: var(--brand); color: var(--brand-ink); border-color: var(--brand); }
</style>
