<script setup lang="ts">
// Возврат строго по правилам поставщика заказа: вид заявки, срок, фото и документы.
import type { Order } from '~/components/OrderView.vue'
interface Doc { kind: string; title: string }
interface Kind { kind: string; title: string; hint: string; allowed: boolean; deadline: string | null; why: string | null; docs: Doc[]; confirm: boolean; needs_car: boolean }
interface Opt { item_id: string; available_qty: number; sealed: boolean; kinds: Kind[]; policy_text: string }
const props = defineProps<{ order: Order }>()
const emit = defineEmits<{ done: [] }>()
const opts = ref<Opt[]>([])
const itemId = ref('')
const form = reactive({ kind: '', qty: 1, comment: '', confirmed: false, car: { make: '', model: '', vin: '', year: '', mileage: '' } })
const files = reactive<Record<string, File | null>>({})
const error = ref('')
const busy = ref(false)
const sent = ref('')
async function load() { opts.value = await api<Opt[]>(`/orders/${props.order.id}/returns/options`) }
onMounted(load)
const itemOf = (id: string) => props.order.items.find((i) => i.id === id)
const can = (o: Opt) => o.kinds.some((k) => k.allowed)
const cur = computed(() => opts.value.find((o) => o.item_id === itemId.value))
const kind = computed(() => cur.value?.kinds.find((k) => k.kind === form.kind))
function start(o: Opt) {
  itemId.value = o.item_id
  Object.assign(form, { kind: o.kinds.find((k) => k.allowed)?.kind || '', qty: 1, comment: '', confirmed: false })
  for (const k of Object.keys(files)) delete files[k]
  error.value = ''; sent.value = ''
}
function pick(k: string, e: Event) { files[k] = (e.target as HTMLInputElement).files?.[0] || null }
async function submit() {
  if (!kind.value) return
  error.value = ''; busy.value = true
  try {
    const body: any = { order_id: props.order.id, item_id: itemId.value, qty: form.qty, kind: form.kind, comment: form.comment || null, confirmed: form.confirmed }
    if (kind.value.needs_car) body.car = { ...form.car }
    let r = await api<{ id: string; status: string; missing_docs: Doc[] }>('/returns', { method: 'POST', body })
    for (const d of kind.value.docs) {
      const f = files[d.kind]; if (!f) continue
      const fd = new FormData(); fd.append('file', f)
      r = await api(`/returns/${r.id}/files`, { method: 'POST', body: fd, query: { kind: d.kind } })
    }
    sent.value = r.status === 'docs' ? `Заявка создана. Осталось загрузить: ${r.missing_docs.map((d) => d.title.toLowerCase()).join(', ')}.` : 'Заявка отправлена. Ответим в уведомлениях и здесь, в заказе.'
    itemId.value = ''; await load(); emit('done')
  } catch (e: any) { error.value = e.message } finally { busy.value = false }
}
</script>

<template>
  <details v-if="opts.some(can)" class="rp">
    <summary class="small">Вернуть деталь</summary>
    <div class="stack body">
      <p class="muted small">{{ opts[0]?.policy_text }}</p>
      <div v-for="o in opts" :key="o.item_id" class="row line">
        <div class="grow"><b>{{ itemOf(o.item_id)?.brand }} {{ itemOf(o.item_id)?.code }}</b>
          <div class="muted small">{{ itemOf(o.item_id)?.from_stock ? 'Из наличия' : 'Под заказ' }}<template v-if="o.kinds[0]?.deadline && o.kinds[0].allowed"> · без брака до {{ date(o.kinds[0].deadline) }}</template></div></div>
        <button v-if="can(o)" class="btn btn-ghost btn-sm" @click="start(o)">Оформить</button>
      </div>

      <form v-if="cur" class="stack card form" @submit.prevent="submit">
        <b>Что случилось</b>
        <div class="kinds">
          <label v-for="k in cur.kinds" :key="k.kind" class="kopt" :class="{ on: form.kind === k.kind, off: !k.allowed }">
            <input v-model="form.kind" type="radio" :value="k.kind" :disabled="!k.allowed" />
            <span><b>{{ k.title }}</b><span class="muted small">{{ k.allowed ? `${k.hint} Подать до ${date(k.deadline!)}` : k.why }}</span></span>
          </label>
        </div>
        <template v-if="kind">
          <div class="row">
            <label class="field">Сколько<input v-model.number="form.qty" type="number" min="1" :max="cur.available_qty" class="input qty" /></label>
            <label class="field grow">{{ form.kind === 'good' ? 'Комментарий' : 'Опишите, что не так' }}<input v-model="form.comment" class="input" maxlength="1000" :required="form.kind !== 'good'" /></label>
          </div>
          <fieldset v-if="kind.needs_car" class="car">
            <legend>Машина, на которую ставили деталь</legend>
            <input v-model="form.car.make" class="input" placeholder="Марка" required />
            <input v-model="form.car.model" class="input" placeholder="Модель" required />
            <input v-model="form.car.vin" class="input" placeholder="VIN" maxlength="17" required />
            <input v-model="form.car.year" class="input" placeholder="Год" inputmode="numeric" maxlength="4" required />
            <input v-model="form.car.mileage" class="input" placeholder="Пробег, км" inputmode="numeric" required />
          </fieldset>
          <div v-if="kind.docs.length" class="stack docs">
            <b>Фото и документы</b>
            <label v-for="d in kind.docs" :key="d.kind" class="doc"><span class="grow">{{ d.title }}</span>
              <input type="file" accept="image/jpeg,image/png,application/pdf" @change="pick(d.kind, $event)" /></label>
            <span class="muted small">JPEG, PNG или PDF до 10 МБ. Можно догрузить позже в разделе «Возвраты».</span>
          </div>
          <label v-if="kind.confirm" class="chk"><input v-model="form.confirmed" type="checkbox" />
            <span>Деталь не ставили, упаковка и все стикеры целы<template v-if="cur.sealed">, заводская пломба не нарушена</template></span></label>
          <div class="row">
            <span class="grow">Вернём <b class="num">{{ rub((itemOf(itemId)?.price || 0) * form.qty) }}</b> <span class="muted small">после того, как поставщик примет деталь</span></span>
            <button class="btn btn-sm" :disabled="busy || (kind.confirm && !form.confirmed)">{{ busy ? 'Отправляем…' : 'Отправить заявку' }}</button>
          </div>
        </template>
        <p v-if="error" class="error">{{ error }}</p>
      </form>
      <p v-if="sent" class="ok small">{{ sent }}</p>
    </div>
  </details>
</template>

<style scoped>
.rp summary { cursor: pointer; font-weight: 700; }
.body { margin-top: 10px; }
.line { padding: 8px 0; border-top: 1px solid var(--line); }
.form { background: var(--bg); }
.kinds { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 8px; }
.kopt { display: flex; gap: 10px; padding: 12px; border: 2px solid var(--line); border-radius: var(--r); background: var(--surface); cursor: pointer; transition: border-color var(--dur-fast) var(--ease-out); }
.kopt span { display: flex; flex-direction: column; gap: 2px; }
.kopt.on { border-color: var(--accent); }
.kopt.off { opacity: 0.6; cursor: default; }
.qty { width: 90px; }
.car { border: 0; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; }
.car legend { font-weight: 700; font-size: 14px; margin-bottom: 6px; }
.doc { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; padding: 8px 0; border-top: 1px solid var(--line); font-size: 14px; }
.chk { display: flex; gap: 8px; align-items: flex-start; font-size: 14px; }
.small { font-size: 14px; }
</style>
