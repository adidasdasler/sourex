<script setup lang="ts">
interface Req { id: string; number: number; car: string; description: string; phone: string | null; status: string; status_title: string; price: number; created_at: string; user_email: string | null }
const list = ref<Req[]>([])
const open = ref<string | null>(null)
const parts = ref('')
const comment = ref('')
const error = ref('')
async function load() { list.value = await api<Req[]>('/admin/selection') }
onMounted(load)
function parse() {
  // строки вида «KNECHT OC90 2» или «KNECHT OC 90 x2»
  return parts.value.split('\n').map((l) => l.trim()).filter(Boolean).map((l) => {
    const m = l.match(/^(\S+)\s+(.+?)(?:\s+[x×]?(\d{1,2}))?$/i)
    return m ? { brand: m[1], code: m[2]!.replace(/\s+/g, ''), qty: Number(m[3] || 1) } : null
  })
}
async function act(r: Req, path: string, body?: unknown) {
  error.value = ''
  try { await api(`/admin/selection/${r.id}/${path}`, { method: 'POST', body }); open.value = null; await load() } catch (e: any) { error.value = e.message }
}
function done(r: Req) {
  const items = parse()
  if (!items.length || items.some((i) => !i)) { error.value = 'Каждая строка: бренд, артикул и, если нужно, количество'; return }
  act(r, 'done', { items, comment: comment.value || null })
}
function cancel(r: Req) {
  const reason = window.prompt('Почему отменяем (увидит клиент)')
  if (reason) act(r, 'cancel', { reason })
}
</script>

<template>
  <div class="stack">
    <p class="muted">Заявки на подбор. Возьмите в работу, найдите детали по VIN в каталогах и перечислите артикулы: клиенту уйдёт смета с лучшими предложениями.</p>
    <p v-if="error" class="error">{{ error }}</p>
    <div v-if="!list.length" class="card muted">Новых заявок нет.</div>
    <div v-for="r in list" :key="r.id" class="card stack">
      <div class="row">
        <b class="grow">№{{ r.number }} · {{ r.car }}</b>
        <span class="badge" :class="r.status === 'new' ? 'badge-accent' : 'badge-warn'">{{ r.status_title }}</span>
      </div>
      <p>{{ r.description }}</p>
      <div class="muted small">{{ r.user_email }}<template v-if="r.phone"> · {{ r.phone }}</template> · {{ r.price ? `оплачено ${rub(r.price)}` : 'бесплатно по тарифу' }}</div>
      <div v-if="open === r.id" class="stack">
        <label class="field">Детали, по одной в строке: бренд, артикул, количество
          <textarea v-model="parts" class="input ta" placeholder="KNECHT OC90 1&#10;MANN-FILTER C25114 1&#10;NGK BKR6E 4" />
        </label>
        <label class="field">Комментарий для клиента<input v-model="comment" class="input" maxlength="2000" placeholder="Что проверили, на что обратить внимание" /></label>
        <div class="row"><button class="btn" @click="done(r)">Отправить смету</button><button class="btn btn-ghost" @click="open = null">Отмена</button></div>
      </div>
      <div v-else class="row">
        <button v-if="r.status === 'new'" class="btn btn-dark btn-sm" @click="act(r, 'take')">Взять в работу</button>
        <button class="btn btn-sm" @click="open = r.id; parts = ''; comment = ''">Собрать смету</button>
        <button class="btn btn-ghost btn-sm" @click="cancel(r)">Отменить</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
p { margin: 0; }
.small { font-size: 13px; }
.ta { min-height: 110px; padding-top: 10px; font-family: ui-monospace, monospace; }
</style>
