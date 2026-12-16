<script setup lang="ts">
interface T { code: string; title: string; price: number }
interface G { id: string; code: string | null; tariff_title: string; price: number; status: string; recipient_name: string | null; recipient_email: string | null; created_at: string; redeemed_at: string | null }
const { user, ensureLoaded, refresh } = useAuth()
const route = useRoute()
const tariffs = ref<T[]>([])
const mine = ref<G[]>([])
const form = reactive({ tariff: '12m', recipient_name: '', recipient_email: '', message: '' })
const code = ref((route.query.code as string) || '')
const msg = reactive({ buy: '', buyErr: '', redeem: '', redeemErr: '' })
const busy = ref(false)
async function load() {
  tariffs.value = await api<T[]>('/gifts/tariffs')
  if (user.value) mine.value = await api<G[]>('/gifts/mine')
}
onMounted(async () => { await ensureLoaded(); await load() })
async function buy() {
  if (!user.value) return navigateTo(`/login?next=/gift`)
  msg.buyErr = ''
  busy.value = true
  try {
    const g = await api<G & { payment_url: string }>('/gifts', { method: 'POST', body: { tariff: form.tariff, recipient_name: form.recipient_name || null, recipient_email: form.recipient_email || null, message: form.message || null } })
    await payByUrl(g.payment_url, '/gift?paid=1')
    msg.buy = form.recipient_email ? `Готово! Код отправили на ${form.recipient_email} и он есть ниже.` : 'Готово! Код сертификата ниже: подарите его как удобно.'
    await load()
  } catch (e: any) { msg.buyErr = e.message } finally { busy.value = false }
}
async function redeem() {
  if (!user.value) return navigateTo(`/login?next=${encodeURIComponent(`/gift?code=${code.value}`)}`)
  msg.redeemErr = ''
  try {
    const r = await api<{ tariff: string }>('/gifts/redeem', { method: 'POST', body: { code: code.value } })
    msg.redeem = `Подписка «${r.tariff}» активирована. Оптовые цены открыты.`
    await refresh()
  } catch (e: any) { msg.redeemErr = e.message }
}
const statusTitle: Record<string, string> = { pending: 'Ждёт оплаты', paid: 'Не активирован', redeemed: 'Активирован' }
</script>

<template>
  <div class="container section stack">
    <h1>Подарить подписку</h1>
    <p class="lead">Подписка Sourex в подарок: оптовые цены на запчасти для любых машин получателя. Хороший подарок водителю на день рождения, Новый год или 23 февраля.</p>
    <div class="lay">
      <form class="card stack" @submit.prevent="buy">
        <h2>Купить сертификат</h2>
        <div class="opts">
          <label v-for="t in tariffs" :key="t.code" class="opt" :class="{ on: form.tariff === t.code }">
            <input v-model="form.tariff" type="radio" :value="t.code" />
            <b>{{ t.title }}</b><span>{{ rub(t.price) }}</span>
          </label>
        </div>
        <label class="field">Кому (имя)<input v-model="form.recipient_name" class="input" maxlength="120" placeholder="Папа" /></label>
        <label class="field">Почта получателя, если отправить сразу<input v-model="form.recipient_email" type="email" class="input" placeholder="можно оставить пустым" /></label>
        <label class="field">Пожелание<textarea v-model="form.message" class="input ta" maxlength="500" placeholder="С днём рождения! Пусть машина не ломается" /></label>
        <button class="btn" :disabled="busy">Оплатить {{ rub(tariffs.find((t) => t.code === form.tariff)?.price) }}</button>
        <p v-if="msg.buy" class="ok">{{ msg.buy }}</p>
        <p v-if="msg.buyErr" class="error">{{ msg.buyErr }}</p>
      </form>
      <form class="card stack" @submit.prevent="redeem">
        <h2>У меня есть код</h2>
        <p class="muted">Введите код с сертификата. Подписка добавится к текущей, если она уже есть.</p>
        <input v-model="code" class="input code" placeholder="XXXX-XXXX-XXXX" maxlength="20" required />
        <button class="btn btn-dark">Активировать</button>
        <p v-if="msg.redeem" class="ok">{{ msg.redeem }}</p>
        <p v-if="msg.redeemErr" class="error">{{ msg.redeemErr }}</p>
      </form>
    </div>
    <template v-if="mine.length">
      <h2>Мои сертификаты</h2>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>Сертификат</th><th>Кому</th><th>Код</th><th>Статус</th></tr></thead>
          <tbody>
            <tr v-for="g in mine" :key="g.id">
              <td>{{ g.tariff_title }} · {{ rub(g.price) }}<div class="muted small">{{ date(g.created_at) }}</div></td>
              <td>{{ g.recipient_name || '—' }}<div class="muted small">{{ g.recipient_email }}</div></td>
              <td><code>{{ g.code || '—' }}</code></td>
              <td>{{ statusTitle[g.status] || g.status }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>

<style scoped>
h1, h2, p { margin: 0; }
.lead { font-size: 17px; max-width: 760px; }
.lay { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 16px; align-items: start; }
@media (max-width: 860px) { .lay { grid-template-columns: 1fr; } }
.opts { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; }
.opt { border: 2px solid var(--line); border-radius: var(--r); padding: 10px 12px; display: flex; flex-direction: column; cursor: pointer; }
.opt input { display: none; }
.opt.on { border-color: var(--accent); background: var(--rec); }
.ta { min-height: 70px; padding-top: 10px; resize: vertical; font: inherit; }
.code { font-size: 20px; letter-spacing: 2px; text-transform: uppercase; }
.small { font-size: 13px; }
</style>
