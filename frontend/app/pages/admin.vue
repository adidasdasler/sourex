<script setup lang="ts">
definePageMeta({ middleware: 'admin' })

import type { Order } from '~/components/OrderView.vue'
interface Stats { orders_need_attention: number; users: number; active_subscribers: number; revenue_month: number; orders_turnover_month: number; supplier: string; supplier_requests_today: number }
interface AUser { id: string; email: string; name: string | null; phone: string | null; is_admin: boolean; is_blocked: boolean; created_at: string; active_until: string | null }
interface Payment { id: string; user_id: string; tariff_code: string | null; amount: number; status: string; provider: string; created_at: string; paid_at: string | null }
interface Tariff { code: string; title: string; price: number; badge: string | null }

const { user: me } = useAuth()
const tab = ref((useRoute().query.tab as string) || 'orders')
const orders = ref<Order[]>([])
const orderFilter = ref('review,supplier_error,refund_pending')
const nextStatus: Record<string, [string, string][]> = {
  ordered: [['in_transit', 'В пути'], ['canceled', 'Отменить']],
  in_transit: [['ready', 'Пришёл в ПВЗ']],
  refund_pending: [['canceled', 'Деньги вернули']],
}
const codes = reactive<Record<string, string>>({})
async function loadOrders() { orders.value = await api<Order[]>('/admin/orders', { query: orderFilter.value ? { status: orderFilter.value } : {} }) }
async function orderAct(o: Order, path: string, body?: unknown) {
  error.value = ''
  try { await api(`/admin/orders/${o.id}/${path}`, { method: 'POST', body }); await Promise.all([loadOrders(), loadStats()]) } catch (e: any) { error.value = e.message }
}
function rejectOrder(o: Order) {
  const reason = window.prompt('Причина отказа (увидит клиент)')
  if (reason) orderAct(o, 'reject', { reason })
}
const stats = ref<Stats | null>(null)
const users = ref<AUser[]>([])
const payments = ref<Payment[]>([])
const tariffs = ref<Tariff[]>([])
const q = ref('')
const grantTariff = ref('1m')
const error = ref('')

async function loadStats() { stats.value = await api<Stats>('/admin/stats') }
async function loadUsers() { users.value = await api<AUser[]>('/admin/users', { query: q.value ? { q: q.value } : {} }) }
async function loadPayments() { payments.value = await api<Payment[]>('/admin/payments') }
async function loadTariffs() { tariffs.value = await api<Tariff[]>('/tariffs') }

onMounted(() => Promise.all([loadStats(), loadUsers(), loadTariffs(), loadOrders()]))
watch(tab, (t) => { if (t === 'payments') loadPayments() })

async function act(fn: () => Promise<unknown>) {
  error.value = ''
  try { await fn(); await Promise.all([loadUsers(), loadStats()]) } catch (e: any) { error.value = e.message }
}
const grant = (u: AUser) => act(() => api(`/admin/users/${u.id}/grant`, { method: 'POST', body: { tariff: grantTariff.value } }))
const toggleBlock = (u: AUser) => act(() => api(`/admin/users/${u.id}`, { method: 'PATCH', body: { is_blocked: !u.is_blocked } }))

async function saveTariff(t: Tariff) {
  error.value = ''
  try { await api(`/admin/tariffs/${t.code}`, { method: 'PATCH', body: { price: Number(t.price), badge: t.badge || null } }) }
  catch (e: any) { error.value = e.message }
}
const statusLabel: Record<string, string> = { pending: 'Ожидает', succeeded: 'Оплачен', canceled: 'Отменён' }
</script>

