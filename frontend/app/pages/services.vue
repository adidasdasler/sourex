<script setup lang="ts">
interface P { id: string; name: string; kind: string; city: string; address: string; phone: string | null; hours: string | null; note: string | null }
interface B { id: string; number: number; kind_title: string; partner: P; desired_date: string; status: string; status_title: string; partner_note: string | null; car: string | null; order_number: number | null }
interface V { id: string; make: string | null; model: string | null; year: number | null; title: string | null }
const route = useRoute()
const { user, ensureLoaded } = useAuth()
const kind = ref((route.query.kind as string) || 'service')
const city = ref('')
const data = ref<{ partners: P[]; booking_kinds: Record<string, { partner_kind: string; title: string }> } | null>(null)
const mine = ref<B[]>([])
const cars = ref<V[]>([])
const open = ref<string | null>(null)
const tomorrow = new Date(Date.now() + 864e5).toISOString().slice(0, 10)
const form = reactive({ kind: '', desired_date: tomorrow, phone: '', vehicle_id: '', comment: '' })
const error = ref('')
const done = ref('')
async function load() {
  data.value = await api('/partners', { query: { kind: kind.value, city: city.value || undefined } })
}
async function loadMine() {
  if (!user.value) return
  ;[mine.value, cars.value] = await Promise.all([api<B[]>('/bookings'), api<V[]>('/garage')])
}
onMounted(async () => { await ensureLoaded(); form.phone = user.value?.phone || ''; await Promise.all([load(), loadMine()]) })
watch([kind, city], load)
const kindsFor = computed(() => Object.entries(data.value?.booking_kinds || {}).filter(([, v]) => v.partner_kind === kind.value))
function start(p: P) {
  open.value = p.id
  form.kind = kindsFor.value[0]?.[0] || ''
  form.vehicle_id = cars.value[0]?.id || ''
  error.value = ''
}
async function book(p: P) {
  error.value = ''
  try {
    const b = await api<B>('/bookings', { method: 'POST', body: { partner_id: p.id, kind: form.kind, desired_date: form.desired_date, phone: form.phone, vehicle_id: form.vehicle_id || null, order_id: (route.query.order as string) || null, comment: form.comment || null } })
    done.value = `Заявка №${b.number} отправлена. Партнёр подтвердит время, мы пришлём уведомление.`
    open.value = null
    await loadMine()
  } catch (e: any) { error.value = e.message }
}
async function cancel(b: B) { await api(`/bookings/${b.id}/cancel`, { method: 'POST' }); await loadMine() }
const label = (v: V) => v.title || [v.make, v.model, v.year].filter(Boolean).join(' ')
const tone: Record<string, string> = { confirmed: 'badge-good', new: 'badge-warn', done: 'badge-good' }
</script>

<template>
  <div class="container section stack">
    <h1>Установка и шиномонтаж</h1>
    <p class="muted lead">Проверенные сервисы-партнёры: поставят купленные у нас детали, сделают диагностику, переобуют машину и сохранят шины до следующего сезона.</p>
    <div class="row">
      <div class="seg">
        <button class="segb" :class="{ on: kind === 'service' }" @click="kind = 'service'">Автосервисы</button>
        <button class="segb" :class="{ on: kind === 'tires' }" @click="kind = 'tires'">Шиномонтаж и хранение</button>
      </div>
      <select v-model="city" class="input sel" aria-label="Город"><option value="">Все города</option><option>Москва</option><option>Пермь</option></select>
    </div>
    <p v-if="done" class="ok">{{ done }}</p>
    <p v-if="data && !data.partners.length" class="card muted">Здесь пока нет партнёров. Мы подключаем сервисы в Москве и Перми.</p>
    <div class="grid">
      <div v-for="p in data?.partners" :key="p.id" class="card stack">
        <div><b>{{ p.name }}</b><div class="muted small">{{ p.city }}, {{ p.address }}<template v-if="p.hours"> · {{ p.hours }}</template></div></div>
        <p v-if="p.note">{{ p.note }}</p>
        <template v-if="open === p.id">
          <form class="stack" @submit.prevent="book(p)">
            <label class="field">Что нужно<select v-model="form.kind" class="input"><option v-for="[k, v] in kindsFor" :key="k" :value="k">{{ v.title }}</option></select></label>
            <label class="field">Удобная дата<input v-model="form.desired_date" type="date" class="input" :min="tomorrow" required /></label>
            <label v-if="cars.length" class="field">Машина<select v-model="form.vehicle_id" class="input"><option v-for="v in cars" :key="v.id" :value="v.id">{{ label(v) }}</option><option value="">Не указывать</option></select></label>
            <label class="field">Телефон<input v-model="form.phone" class="input" required pattern="\+7\d{10}" placeholder="+79991234567" /></label>
            <label class="field">Комментарий<input v-model="form.comment" class="input" maxlength="500" placeholder="Удобное время, что поставить" /></label>
            <div class="row"><button class="btn">Записаться</button><button type="button" class="btn btn-ghost" @click="open = null">Отмена</button></div>
            <p v-if="error" class="error">{{ error }}</p>
          </form>
        </template>
        <div v-else-if="user"><button class="btn btn-dark btn-sm" @click="start(p)">Записаться</button></div>
        <div v-else><NuxtLink :to="{ path: '/login', query: { next: route.fullPath } }" class="btn btn-ghost btn-sm">Войти, чтобы записаться</NuxtLink></div>
      </div>
    </div>

    <template v-if="mine.length">
      <h2>Мои записи</h2>
      <div class="table-wrap">
        <table class="table">
          <tbody>
            <tr v-for="b in mine" :key="b.id">
              <td><b>№{{ b.number }} · {{ b.kind_title }}</b><div class="muted small">{{ b.partner.name }}, {{ b.partner.address }}<template v-if="b.car"> · {{ b.car }}</template><template v-if="b.partner_note"> · {{ b.partner_note }}</template></div></td>
              <td>{{ date(b.desired_date) }}</td>
              <td><span class="badge" :class="tone[b.status]">{{ b.status_title }}</span></td>
              <td class="num"><button v-if="['new', 'confirmed'].includes(b.status)" class="btn btn-ghost btn-sm" @click="cancel(b)">Отменить</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>

<style scoped>
h1, h2, p { margin: 0; }
.lead { max-width: 760px; font-size: 17px; }
.small { font-size: 13px; }
.seg { display: flex; gap: 2px; background: var(--soft); border-radius: var(--r); padding: 3px; }
.segb { border: 0; background: none; padding: 8px 14px; border-radius: var(--r-sm); font: inherit; font-weight: 700; color: var(--muted); cursor: pointer; }
.segb.on { background: var(--surface); color: var(--ink); box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08); }
.sel { width: auto; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 12px; align-items: start; }
</style>
