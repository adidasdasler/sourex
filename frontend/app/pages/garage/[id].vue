<script setup lang="ts">
definePageMeta({ middleware: 'auth' })

interface Part { brand: string; code: string; qty: number }
interface Task {
  id: string; title: string; interval_km: number | null; interval_months: number | null
  last_done_km: number | null; last_done_at: string | null; parts: Part[]
  status: 'ok' | 'soon' | 'overdue' | 'unknown'; km_left: number | null; due_date: string | null; days_left: number | null
}
interface Book { vehicle: { id: string; title: string | null; make: string | null; model: string | null; year: number | null; mileage_km: number | null }; tasks: Task[] }

const route = useRoute()
const id = route.params.id as string
const { canSeePrices } = useAuth()
const { refresh: refreshCart } = useCart()
const book = ref<Book | null>(null)
const mileage = ref('')
const error = ref('')
const cartResult = ref<{ brand: string; code: string; ok: boolean; message: string }[]>([])
const editing = ref<string | null>(null)
const draft = reactive({ interval_km: '', interval_months: '', last_done_km: '', last_done_at: '', parts: '' })
const adding = reactive({ title: '', interval_km: '', interval_months: '' })

async function load() {
  book.value = await api<Book>(`/garage/${id}/service`)
  mileage.value = book.value.vehicle.mileage_km?.toString() || ''
}
onMounted(load)

async function run(fn: () => Promise<Book | unknown>) {
  error.value = ''
  try {
    const r = await fn()
    if (r && typeof r === 'object' && 'tasks' in (r as any)) book.value = r as Book
  } catch (e: any) { error.value = e.message }
}

const carName = computed(() => {
  const v = book.value?.vehicle
  return v ? v.title || [v.make, v.model].filter(Boolean).join(' ') || 'Машина' : ''
})
const dueCount = computed(() => book.value?.tasks.filter((t) => t.status === 'soon' || t.status === 'overdue').length || 0)

const saveMileage = () => run(async () => {
  await api(`/garage/${id}`, { method: 'PATCH', body: { mileage_km: Number(mileage.value) } })
  await load()
})
const done = (t: Task) => run(() => api(`/garage/${id}/service/${t.id}/done`, { method: 'POST', body: {} }))
const removeTask = (t: Task) => window.confirm(`Убрать «${t.title}» из книжки?`) && run(() => api(`/garage/${id}/service/${t.id}`, { method: 'DELETE' }))

function startEdit(t: Task) {
  editing.value = t.id
  Object.assign(draft, {
    interval_km: t.interval_km?.toString() || '',
    interval_months: t.interval_months?.toString() || '',
    last_done_km: t.last_done_km?.toString() || '',
    last_done_at: t.last_done_at || '',
    parts: t.parts.map((p) => `${p.brand} ${p.code}${p.qty > 1 ? ' x' + p.qty : ''}`).join('\n'),
  })
}
function parseParts(text: string): Part[] {
  return text.split('\n').map((l) => l.trim()).filter(Boolean).map((l) => {
    const m = l.match(/^(\S+)\s+(.+?)(?:\s+[xх×](\d+))?$/i)
    return m ? { brand: m[1]!, code: m[2]!, qty: Number(m[3] || 1) } : null
  }).filter(Boolean) as Part[]
}
const num = (s: string) => (s.trim() ? Number(s) : null)
const saveEdit = (t: Task) => run(async () => {
  const r = await api(`/garage/${id}/service/${t.id}`, {
    method: 'PATCH',
    body: {
      interval_km: num(draft.interval_km), interval_months: num(draft.interval_months),
      last_done_km: num(draft.last_done_km), last_done_at: draft.last_done_at || null,
      parts: parseParts(draft.parts),
    },
  })
  editing.value = null
  return r
})
const addTask = () => run(async () => {
  const r = await api(`/garage/${id}/service`, {
    method: 'POST',
    body: { title: adding.title, interval_km: num(adding.interval_km), interval_months: num(adding.interval_months) },
  })
  Object.assign(adding, { title: '', interval_km: '', interval_months: '' })
  return r
})
const toCart = (taskIds?: string[]) => run(async () => {
  cartResult.value = await api(`/garage/${id}/service/to-cart`, { method: 'POST', body: taskIds ? { task_ids: taskIds } : {} })
  await refreshCart()
})

const label: Record<string, string> = { ok: 'В норме', soon: 'Скоро', overdue: 'Пора', unknown: 'Нет данных' }
const tone: Record<string, string> = { ok: 'badge-good', soon: 'badge-warn', overdue: 'badge-accent', unknown: '' }
function left(t: Task) {
  const out = []
  if (t.km_left != null) out.push(t.km_left >= 0 ? `через ${t.km_left.toLocaleString('ru-RU')} км` : `просрочено на ${(-t.km_left).toLocaleString('ru-RU')} км`)
  if (t.due_date) out.push(t.days_left! >= 0 ? `до ${date(t.due_date)}` : `срок был ${date(t.due_date)}`)
  return out.join(' или ') || 'Укажите, когда делали в последний раз'
}
const every = (t: Task) => [t.interval_km && `${t.interval_km.toLocaleString('ru-RU')} км`, t.interval_months && `${t.interval_months} мес.`].filter(Boolean).join(' или ')
</script>

