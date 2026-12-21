<script setup lang="ts">
// Сотрудник сканирует QR клиента телефоном и подтверждает выдачу в один шаг.
definePageMeta({ middleware: 'auth' })
const route = useRoute()
const { user } = useAuth()
const state = ref<'idle' | 'busy' | 'done'>('idle')
const error = ref('')
const number = ref<number | null>(null)
async function confirm() {
  state.value = 'busy'; error.value = ''
  try {
    const o = await api<{ number: number }>(`/admin/orders/${route.query.o}/handover`, { method: 'POST', body: { code: route.query.c } })
    number.value = o.number; state.value = 'done'
  } catch (e: any) { error.value = e.message; state.value = 'idle' }
}
</script>

<template>
  <div class="container section stack">
    <PageHead kicker="Выдача заказа" title="Подтвердить получение" lead="Клиент проверил детали и показал код. После подтверждения заказ станет «Выполнен», клиенту уйдёт чек." />
    <div v-if="!user?.is_admin" class="empty"><b>Нужен вход сотрудника</b><p>Подтверждать выдачу может только администратор.</p></div>
    <div v-else-if="state === 'done'" class="card stack"><b class="ok">Заказ №{{ number }} выполнен</b><NuxtLink to="/admin" class="btn btn-ghost">В админку</NuxtLink></div>
    <div v-else class="card stack box">
      <p class="muted">Код клиента: <b class="num">{{ route.query.c }}</b></p>
      <button class="btn" :disabled="state === 'busy'" @click="confirm">Выдан, подтвердить</button>
      <p v-if="error" class="error">{{ error }}</p>
    </div>
  </div>
</template>

<style scoped>
.box { max-width: 440px; }
</style>
