<script setup lang="ts">
interface I { id: string; brand: string; code: string; name: string; qty: number; min_qty: number; reorder_qty: number | null; auto_reorder: boolean; place: string | null; low: boolean; need: number }
interface O { id: string; number: number; status: string }
const { refresh: refreshCart } = useCart()
const items = ref<I[]>([])
const orders = ref<O[]>([])
const nf = reactive({ brand: '', code: '', name: '', qty: '', min_qty: '', place: '', auto_reorder: false })
const use = reactive<Record<string, number>>({})
const msg = reactive({ ok: '', err: '' })
const results = ref<{ brand: string; code: string; ok: boolean; message: string }[]>([])
async function load() {
  items.value = await api<I[]>('/business/stock')
  orders.value = (await api<O[]>('/orders').catch(() => [])).filter((o) => o.status === 'completed')
}
onMounted(load)
async function run(fn: () => Promise<unknown>, ok = '') {
  msg.ok = msg.err = ''
  try { await fn(); msg.ok = ok; await load() } catch (e: any) { msg.err = e.message }
}
const add = () => run(async () => {
  await api('/business/stock', { method: 'POST', body: { brand: nf.brand, code: nf.code, name: nf.name, qty: Number(nf.qty || 0), min_qty: Number(nf.min_qty || 0), place: nf.place || null, auto_reorder: nf.auto_reorder } })
  Object.assign(nf, { brand: '', code: '', name: '', qty: '', min_qty: '', place: '', auto_reorder: false })
}, 'Добавлено')
const spend = (i: I) => run(() => api(`/business/stock/${i.id}/use`, { method: 'POST', body: { qty: use[i.id] || 1 } }), `Списано: ${i.brand} ${i.code}`)
const toggleAuto = (i: I) => run(() => api(`/business/stock/${i.id}`, { method: 'PUT', body: { ...i, auto_reorder: !i.auto_reorder } }))
const del = (i: I) => window.confirm(`Убрать ${i.brand} ${i.code} со склада?`) && run(() => api(`/business/stock/${i.id}`, { method: 'DELETE' }))
async function reorder() {
  msg.ok = msg.err = ''
  results.value = await api('/business/stock/reorder', { method: 'POST' })
  await refreshCart()
}
const receive = (o: O) => run(() => api(`/business/stock/receive/${o.id}`, { method: 'POST' }), `Заказ №${o.number} оприходован`)
const low = computed(() => items.value.filter((i) => i.low).length)
</script>

<template>
  <div class="stack">
    <div v-if="low" class="card row warn">
      <span class="grow"><b>Заканчивается: {{ low }} поз.</b> Положим в корзину нужное количество по лучшей цене.</span>
      <button class="btn" @click="reorder">Докупить</button>
    </div>
    <div v-if="results.length" class="card stack small">
      <div v-for="r in results" :key="r.brand + r.code"><b>{{ r.brand }} {{ r.code }}</b>: <span :class="r.ok ? 'ok' : 'error'">{{ r.message }}</span></div>
      <div><NuxtLink to="/cart" class="btn btn-sm">В корзину</NuxtLink></div>
    </div>
    <p v-if="msg.ok" class="ok">{{ msg.ok }}</p>
    <p v-if="msg.err" class="error">{{ msg.err }}</p>
    <div class="table-wrap">
      <table class="table">
        <thead><tr><th>Деталь</th><th>Место</th><th class="num">Остаток</th><th class="num">Минимум</th><th>Докупать само</th><th>Списать</th><th /></tr></thead>
        <tbody>
          <tr v-for="i in items" :key="i.id" :class="{ low: i.low }">
            <td><b>{{ i.brand }} {{ i.code }}</b><div class="muted small">{{ i.name }}</div></td>
            <td>{{ i.place || '—' }}</td>
            <td class="num"><b>{{ i.qty }}</b><span v-if="i.low" class="badge badge-warn">мало</span></td>
            <td class="num">{{ i.min_qty }}</td>
            <td><input type="checkbox" :checked="i.auto_reorder" :aria-label="`Докупать ${i.code} автоматически`" @change="toggleAuto(i)" /></td>
            <td><div class="row nowrap"><input v-model.number="use[i.id]" type="number" min="1" class="input q" placeholder="1" aria-label="Сколько списать" /><button class="btn btn-ghost btn-sm" :disabled="!i.qty" @click="spend(i)">Списать</button></div></td>
            <td><button class="btn btn-ghost btn-sm" aria-label="Убрать" @click="del(i)">×</button></td>
          </tr>
          <tr v-if="!items.length"><td colspan="7" class="muted">Склад пуст. Добавьте позиции или оприходуйте полученный заказ.</td></tr>
        </tbody>
      </table>
    </div>
    <div class="cols">
      <form class="card stack" @submit.prevent="add">
        <h3>Добавить позицию</h3>
        <div class="row"><input v-model="nf.brand" class="input grow" required placeholder="Бренд" /><input v-model="nf.code" class="input grow" required placeholder="Артикул" /></div>
        <input v-model="nf.name" class="input" required placeholder="Название: фильтр масляный" />
        <div class="row"><input v-model="nf.qty" class="input grow" inputmode="numeric" placeholder="Сейчас, шт." /><input v-model="nf.min_qty" class="input grow" inputmode="numeric" placeholder="Минимум, шт." /><input v-model="nf.place" class="input grow" placeholder="Полка" /></div>
        <label class="row"><input v-model="nf.auto_reorder" type="checkbox" /> Докупать само: когда остаток ниже минимума, положим в корзину и напомним</label>
        <div><button class="btn">Добавить</button></div>
      </form>
      <div class="card stack">
        <h3>Приход из заказа</h3>
        <p class="muted small">Полученный заказ можно оприходовать: остатки увеличатся, новые детали появятся на складе.</p>
        <div v-for="o in orders" :key="o.id" class="row"><span class="grow">Заказ №{{ o.number }}</span><button class="btn btn-ghost btn-sm" @click="receive(o)">Оприходовать</button></div>
        <p v-if="!orders.length" class="muted small">Полученных заказов пока нет.</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
h3, p { margin: 0; }
.warn { background: #fff1d6; border-color: #f1d9a6; }
.num { text-align: right; }
.q { width: 64px; }
.nowrap { flex-wrap: nowrap; }
tr.low td { background: #fffaf0; }
.badge { margin-left: 6px; }
.cols { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 16px; align-items: start; }
@media (max-width: 860px) { .cols { grid-template-columns: 1fr; } }
.small { font-size: 13px; }
</style>
