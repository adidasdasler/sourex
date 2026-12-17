<script setup lang="ts">
interface Ret { id: string; order_number: number; brand: string; code: string; qty: number; reason_title: string; status: string; status_title: string; refund: number; admin_note: string | null; created_at: string }
const list = ref<Ret[]>([])
async function load() { list.value = await api<Ret[]>('/returns') }
onMounted(load)
defineExpose({ load })
const tone: Record<string, string> = { new: 'badge-accent', approved: 'badge-warn', refunded: 'badge-good' }
</script>

<template>
  <div v-if="list.length" class="card stack">
    <h3>Возвраты</h3>
    <div v-for="r in list" :key="r.id" class="row line">
      <div class="grow">
        <b>{{ r.brand }} {{ r.code }}</b> × {{ r.qty }} · заказ №{{ r.order_number }}
        <div class="muted small">{{ r.reason_title }} · {{ date(r.created_at) }}<template v-if="r.admin_note"> · {{ r.admin_note }}</template></div>
      </div>
      <span class="num">{{ rub(r.refund) }}</span>
      <span class="badge" :class="tone[r.status]">{{ r.status_title }}</span>
    </div>
  </div>
</template>

<style scoped>
.line { padding: 8px 0; border-top: 1px solid var(--line); }
.small { font-size: 14px; }
</style>
