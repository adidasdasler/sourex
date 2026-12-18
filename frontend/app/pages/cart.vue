<script setup lang="ts">
definePageMeta({ middleware: 'auth' })

interface Point { id: string; city: string; address: string; hours: string }
const { user } = useAuth()
const { cart, refresh, setQty, notes } = useCart()
const failed = computed(() => notes.value.filter((n) => !n.ok))
onBeforeUnmount(() => { notes.value = [] })

const share = reactive({ open: false, title: 'Смета', note: '', url: '', error: '', copied: false, forClient: false, client_id: '', markup: 20 })
async function makeEstimate() {
  share.error = ''
  try {
    const body: Record<string, unknown> = { title: share.title, note: share.note || null }
    if (share.forClient) Object.assign(body, { for_client: true, client_id: share.client_id || null, markup_percent: share.markup })
    const e = await api<{ token: string }>('/estimates', { method: 'POST', body })
    share.url = `${window.location.origin}/estimate/${e.token}`
  } catch (e: any) { share.error = e.message }
}
async function copy() {
  await navigator.clipboard?.writeText(share.url).catch(() => {})
  share.copied = true
}
interface Method { code: string; title: string; note: string; needs_address: boolean; price_from: number | null; points: Point[] }
interface Quote { price: number; days_min: number; days_max: number; estimated: boolean }
const city = ref('Пермь')
const methods = ref<Method[]>([])
const quote = ref<Quote | null>(null)
const quoteErr = ref('')
const quoting = ref(false)
const cars = ref<{ id: string; title: string | null; make: string | null; model: string | null; year: number | null }[]>([])
const carLabel = (v: (typeof cars.value)[number]) => v.title || [v.make, v.model, v.year].filter(Boolean).join(' ')
const { biz, profile } = useBusiness()
const clients = ref<{ id: string; name: string }[]>([])
const form = reactive({ vehicle_id: '', method: 'courier', point_id: '', address: '', recipient_name: user.value?.name || '', recipient_phone: user.value?.phone || '', comment: '' })
const error = ref('')
const changes = ref<{ name: string; change: string; old?: number; new?: number }[]>([])
const busy = ref(false)

const method = computed(() => methods.value.find((m) => m.code === form.method))
async function loadMethods() {
  methods.value = (await api<{ methods: Method[] }>('/delivery/options', { query: { city: city.value } })).methods
  if (!methods.value.some((m) => m.code === form.method)) form.method = methods.value[0]?.code || 'courier'
  if (form.method === 'pickup' && !method.value?.points.some((p) => p.id === form.point_id)) form.point_id = method.value?.points[0]?.id || ''
  await recalc()
}
let timer: ReturnType<typeof setTimeout> | undefined
async function recalc() {
  quote.value = null
  quoteErr.value = ''
  if (form.method === 'courier' && form.address.trim().length < 8) return
  if (form.method === 'pickup' && !form.point_id) return
  quoting.value = true
  try {
    quote.value = await api<Quote>('/delivery/quote', { method: 'POST', body: { city: city.value, method: form.method, point_id: form.point_id || null, address: form.address || null } })
  } catch (e: any) { quoteErr.value = e.message } finally { quoting.value = false }
}
watch(() => form.address, () => { clearTimeout(timer); timer = setTimeout(recalc, 600) })
watch(() => [form.method, form.point_id], () => {
  if (form.method === 'pickup' && !form.point_id) form.point_id = method.value?.points[0]?.id || ''
  recalc()
})
onMounted(async () => {
  await Promise.all([refresh(), loadMethods()])
  cars.value = await api<typeof cars.value>('/garage').catch(() => [])
  if (biz.value) {
    clients.value = await api<typeof clients.value>('/business/clients').catch(() => [])
    share.markup = profile.value?.markup_percent ?? 20
  }
})

const total = computed(() => cart.value.subtotal + (quote.value?.price || 0))
interface Plan { parts: number; every_days: number; first: number; part: number; overpay: number; title: string }
const inst = ref<{ available: boolean; provider: string | null; plans: Plan[] } | null>(null)
const installment = ref(false)
watch(total, async (t) => {
  inst.value = t ? await api<typeof inst.value>('/installments/offer', { query: { amount: t } }).catch(() => null) : null
  if (!inst.value?.available) installment.value = false
}, { immediate: true })

