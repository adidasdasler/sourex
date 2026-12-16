<script setup lang="ts">
interface Acc { company: string; inn: string | null; seats: number; ends_at: string | null; active: boolean; emails: string[] }
const { user, ensureLoaded } = useAuth()
const acc = ref<Acc | null>(null)
const form = reactive({ company: '', inn: '', seats: 5, months: 12 })
const quote = ref<{ seat_price: number; amount: number } | null>(null)
const emails = ref('')
const msg = reactive({ err: '', ok: '' })
async function load() {
  if (!user.value) return
  acc.value = await api<Acc>('/corporate/me').catch(() => null)
  if (acc.value) { emails.value = acc.value.emails.join('\n'); form.company = acc.value.company; form.inn = acc.value.inn || ''; form.seats = Math.max(acc.value.seats, 2) }
}
async function recalc() { quote.value = await api<typeof quote.value>('/corporate/quote', { query: { seats: form.seats, months: form.months } }).catch(() => null) }
onMounted(async () => { await ensureLoaded(); await load(); await recalc() })
watch(() => [form.seats, form.months], recalc)
async function buy() {
  if (!user.value) return navigateTo('/login?next=/corporate')
  msg.err = ''
  try {
    const r = await api<{ payment_url: string }>('/corporate', { method: 'POST', body: { company: form.company, inn: form.inn || null, seats: form.seats, months: form.months } })
    await payByUrl(r.payment_url, '/corporate?paid=1')
    await load()
    msg.ok = 'Оплачено. Впишите почты сотрудников ниже.'
  } catch (e: any) { msg.err = e.message }
}
async function save() {
  msg.err = ''
  msg.ok = ''
  try {
    acc.value = await api<Acc>('/corporate/seats', { method: 'PUT', body: { emails: emails.value.split(/[\s,;]+/).filter(Boolean) } })
    msg.ok = 'Сохранено. Сотрудники входят по своей почте и сразу видят оптовые цены.'
  } catch (e: any) { msg.err = e.message }
}
const used = computed(() => emails.value.split(/[\s,;]+/).filter(Boolean).length)
</script>

<template>
  <div class="container section stack">
    <h1>Sourex для компании</h1>
    <p class="lead">Компания оплачивает доступ к оптовым ценам для сотрудников: водителей, механиков, снабженцев. Вы вписываете их почты, они входят и покупают сами. Один счёт на всех.</p>
    <div class="lay">
      <form class="card stack" @submit.prevent="buy">
        <h2>{{ acc?.active ? 'Продлить или добавить места' : 'Подключить' }}</h2>
        <label class="field">Компания<input v-model="form.company" class="input" required minlength="2" maxlength="200" placeholder="ООО «Ромашка»" /></label>
        <label class="field">ИНН<input v-model="form.inn" class="input" inputmode="numeric" pattern="\d{10}|\d{12}" placeholder="10 или 12 цифр" /></label>
        <div class="row">
          <label class="field grow">Мест<input v-model.number="form.seats" type="number" min="2" max="500" class="input" /></label>
          <label class="field grow">Срок
            <select v-model.number="form.months" class="input"><option :value="1">1 месяц</option><option :value="3">3 месяца</option><option :value="6">6 месяцев (−10%)</option><option :value="12">12 месяцев (−20%)</option></select>
          </label>
        </div>
        <p v-if="quote" class="sum">{{ rub(quote.amount) }} <span class="muted">· {{ rub(quote.seat_price) }} за место в месяц без скидки</span></p>
        <button class="btn">Оплатить</button>
        <p class="muted small">Закрывающие документы для бухгалтерии пришлём на почту.</p>
      </form>
      <div v-if="acc" class="card stack">
        <h2>{{ acc.company }}</h2>
        <p v-if="acc.active" class="ok">Действует до {{ date(acc.ends_at) }} · мест: {{ acc.seats }}</p>
        <p v-else class="error">Доступ не оплачен или закончился</p>
        <label class="field">Почты сотрудников, по одной в строке ({{ used }} из {{ acc.seats }})
          <textarea v-model="emails" class="input ta" placeholder="ivanov@firma.ru" />
        </label>
        <div><button class="btn btn-dark" @click="save">Сохранить</button></div>
      </div>
    </div>
    <p v-if="msg.ok" class="ok">{{ msg.ok }}</p>
    <p v-if="msg.err" class="error">{{ msg.err }}</p>
  </div>
</template>

<style scoped>
h1, h2, p { margin: 0; }
.lead { font-size: 17px; max-width: 760px; }
.lay { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; align-items: start; }
@media (max-width: 860px) { .lay { grid-template-columns: 1fr; } }
.ta { min-height: 160px; padding-top: 10px; resize: vertical; font: inherit; }
.sum { font-size: 22px; font-weight: 800; }
.small { font-size: 13px; }
</style>
