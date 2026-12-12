<script setup lang="ts">
import type { Tariff } from '~/components/TariffGrid.vue'

const { user, sub, refresh } = useAuth()
const tariffs = ref<Tariff[]>([])
const busy = ref<string | null>(null)
const error = ref('')
const paid = ref(false)

onMounted(async () => {
  tariffs.value = await api<Tariff[]>('/tariffs').catch(() => [])
})

async function buy(code: string) {
  if (!user.value) return navigateTo('/login?next=/tariffs')
  error.value = ''
  busy.value = code
  try {
    const r = await api<{ confirmation_url: string }>('/subscriptions/checkout', { method: 'POST', body: { tariff: code } })
    if (r.confirmation_url.startsWith('/api/payments/fake/')) {
      // тестовая оплата в режиме разработки
      await api(r.confirmation_url.replace(/^\/api/, ''), { method: 'POST' })
      await refresh()
      paid.value = true
    } else {
      window.location.href = r.confirmation_url
    }
  } catch (e: any) {
    error.value = e.message
  } finally {
    busy.value = null
  }
}
</script>

<template>
  <div class="container section stack">
    <h1>Тарифы</h1>
    <p class="muted">Подписка открывает оптовые цены во всём каталоге. Новая подписка продлевает текущую, дни не сгорают.</p>
    <div v-if="sub?.active" class="card ok-card">
      Подписка активна до <b>{{ date(sub.active_until) }}</b>.
      <span v-if="paid"> Оплата прошла, спасибо!</span>
    </div>
    <TariffGrid :tariffs="tariffs" selectable :busy="busy" @buy="buy" />
    <p v-if="error" class="error">{{ error }}</p>
  </div>
</template>

<style scoped>
.ok-card { background: #e3f1e8; border-color: #bfdcc9; }
</style>
