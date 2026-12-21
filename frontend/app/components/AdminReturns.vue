<script setup lang="ts">
interface Ret { id: string; order_number: number; brand: string; code: string; name: string; supplier: string; qty: number; reason_title: string; comment: string | null; car: Record<string, string> | null; files: { title: string; url: string }[]; missing_docs: { title: string }[]; status: string; status_title: string; amount: number; fee: number; refund: number; admin_note: string | null; created_at: string; email: string | null }
const status = ref('new')
const list = ref<Ret[]>([])
const error = ref('')
async function load() { list.value = await api<Ret[]>('/admin/returns' + (status.value ? `?status=${status.value}` : '')) }
watch(status, load, { immediate: true })
async function set(r: Ret, s: string) {
  let note: string | null = null
  if (s === 'rejected') { note = window.prompt('Почему отказываем (увидит клиент)'); if (!note) return }
  error.value = ''
  try { await api(`/admin/returns/${r.id}`, { method: 'POST', body: { status: s, note } }); await load() } catch (e: any) { error.value = e.message }
}
</script>

<template>
  <div class="stack">
    <div class="row">
      <p class="muted grow">Право на возврат и сроки уже проверены по правилам поставщика заказа. Подайте заявку поставщику, одобрите клиенту, а когда поставщик принял деталь, отметьте, что деньги вернули.</p>
      <a class="btn btn-ghost btn-sm" href="/api/admin/reports/orders?fmt=xlsx">Отчёт по заказам, Excel</a>
      <a class="btn btn-ghost btn-sm" href="/api/admin/reports/orders?fmt=csv">CSV для 1С</a>
    </div>
    <select v-model="status" class="input sel">
      <option value="new">Новые</option><option value="docs">Ждут документы</option><option value="approved">Одобренные</option><option value="refunded">Возвращены</option><option value="rejected">Отклонённые</option><option value="">Все</option>
    </select>
    <p v-if="error" class="error">{{ error }}</p>
    <div v-if="!list.length" class="card muted">Заявок нет.</div>
    <div v-for="r in list" :key="r.id" class="card stack">
      <div class="row">
        <b class="grow">{{ r.brand }} {{ r.code }} × {{ r.qty }} · заказ №{{ r.order_number }}</b>
        <span class="badge" :class="r.status === 'new' ? 'badge-accent' : ''">{{ r.status_title }}</span>
      </div>
      <div class="muted small">{{ r.name }} · поставщик {{ r.supplier }} · {{ r.email }} · {{ date(r.created_at) }}</div>
      <div><b>{{ r.reason_title }}</b><span v-if="r.comment">: {{ r.comment }}</span></div>
      <div v-if="r.car" class="small">Машина: {{ r.car.make }} {{ r.car.model }}, {{ r.car.year }}, VIN {{ r.car.vin }}, пробег {{ r.car.mileage }} км</div>
      <div v-if="r.files.length" class="small">Документы: <template v-for="(f, n) in r.files" :key="n"><a :href="f.url" target="_blank" rel="noopener">{{ f.title }}</a><template v-if="n < r.files.length - 1"> · </template></template></div>
      <div v-if="r.missing_docs.length" class="small warn">Не хватает: {{ r.missing_docs.map((d) => d.title).join(', ') }}</div>
      <div class="small">Сумма {{ rub(r.amount) }}<template v-if="r.fee"> − удержание {{ rub(r.fee) }}</template> = к возврату <b>{{ rub(r.refund) }}</b></div>
      <div class="row">
        <button v-if="r.status === 'new'" class="btn btn-sm" @click="set(r, 'approved')">Одобрить</button>
        <button v-if="r.status === 'approved'" class="btn btn-sm" @click="set(r, 'refunded')">Деньги вернули</button>
        <button v-if="['docs', 'new', 'approved'].includes(r.status)" class="btn btn-ghost btn-sm" @click="set(r, 'rejected')">Отклонить</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sel { max-width: 220px; }
.small { font-size: 14px; }
.warn { color: #8a5a00; }
</style>