async function checkout() {
  error.value = ''
  changes.value = []
  busy.value = true
  try {
    const r = await api<{ confirmation_url: string; number: number }>('/orders/checkout', {
      method: 'POST',
      body: { ...form, city: city.value, point_id: form.method === 'pickup' ? form.point_id : null, address: form.method === 'courier' ? form.address : null, comment: form.comment || null, vehicle_id: form.vehicle_id || null, installment: installment.value },
    })
    await refresh()
    await payByUrl(r.confirmation_url, '/cabinet?tab=orders')
  } catch (e: any) {
    error.value = e.message
    if (e.status === 409) {
      await refresh()
      changes.value = (e as any).details || []
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="container section stack">
    <PageHead title="Корзина" :lead="cart.items.length ? 'Проверьте детали, выберите, как получить заказ, и оплатите. Цену доставки покажем до оплаты.' : undefined" />
    <div v-if="!cart.items.length" class="empty">
      <b>В корзине пусто</b>
      <p>Найдите деталь по артикулу или отправьте VIN в подбор, и эксперт соберёт корзину за вас.</p>
      <div class="row"><NuxtLink to="/search" class="btn">Найти запчасти</NuxtLink><NuxtLink to="/selection" class="btn btn-ghost">Подбор под ключ</NuxtLink></div>
    </div>

    <div v-if="failed.length" class="card warn">
      <b>Не всё удалось добавить:</b>
      <div v-for="n in failed" :key="n.brand + n.code">{{ n.brand }} {{ n.code }}: {{ n.message }}</div>
    </div>

    <div v-if="cart.items.length" class="layout">
      <div class="stack">
        <div v-for="i in cart.items" :key="i.id" class="card item">
          <div class="grow">
            <b>{{ i.brand }} {{ i.code }}</b>
            <div>{{ i.name }}</div>
            <div class="muted small">
              {{ rub(i.price) }} за шт.
              <span v-if="i.eta_date" class="eta"> · привезём до {{ shortDate(i.eta_date) }}</span>
              <span v-else-if="i.delivery_days_max != null"> · до {{ i.delivery_days_max }} дн. до отгрузки</span>
              <span v-if="!i.returnable"> · без возврата</span>
            </div>
          </div>
          <div class="qty">
            <button class="btn btn-ghost btn-sm" aria-label="Меньше" @click="setQty(i.id, i.qty - i.packing)">−</button>
            <b>{{ i.qty }}</b>
            <button class="btn btn-ghost btn-sm" aria-label="Больше" @click="setQty(i.id, i.qty + i.packing)">+</button>
          </div>
          <b class="sum">{{ rub(i.sum) }}</b>
        </div>

        <div class="card stack">
          <div class="row">
            <div class="grow"><b>Смета для мастера или друга</b><div class="muted small">Ссылка на состав корзины. Оптовые цены по ней видят только подписчики, остальные видят розницу.</div></div>
            <button v-if="!share.open" class="btn btn-ghost btn-sm" @click="share.open = true">Поделиться</button>
          </div>
          <template v-if="share.open">
            <form v-if="!share.url" class="stack" @submit.prevent="makeEstimate">
              <label class="field">Название<input v-model="share.title" class="input" maxlength="120" required /></label>
              <label class="field">Комментарий<input v-model="share.note" class="input" maxlength="1000" placeholder="Например: ТО на 90 000 км" /></label>
              <template v-if="biz">
                <label class="check"><input v-model="share.forClient" type="checkbox" /> Смета для моего клиента: мои цены с наценкой, без оптовых</label>
                <div v-if="share.forClient" class="row">
                  <select v-model="share.client_id" class="input grow" aria-label="Клиент"><option value="">Клиент не выбран</option><option v-for="c in clients" :key="c.id" :value="c.id">{{ c.name }}</option></select>
                  <label class="row mk">Наценка <input v-model.number="share.markup" type="number" min="0" max="300" class="input w80" /> %</label>
                </div>
              </template>
              <div><button class="btn btn-dark btn-sm">Получить ссылку</button></div>
            </form>
            <div v-else class="row">
              <input class="input grow" :value="share.url" readonly @focus="($event.target as HTMLInputElement).select()" />
              <button class="btn btn-sm" @click="copy">{{ share.copied ? 'Скопировано' : 'Копировать' }}</button>
            </div>
            <p v-if="share.error" class="error">{{ share.error }}</p>
          </template>
        </div>
      </div>

      <form class="card stack side" @submit.prevent="checkout">
        <h3>Получение</h3>
        <label class="field">Город
          <select v-model="city" class="input" @change="loadMethods">
            <option>Пермь</option><option>Москва</option>
          </select>
        </label>
        <div class="methods">
          <label v-for="m in methods" :key="m.code" class="opt" :class="{ on: form.method === m.code }">
            <input v-model="form.method" type="radio" :value="m.code" />
            <span><b>{{ m.title }}</b><span v-if="m.price_from" class="muted"> · от {{ rub(m.price_from) }}</span><br /><span class="muted small">{{ m.note }}</span></span>
          </label>
        </div>
        <label v-if="form.method === 'courier'" class="field">Адрес доставки
          <input v-model="form.address" class="input" required minlength="8" maxlength="300" placeholder="ул. Ленина, 10, кв. 5" autocomplete="street-address" />
        </label>
        <label v-else class="field">Пункт выдачи
          <select v-model="form.point_id" class="input" required>
            <option v-for="p in method?.points" :key="p.id" :value="p.id">{{ p.address }}</option>
          </select>
        </label>
        <label v-if="cars.length" class="field">Для какой машины
          <select v-model="form.vehicle_id" class="input"><option value="">Не указывать</option><option v-for="v in cars" :key="v.id" :value="v.id">{{ carLabel(v) }}</option></select>
        </label>
        <label class="field">Получатель<input v-model="form.recipient_name" class="input" required minlength="2" /></label>
        <label class="field">Телефон<input v-model="form.recipient_phone" class="input" required placeholder="+79991234567" pattern="\+7\d{10}" /></label>
        <label class="field">Комментарий<input v-model="form.comment" class="input" maxlength="500" /></label>
        <div class="lines">
          <div class="row"><span class="grow">Детали<span class="muted small"> · оплата поставщику</span></span><span>{{ rub(cart.subtotal) }}</span></div>
          <div class="row"><span class="grow">Агентское вознаграждение</span><span class="muted small">входит в подписку</span></div>
          <div class="row"><span class="grow">Доставка<span v-if="quote?.estimated" class="muted small"> (примерно)</span></span>
            <span v-if="quote">{{ rub(quote.price) }}</span><span v-else-if="quoting" class="muted">считаем…</span><span v-else class="muted small">укажите адрес</span></div>
          <p v-if="quoteErr" class="error small">{{ quoteErr }}</p>
          <div class="row tot"><span class="grow">Итого</span><span>{{ rub(total) }}</span></div>
          <div v-if="cart.savings" class="saved">С подпиской вы экономите <b>{{ rub(cart.savings) }}</b> против розницы</div>
        </div>
        <label v-if="inst?.available" class="inst">
          <input v-model="installment" type="checkbox" />
          <span><b>Оплатить частями</b> · {{ inst.plans[0]!.title }}: сейчас {{ rub(inst.plans[0]!.first) }}, потом {{ inst.plans[0]!.parts - 1 }} × {{ rub(inst.plans[0]!.part) }}<span v-if="!inst.plans[0]!.overpay">, без переплаты</span></span>
        </label>
        <div v-if="changes.length" class="card warn">
          <b>Пока вы выбирали, у поставщика изменилось:</b>
          <div v-for="c in changes" :key="c.name">
            {{ c.name }}: <span v-if="c.change === 'price'">цена {{ rub(c.old) }} → {{ rub(c.new) }}</span><span v-else>нет в нужном количестве</span>
          </div>
          <div class="muted small">Корзина обновлена. Проверьте и оформите ещё раз.</div>
        </div>
        <p v-else-if="error" class="error">{{ error }}</p>
        <button class="btn" :disabled="busy || !quote">{{ busy ? 'Проверяем цены…' : installment ? 'Оформить и оплатить частями' : 'Оформить и оплатить' }}</button>
        <p class="muted small">Перед оплатой мы ещё раз проверим цену и наличие у поставщика.</p>
      </form>
    </div>
  </div>
</template>

<style scoped>
.methods { display: flex; flex-direction: column; gap: 8px; }
.opt { display: flex; gap: 10px; align-items: flex-start; border: 2px solid var(--line); border-radius: var(--r); padding: 10px 12px; cursor: pointer; }
.opt.on { border-color: var(--accent); background: var(--rec); }
.opt input { margin-top: 4px; accent-color: var(--accent); }
.inst { display: flex; gap: 10px; align-items: flex-start; background: var(--soft); border-radius: var(--r); padding: 10px 12px; font-size: 14px; cursor: pointer; }
.inst input { margin-top: 3px; accent-color: var(--accent); }
.layout { display: grid; grid-template-columns: minmax(0, 1fr) 380px; gap: 16px; align-items: start; }
@media (max-width: 900px) { .layout { grid-template-columns: 1fr; } }
.item { display: flex; gap: 16px; align-items: center; flex-wrap: wrap; }
.qty { display: flex; align-items: center; gap: 10px; }
.sum { min-width: 100px; text-align: right; }
.small { font-size: 14px; }
.eta { color: var(--good); font-weight: 600; }
.check { display: flex; gap: 8px; align-items: center; font-size: 14px; }
.mk { gap: 6px; font-size: 14px; }
.w80 { width: 80px; }
.lines { border-top: 1px solid var(--line); padding-top: 10px; display: flex; flex-direction: column; gap: 4px; }
.tot { font-weight: 800; font-size: 20px; }
.saved { margin-top: 6px; background: #e3f1e8; color: var(--good); border-radius: var(--r-sm); padding: 8px 10px; font-size: 14px; }
.warn { background: var(--rec); border-color: #f0d3c4; padding: 14px; }
p { margin: 0; }
</style>
