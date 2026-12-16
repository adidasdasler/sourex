<script setup lang="ts">
interface S { saved: number; subscription_spent: number; net: number; orders: number; retail_markup_percent: number }
const s = ref<S | null>(null)
onMounted(async () => { s.value = await api<S>('/savings').catch(() => null) })
</script>

<template>
  <div v-if="s" class="card sv stack">
    <span class="muted">Сэкономлено с подпиской</span>
    <b class="big">{{ rub(s.saved) }}</b>
    <template v-if="s.orders">
      <div>за {{ s.orders }} {{ s.orders === 1 ? 'заказ' : s.orders < 5 ? 'заказа' : 'заказов' }}. Подписка стоила {{ rub(s.subscription_spent) }}.</div>
      <div v-if="s.net >= 0" class="good">Подписка уже окупилась, вы в плюсе на {{ rub(s.net) }}.</div>
      <div v-else>До окупаемости осталось {{ rub(-s.net) }}.</div>
    </template>
    <div v-else>Сделайте первый заказ, и здесь появится ваша экономия.</div>
    <div class="muted small">Сравниваем с обычной розницей: оптовая цена плюс около {{ s.retail_markup_percent }}%.</div>
  </div>
</template>

<style scoped>
.sv { gap: 6px; background: var(--brand); color: var(--brand-ink); border-color: var(--brand); }
.sv .muted { color: rgba(255, 255, 255, 0.7); }
.big { font-size: 36px; line-height: 1.1; }
.good { color: #8fe0ad; font-weight: 700; }
.small { font-size: 13px; }
</style>
