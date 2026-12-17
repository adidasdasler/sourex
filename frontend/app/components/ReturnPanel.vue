<script setup lang="ts">
// Возврат по правилам поставщика, у которого был заказ: что можно вернуть, до какого числа, сколько удержат.
import type { Order } from '~/components/OrderView.vue'
interface Opt { item_id: string; available_qty: number; allowed: boolean; defect_only: boolean; deadline: string | null; defect_deadline: string | null; why: string | null; fee_percent: number; policy_text: string }
const props = defineProps<{ order: Order }>()
const emit = defineEmits<{ done: [] }>()
const opts = ref<Opt[]>([])
const form = reactive({ item_id: '', qty: 1, reason: 'not_fit', comment: '' })
const error = ref('')
const sent = ref(false)
async function load() { opts.value = await api<Opt[]>(`/orders/${props.order.id}/returns/options`) }
onMounted(load)
const itemOf = (id: string) => props.order.items.find((i) => i.id === id)
const cur = computed(() => opts.value.find((o) => o.item_id === form.item_id))
const canAny = computed(() => opts.value.some((o) => o.allowed || o.defect_only))
function start(o: Opt) {
  Object.assign(form, { item_id: o.item_id, qty: 1, reason: o.allowed ? 'not_fit' : 'defect', comment: '' })
  error.value = ''; sent.value = false
}
const refund = computed(() => {
  const i = itemOf(form.item_id); if (!i || !cur.value) return 0
  const sum = i.price * form.qty
  return form.reason === 'defect' ? sum : sum - Math.ceil((sum * cur.value.fee_percent) / 100)
})
async function submit() {
  error.value = ''
  try {
    await api('/returns', { method: 'POST', body: { order_id: props.order.id, ...form, comment: form.comment || null } })
    form.item_id = ''; sent.value = true; await load(); emit('done')
  } catch (e: any) { error.value = e.message }
}
</script>

<template>
  <details v-if="opts.length && canAny" class="rp">
    <summary class="small">Вернуть деталь</summary>
    <div class="stack body">
      <p v-if="opts[0]?.policy_text" class="muted small">{{ opts[0].policy_text }}</p>
      <div v-for="o in opts" :key="o.item_id" class="row line">
        <div class="grow">
          <b>{{ itemOf(o.item_id)?.brand }} {{ itemOf(o.item_id)?.code }}</b>
          <div class="muted small">
            <template v-if="o.allowed">Можно вернуть до {{ date(o.deadline!) }}<template v-if="o.fee_percent"> · удержание {{ o.fee_percent }}%</template></template>
            <template v-else-if="o.defect_only">{{ o.why }}. Брак принимаем до {{ date(o.defect_deadline!) }}</template>
            <template v-else>{{ o.why }}</template>
          </div>
        </div>
        <button v-if="o.allowed || o.defect_only" class="btn btn-ghost btn-sm" @click="start(o)">Оформить</button>
      </div>
      <form v-if="cur" class="stack card form" @submit.prevent="submit">
        <div class="row">
          <label class="grow">Причина
            <select v-model="form.reason" class="input">
              <option v-if="cur.allowed" value="not_fit">Не подошла</option>
              <option v-if="cur.allowed" value="changed_mind">Передумал</option>
              <option value="defect">Брак или неисправность</option>
            </select>
          </label>
          <label>Сколько
            <input v-model.number="form.qty" type="number" min="1" :max="cur.available_qty" class="input qty">
          </label>
        </div>
        <label>{{ form.reason === 'defect' ? 'Что не так с деталью' : 'Комментарий' }}
          <textarea v-model="form.comment" class="input" rows="2" :required="form.reason === 'defect'" />
        </label>
        <div class="row">
          <span class="grow">Вернём <b class="num">{{ rub(refund) }}</b><span v-if="form.reason !== 'defect' && cur.fee_percent" class="muted small"> с учётом удержания поставщика</span></span>
          <button class="btn btn-sm">Отправить заявку</button>
        </div>
        <p v-if="error" class="error">{{ error }}</p>
      </form>
      <p v-if="sent" class="ok small">Заявка отправлена. Ответим в уведомлениях и здесь, в заказе.</p>
    </div>
  </details>
</template>

<style scoped>
.rp summary { cursor: pointer; font-weight: 700; }
.body { margin-top: 10px; }
.line { padding: 8px 0; border-top: 1px solid var(--line); }
.form { background: var(--bg); }
.qty { width: 90px; }
.small { font-size: 14px; }
.ok { color: var(--good); font-weight: 600; }
label { display: flex; flex-direction: column; gap: 4px; font-size: 14px; font-weight: 600; }
</style>
