<script setup lang="ts">
interface P { id: string; name: string; kind: string; city: string; address: string; phone: string | null; hours: string | null; note: string | null; commission_percent: number; is_active: boolean }
interface B { id: string; number: number; kind_title: string; partner: { name: string; address: string }; desired_date: string; phone: string; comment: string | null; status: string; status_title: string; car: string | null; order_number: number | null; user_email: string | null; job_price: number | null; commission: number | null }
const partners = ref<P[]>([])
const bookings = ref<B[]>([])
const filter = ref('new,confirmed')
const blank = { name: '', kind: 'service', city: 'Москва', address: '', phone: '', hours: '', note: '', commission_percent: 10, is_active: true }
const form = reactive({ ...blank })
const editing = ref<string | null>(null)
const error = ref('')
async function load() {
  ;[partners.value, bookings.value] = await Promise.all([api<P[]>('/admin/partners'), api<B[]>('/admin/bookings', { query: { status: filter.value } })])
}
onMounted(load)
watch(filter, load)
function edit(p: P) { editing.value = p.id; Object.assign(form, { ...p, phone: p.phone || '', hours: p.hours || '', note: p.note || '' }) }
async function save() {
  error.value = ''
  const body = { ...form, phone: form.phone || null, hours: form.hours || null, note: form.note || null }
  try {
    if (editing.value) await api(`/admin/partners/${editing.value}`, { method: 'PUT', body })
    else await api('/admin/partners', { method: 'POST', body })
    editing.value = null
    Object.assign(form, blank)
    await load()
  } catch (e: any) { error.value = e.message }
}
async function setStatus(b: B, status: string) {
  error.value = ''
  const body: Record<string, unknown> = { status }
  if (status === 'confirmed') { const note = window.prompt('Время и детали для клиента', ''); if (note === null) return; body.note = note || null }
  if (status === 'done') { const price = window.prompt('Стоимость работ, ₽ (для комиссии)', ''); if (price === null) return; body.job_price = Number(price) || null }
  try { await api(`/admin/bookings/${b.id}/status`, { method: 'POST', body }); await load() } catch (e: any) { error.value = e.message }
}
const kindTitle: Record<string, string> = { service: 'Автосервис', tires: 'Шиномонтаж' }
</script>

<template>
  <div class="stack">
    <p v-if="error" class="error">{{ error }}</p>
    <div class="row"><h3 class="grow">Записи клиентов</h3>
      <select v-model="filter" class="input sel"><option value="new,confirmed">Активные</option><option value="done">Выполненные</option><option value="canceled">Отменённые</option></select>
    </div>
    <div v-if="!bookings.length" class="card muted">Записей нет.</div>
    <div v-else class="table-wrap">
      <table class="table">
        <tbody>
          <tr v-for="b in bookings" :key="b.id">
            <td><b>№{{ b.number }} · {{ b.kind_title }}</b><div class="muted small">{{ b.partner.name }} · {{ b.user_email }}, {{ b.phone }}<template v-if="b.car"> · {{ b.car }}</template><template v-if="b.order_number"> · заказ №{{ b.order_number }}</template><template v-if="b.comment"> · {{ b.comment }}</template></div></td>
            <td>{{ date(b.desired_date) }}</td>
            <td><span class="badge">{{ b.status_title }}</span><div v-if="b.commission" class="small ok">комиссия {{ rub(b.commission) }}</div></td>
            <td class="num">
              <button v-if="b.status === 'new'" class="btn btn-sm" @click="setStatus(b, 'confirmed')">Подтвердить</button>
              <button v-if="b.status === 'confirmed'" class="btn btn-dark btn-sm" @click="setStatus(b, 'done')">Выполнена</button>
              <button v-if="['new', 'confirmed'].includes(b.status)" class="btn btn-ghost btn-sm" @click="setStatus(b, 'canceled')">Отменить</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <h3>Партнёры</h3>
    <div class="table-wrap">
      <table class="table">
        <thead><tr><th>Партнёр</th><th>Тип</th><th class="num">Комиссия</th><th></th></tr></thead>
        <tbody>
          <tr v-for="p in partners" :key="p.id" :class="{ off: !p.is_active }">
            <td><b>{{ p.name }}</b><div class="muted small">{{ p.city }}, {{ p.address }}<template v-if="p.phone"> · {{ p.phone }}</template></div></td>
            <td>{{ kindTitle[p.kind] }}</td>
            <td class="num">{{ p.commission_percent }}%</td>
            <td class="num"><button class="btn btn-ghost btn-sm" @click="edit(p)">Изменить</button></td>
          </tr>
        </tbody>
      </table>
    </div>
    <form class="card grid" @submit.prevent="save">
      <label class="field">Название<input v-model="form.name" class="input" required minlength="2" /></label>
      <label class="field">Тип<select v-model="form.kind" class="input"><option value="service">Автосервис</option><option value="tires">Шиномонтаж и хранение</option></select></label>
      <label class="field">Город<input v-model="form.city" class="input" required /></label>
      <label class="field">Адрес<input v-model="form.address" class="input" required /></label>
      <label class="field">Телефон<input v-model="form.phone" class="input" /></label>
      <label class="field">Часы работы<input v-model="form.hours" class="input" placeholder="Ежедневно 9–21" /></label>
      <label class="field wide">Для клиента: что умеют<input v-model="form.note" class="input" maxlength="500" /></label>
      <label class="field">Комиссия, %<input v-model.number="form.commission_percent" type="number" min="0" max="100" class="input" /></label>
      <label class="field chk"><span><input v-model="form.is_active" type="checkbox" /> Показывать клиентам</span></label>
      <div class="row wide"><button class="btn">{{ editing ? 'Сохранить' : 'Добавить партнёра' }}</button><button v-if="editing" type="button" class="btn btn-ghost" @click="editing = null; Object.assign(form, blank)">Отмена</button></div>
    </form>
  </div>
</template>

<style scoped>
h3, p { margin: 0; }
.small { font-size: 13px; }
.sel { width: auto; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
.wide { grid-column: 1 / -1; }
.chk { justify-content: flex-end; }
.off { opacity: 0.5; }
</style>