<template>
  <div v-if="book" class="container section stack">
    <PageHead :back="{ to: '/cabinet?tab=garage', label: 'Гараж' }" kicker="Сервисная книжка" :title="carName">
      <template #aside>
        <form class="row" @submit.prevent="saveMileage">
          <label class="field inline">Пробег, км<input v-model="mileage" class="input km" inputmode="numeric" maxlength="7" /></label>
          <button class="btn">Обновить</button>
        </form>
      </template>
    </PageHead>
    <BudgetCard :vehicle-id="id" :make="book.vehicle.make" />
    <p class="muted">Сервисная книжка: отмечайте выполненные работы, и мы напомним о следующих в кабинете и на почту. Интервалы типовые, их можно поменять.</p>

    <div v-if="dueCount" class="card due row">
      <div class="grow"><b>Подходит срок: {{ dueCount }} {{ dueCount === 1 ? 'работа' : dueCount < 5 ? 'работы' : 'работ' }}</b>
        <div class="muted small">Соберём нужные детали в корзину по артикулам из книжки.</div></div>
      <button v-if="canSeePrices" class="btn" @click="toCart()">Собрать в корзину</button>
      <NuxtLink v-else to="/tariffs" class="btn">Нужна подписка</NuxtLink>
    </div>
    <div v-if="cartResult.length" class="card stack small">
      <div v-for="r in cartResult" :key="r.brand + r.code"><b>{{ r.brand }} {{ r.code }}</b>: <span :class="r.ok ? 'ok' : 'error'">{{ r.message }}</span></div>
      <div><NuxtLink to="/cart" class="btn btn-sm">В корзину</NuxtLink></div>
    </div>
    <p v-if="error" class="error">{{ error }}</p>

    <div v-for="t in book.tasks" :key="t.id" class="card task stack">
      <div class="row">
        <b class="grow">{{ t.title }}</b>
        <span class="badge" :class="tone[t.status]">{{ label[t.status] }}</span>
      </div>
      <div class="muted small">Каждые {{ every(t) }} · {{ left(t) }}<template v-if="t.last_done_km != null || t.last_done_at"> · последний раз: {{ [t.last_done_km != null && `${t.last_done_km.toLocaleString('ru-RU')} км`, t.last_done_at && date(t.last_done_at)].filter(Boolean).join(', ') }}</template></div>
      <div v-if="t.parts.length" class="small">Детали: {{ t.parts.map((p) => `${p.brand} ${p.code}${p.qty > 1 ? ' ×' + p.qty : ''}`).join(', ') }}</div>

      <form v-if="editing === t.id" class="stack" @submit.prevent="saveEdit(t)">
        <div class="fields">
          <label class="field">Интервал, км<input v-model="draft.interval_km" class="input" inputmode="numeric" /></label>
          <label class="field">Интервал, мес.<input v-model="draft.interval_months" class="input" inputmode="numeric" /></label>
          <label class="field">Последний раз, км<input v-model="draft.last_done_km" class="input" inputmode="numeric" /></label>
          <label class="field">Последний раз, дата<input v-model="draft.last_done_at" class="input" type="date" /></label>
        </div>
        <label class="field">Артикулы деталей, по одному в строке: «бренд артикул», для нескольких штук «x4»
          <textarea v-model="draft.parts" class="input area" rows="3" placeholder="KNECHT OC90&#10;NGK BKR6E x4" />
        </label>
        <div class="row"><button class="btn btn-sm">Сохранить</button><button type="button" class="btn btn-ghost btn-sm" @click="editing = null">Отмена</button></div>
      </form>
      <div v-else class="row">
        <button class="btn btn-dark btn-sm" @click="done(t)">Сделано сегодня</button>
        <button class="btn btn-ghost btn-sm" @click="startEdit(t)">Настроить</button>
        <button v-if="t.parts.length && canSeePrices" class="btn btn-ghost btn-sm" @click="toCart([t.id])">Детали в корзину</button>
        <button class="btn btn-ghost btn-sm" @click="removeTask(t)">Убрать</button>
      </div>
    </div>

    <form class="card stack" @submit.prevent="addTask">
      <h3>Добавить работу</h3>
      <div class="fields">
        <label class="field">Название<input v-model="adding.title" class="input" required placeholder="Антифриз" /></label>
        <label class="field">Каждые, км<input v-model="adding.interval_km" class="input" inputmode="numeric" /></label>
        <label class="field">Каждые, мес.<input v-model="adding.interval_months" class="input" inputmode="numeric" /></label>
      </div>
      <div><button class="btn btn-sm">Добавить</button></div>
    </form>
  </div>
</template>

<style scoped>
.small { font-size: 14px; }
.inline { flex-direction: row; align-items: center; gap: 8px; }
.km { width: 140px; }
.due { background: var(--rec); border-color: #f0d3c4; }
.fields { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 12px; }
.area { height: auto; padding: 10px 14px; font-family: inherit; }
.task { gap: 8px; }
p { margin: 0; }
</style>
