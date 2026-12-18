<script setup lang="ts">
interface Doc { kind: string; title: string; name?: string; url?: string }
interface Ret { id: string; order_number: number; brand: string; code: string; qty: number; reason_title: string; status: string; status_title: string; refund: number; admin_note: string | null; created_at: string; files: Doc[]; missing_docs: Doc[]; deadline_note: string | null }
const list = ref<Ret[]>([])
const error = ref('')
async function load() { list.value = await api<Ret[]>('/returns') }
onMounted(load)
defineExpose({ load })
const tone: Record<string, string> = { docs: 'badge-warn', new: 'badge-accent', approved: 'badge-warn', refunded: 'badge-good', rejected: 'badge-bad' }
async function upload(r: Ret, kind: string, e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]; if (!f) return
  error.value = ''
  const fd = new FormData(); fd.append('file', f)
  try { await api(`/returns/${r.id}/files`, { method: 'POST', body: fd, query: { kind } }); await load() } catch (er: any) { error.value = er.message }
}
</script>

<template>
  <div v-if="list.length" class="stack">
    <h2 class="sec-title">Возвраты</h2>
    <p v-if="error" class="error">{{ error }}</p>
    <div v-for="r in list" :key="r.id" class="ret">
      <div class="row">
        <div class="grow"><b>{{ r.brand }} {{ r.code }}</b> × {{ r.qty }} · заказ №{{ r.order_number }}
          <div class="muted small">{{ r.reason_title }} · {{ date(r.created_at) }}<template v-if="r.admin_note"> · {{ r.admin_note }}</template></div></div>
        <span class="num">{{ rub(r.refund) }}</span>
        <span class="badge" :class="tone[r.status]">{{ r.status_title }}</span>
      </div>
      <p v-if="r.deadline_note" class="note small">{{ r.deadline_note }}</p>
      <div v-if="r.missing_docs.length" class="stack docs">
        <label v-for="d in r.missing_docs" :key="d.kind" class="doc"><span class="grow">{{ d.title }}</span>
          <input type="file" accept="image/jpeg,image/png,application/pdf" @change="upload(r, d.kind, $event)" /></label>
      </div>
      <div v-if="r.files.length" class="muted small">Загружено: <template v-for="(f, n) in r.files" :key="n"><a :href="f.url" target="_blank" rel="noopener">{{ f.title }}</a><template v-if="n < r.files.length - 1">, </template></template></div>
    </div>
  </div>
</template>

<style scoped>
.ret { display: flex; flex-direction: column; gap: 8px; padding: 14px 0; border-bottom: 1px solid var(--line); }
.note { margin: 0; background: #fff1d6; padding: 8px 12px; border-radius: var(--r); }
.doc { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; font-size: 14px; }
.small { font-size: 14px; }
</style>
