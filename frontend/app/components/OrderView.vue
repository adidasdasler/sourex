<script setup lang="ts">
export interface OrderEvent { status: string; status_title: string; note: string | null; at: string }
export interface Order {
  id: string; number: number; status: string; status_title: string
  subtotal: number; service_fee: number; delivery_price: number; total: number; savings: number
  delivery_point: { city: string; address: string; method?: string; claim_id?: string }
  recipient_name: string; recipient_phone: string; comment: string | null
  created_at: string; paid_at: string | null
  items: { id?: string; brand: string; code: string; name: string; qty: number; price: number; returnable: boolean; from_stock?: boolean; eta_date?: string | null }[]
  events: OrderEvent[]
  payment_url?: string | null
  handover_ready?: boolean
  // только в админке
  user_email?: string; review_reasons?: string[]; supplier_order_id?: string | null; purchase_total?: number
}

defineProps<{ order: Order; admin?: boolean }>()

const tone: Record<string, string> = {
  awaiting_payment: 'badge-accent', review: 'badge-accent', supplier_error: 'badge-accent',
  refund_pending: 'badge-accent', completed: 'badge-good', ready: 'badge-good',
}
const dt = (s: string) => new Date(s).toLocaleString('ru-RU', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
</script>

<template>
  <div class="card stack ov">
    <div class="row">
      <h3 class="grow">Заказ №{{ order.number }}</h3>
      <span class="badge" :class="tone[order.status]">{{ order.status_title }}</span>
    </div>
    <div class="muted small">
      {{ dt(order.created_at) }} · {{ order.delivery_point.method === 'courier' ? 'Курьер: ' + order.delivery_point.address : order.delivery_point.city + ', ' + order.delivery_point.address }} ·
      {{ order.recipient_name }}, {{ order.recipient_phone }}
      <template v-if="admin"> · {{ order.user_email }}</template>
    </div>

    <div v-if="admin && order.review_reasons?.length" class="reasons">
      <b>Почему на проверке:</b>
      <ul><li v-for="r in order.review_reasons" :key="r">{{ r }}</li></ul>
    </div>

    <div class="table-wrap">
      <table class="table">
        <tbody>
          <tr v-for="(i, n) in order.items" :key="n">
            <td><b>{{ i.brand }} {{ i.code }}</b><div class="muted small">{{ i.name }}<span v-if="!i.returnable"> · без возврата</span><span v-if="i.eta_date && !['ready', 'completed', 'canceled', 'refund_pending', 'refunded'].includes(order.status)" class="eta"> · привезём до {{ shortDate(i.eta_date) }}</span></div></td>
            <td class="num">{{ i.qty }} × {{ rub(i.price) }}</td>
            <td class="num"><b>{{ rub(i.qty * i.price) }}</b></td>
          </tr>
          <tr class="sub"><td>Детали <span class="muted small">· оплата поставщику по агентскому договору</span></td><td></td><td class="num">{{ rub(order.subtotal) }}</td></tr>
          <tr class="sub"><td>Агентское вознаграждение</td><td></td><td class="num">{{ order.service_fee ? rub(order.service_fee) : 'входит в подписку' }}</td></tr>
          <tr><td>Доставка</td><td></td><td class="num">{{ rub(order.delivery_price) }}</td></tr>
          <tr><td><b>Итого</b></td><td></td><td class="num"><b>{{ rub(order.total) }}</b></td></tr>
          <tr v-if="order.savings && !admin"><td class="saved">Сэкономлено с подпиской</td><td></td><td class="num saved">{{ rub(order.savings) }}</td></tr>
          <tr v-if="admin"><td class="muted">Закупка у поставщика{{ order.supplier_order_id ? ` (№${order.supplier_order_id})` : '' }}</td><td></td><td class="num muted">{{ rub(order.purchase_total) }}</td></tr>
        </tbody>
      </table>
    </div>

    <details>
      <summary class="small">История</summary>
      <ol class="hist">
        <li v-for="(e, n) in order.events" :key="n"><b>{{ e.status_title }}</b> · {{ dt(e.at) }}<span v-if="e.note" class="muted"> · {{ e.note }}</span></li>
      </ol>
    </details>

    <div class="row"><slot /></div>
    <slot name="after" />
  </div>
</template>

<style scoped>
.small { font-size: 14px; }
.eta { color: var(--good); font-weight: 600; }
.saved { color: var(--good); font-weight: 700; }
.reasons { background: var(--rec); border-radius: var(--r); padding: 10px 14px; }
.reasons ul { margin: 4px 0 0; padding-left: 20px; }
.sub td { color: var(--muted); }
.hist { margin: 6px 0 0; padding-left: 20px; font-size: 14px; }
summary { cursor: pointer; font-weight: 700; }
</style>
