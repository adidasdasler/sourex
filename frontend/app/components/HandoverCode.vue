<script setup lang="ts">
// Код получения: клиент называет его или показывает QR при выдаче, заказ становится «Выполнен».
const props = defineProps<{ orderId: string }>()
const open = ref(false)
const data = ref<{ code: string; qr_svg: string } | null>(null)
async function toggle() {
  open.value = !open.value
  if (open.value && !data.value) data.value = await api(`/orders/${props.orderId}/handover`)
}
</script>

<template>
  <button class="btn btn-sm" @click="toggle">{{ open ? 'Скрыть код' : 'Код получения' }}</button>
  <div v-if="open && data" class="hc rise">
    <!-- QR рисует наш сервер из кода заказа -->
    <div class="qr" v-html="data.qr_svg" />
    <div class="stack">
      <span class="muted small">Назовите код или покажите QR, когда проверите детали</span>
      <span class="code num">{{ data.code.slice(0, 3) }} {{ data.code.slice(3) }}</span>
      <span class="muted small">После подтверждения заказ станет «Выполнен», и придёт чек.</span>
    </div>
  </div>
</template>

<style scoped>
.hc { flex-basis: 100%; display: flex; gap: 20px; align-items: center; flex-wrap: wrap; padding: 16px; border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--bg); }
.qr :deep(svg) { display: block; }
.code { font-size: 40px; font-weight: 800; letter-spacing: 0.08em; }
.small { font-size: 14px; }
</style>