<template>
  <div class="container section stack">
    <PageHead kicker="Управление" title="Админка">
      <template #aside><a class="btn btn-ghost btn-sm" href="/api/admin/reports/orders?fmt=xlsx">Отчёт по заказам для бухгалтерии</a></template>
      <template #tabs>
        <button v-for="[id, label] in [['orders', 'Заказы'], ['users', 'Пользователи'], ['analytics', 'Аналитика'], ['selection', 'Подбор'], ['partners', 'Партнёры'], ['growth', 'Блогеры и закупки'], ['returns', 'Возвраты'], ['accounting', 'Учёт'], ['payments', 'Платежи'], ['tariffs', 'Тарифы']]" :key="id" class="tab" :class="{ active: tab === id }" @click="tab = id!">{{ label }}</button>
      </template>
    </PageHead>
    <div v-if="stats" class="stats">
      <div :class="{ hot: stats.orders_need_attention }"><span class="st-l">Заказы ждут решения</span><span class="st-v">{{ stats.orders_need_attention }}</span></div>
      <div><span class="st-l">Пользователей</span><span class="st-v">{{ stats.users }}</span></div>
      <div><span class="st-l">Активных подписок</span><span class="st-v">{{ stats.active_subscribers }}</span></div>
      <div><span class="st-l">Подписки за месяц</span><span class="st-v">{{ rub(stats.revenue_month) }}</span><span class="st-s">оборот заказов {{ rub(stats.orders_turnover_month) }}</span></div>
      <div><span class="st-l">Запросов к поставщику сегодня</span><span class="st-v">{{ stats.supplier_requests_today }}</span><span class="st-s">{{ stats.supplier.split('+').every((s) => s.startsWith('mock')) ? 'тестовые данные' : stats.supplier }}</span></div>
    </div>
    <p v-if="error" class="error">{{ error }}</p>

    <AnalyticsTab v-if="tab === 'analytics'" />
    <AdminSelection v-else-if="tab === 'selection'" />
    <AdminPartners v-else-if="tab === 'partners'" />
    <AdminGrowth v-else-if="tab === 'growth'" />
    <AdminReturns v-else-if="tab === 'returns'" />
    <AdminAccounting v-else-if="tab === 'accounting'" />
    <template v-else-if="tab === 'orders'">
      <div class="row">
        <select v-model="orderFilter" class="input sel" @change="loadOrders">
          <option value="review,supplier_error,refund_pending">Ждут решения</option>
          <option value="ordered,in_transit,ready">В работе</option>
          <option value="awaiting_payment">Ждут оплаты</option>
          <option value="">Все</option>
        </select>
      </div>
      <p v-if="!orders.length" class="muted">Заказов нет.</p>
      <OrderView v-for="o in orders" :key="o.id" :order="o" admin>
        <template v-if="['review', 'supplier_error'].includes(o.status)">
          <button class="btn btn-sm" @click="orderAct(o, 'approve')">{{ o.status === 'review' ? 'Одобрить и заказать' : 'Повторить заказ' }}</button>
          <button class="btn btn-ghost btn-sm" @click="rejectOrder(o)">Отклонить</button>
        </template>
        <button v-if="(o as any).delivery_point?.method === 'courier' && !(o as any).delivery_point?.claim_id && ['ordered', 'in_transit', 'ready'].includes(o.status)" class="btn btn-sm" @click="orderAct(o, 'courier')">Вызвать курьера</button>
        <button v-for="[st, label] in nextStatus[o.status] || []" :key="st" class="btn btn-dark btn-sm" @click="orderAct(o, 'status', { status: st })">{{ label }}</button>
        <form v-if="['in_transit', 'ready'].includes(o.status)" class="row" @submit.prevent="orderAct(o, 'handover', { code: codes[o.id] })">
          <input v-model="codes[o.id]" class="input code" inputmode="numeric" maxlength="6" placeholder="Код клиента" aria-label="Код получения" />
          <button class="btn btn-sm">Выдан по коду</button>
        </form>
      </OrderView>
    </template>

    <template v-else-if="tab === 'users'">
      <form class="row" @submit.prevent="loadUsers">
        <input v-model="q" class="input grow" placeholder="Почта, телефон или имя" />
        <button class="btn btn-dark">Найти</button>
        <label class="row small">Выдавать тариф
          <select v-model="grantTariff" class="input sel">
            <option v-for="t in tariffs" :key="t.code" :value="t.code">{{ t.title }}</option>
          </select>
        </label>
      </form>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>Почта</th><th>Имя / телефон</th><th>Подписка до</th><th>Статус</th><th></th></tr></thead>
          <tbody>
            <tr v-for="u in users" :key="u.id">
              <td><b>{{ u.email }}</b> <span v-if="u.is_admin" class="badge">админ</span></td>
              <td>{{ u.name }}<div class="muted">{{ u.phone }}</div></td>
              <td>{{ u.active_until ? date(u.active_until) : '—' }}</td>
              <td><span v-if="u.is_blocked" class="badge badge-accent">Заблокирован</span><span v-else class="badge badge-good">Активен</span></td>
              <td class="num">
                <div class="row actions">
                  <button class="btn btn-ghost btn-sm" @click="grant(u)">Выдать подписку</button>
                  <button v-if="u.id !== me?.id" class="btn btn-ghost btn-sm" @click="toggleBlock(u)">{{ u.is_blocked ? 'Разблокировать' : 'Заблокировать' }}</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <div v-else-if="tab === 'payments'" class="table-wrap">
      <table class="table">
        <thead><tr><th>Создан</th><th>Тариф</th><th class="num">Сумма</th><th>Статус</th><th>Провайдер</th></tr></thead>
        <tbody>
          <tr v-for="p in payments" :key="p.id">
            <td>{{ new Date(p.created_at).toLocaleString('ru-RU') }}</td>
            <td>{{ p.tariff_code }}</td>
            <td class="num">{{ rub(p.amount) }}</td>
            <td>{{ statusLabel[p.status] || p.status }}</td>
            <td>{{ p.provider === 'fake' ? 'тестовый' : p.provider }}</td>
          </tr>
          <tr v-if="!payments.length"><td colspan="5" class="muted">Платежей пока нет</td></tr>
        </tbody>
      </table>
    </div>

    <div v-else class="table-wrap">
      <table class="table">
        <thead><tr><th>Тариф</th><th>Цена, ₽</th><th>Метка</th><th></th></tr></thead>
        <tbody>
          <tr v-for="t in tariffs" :key="t.code">
            <td><b>{{ t.title }}</b></td>
            <td><input v-model="t.price" class="input sel" type="number" min="1" /></td>
            <td><input v-model="t.badge" class="input" /></td>
            <td class="num"><button class="btn btn-dark btn-sm" @click="saveTariff(t)">Сохранить</button></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
.kpi { display: flex; flex-direction: column; }
.kpi b { font-size: 28px; }
.kpi.hot { border-color: var(--accent); background: var(--rec); }
.small { font-size: 14px; }
.sel { width: auto; min-width: 140px; }
.actions { justify-content: flex-end; flex-wrap: nowrap; }
p { margin: 0; }
.code { width: 150px; height: 36px; }
</style>
