<script setup lang="ts">
definePageMeta({ middleware: 'auth' })

const { user, sub, refresh } = useAuth()
const route = useRoute()
const tab = ref((route.query.tab as string) || 'orders')
watch(tab, (t) => navigateTo({ query: { tab: t } }, { replace: true }))

import type { Order } from '~/components/OrderView.vue'
const orders = ref<Order[]>([])
const orderError = ref('')
const myReturns = ref<{ load: () => void } | null>(null)
async function loadOrders() { orders.value = await api<Order[]>('/orders') }
watch(tab, (t) => t === 'orders' && loadOrders(), { immediate: true })
async function cancelOrder(o: Order) {
  if (!window.confirm(`Отменить заказ №${o.number}?`)) return
  orderError.value = ''
  try { await api(`/orders/${o.id}/cancel`, { method: 'POST' }); await loadOrders() } catch (e: any) { orderError.value = e.message }
}
const { addMany } = useCart()
async function reorder(o: Order) {
  orderError.value = ''
  try {
    await addMany(`/orders/${o.id}/reorder`)
    await navigateTo('/cart')
  } catch (e: any) { orderError.value = e.message }
}
async function pay(o: Order) {
  await payByUrl(o.payment_url!, '/cabinet?tab=orders')
  await loadOrders()
}

const profile = reactive({ name: user.value?.name || '', phone: user.value?.phone || '' })
const saved = ref(false)
const error = ref('')

async function save() {
  error.value = ''
  saved.value = false
  try {
    await api('/me', { method: 'PATCH', body: { name: profile.name || null, phone: profile.phone || null } })
    await refresh()
    saved.value = true
  } catch (e: any) {
    error.value = e.message
  }
}
</script>

<template>
  <div class="container section stack">
    <PageHead :kicker="user?.email" title="Кабинет" :lead="sub?.active ? `Оптовые цены открыты до ${date(sub.active_until)}` : 'Подписки нет: цены видны после оформления.'">
      <template #tabs>
        <button v-for="[id, label] in [['orders', 'Заказы'], ['subscription', 'Подписка'], ['garage', 'Гараж'], ['lists', 'На потом'], ['watches', 'Слежу за ценой'], ['reviews', 'Отзывы'], ['profile', 'Профиль']]" :key="id" class="tab" :class="{ active: tab === id }" @click="tab = id!">{{ label }}</button>
      </template>
    </PageHead>
    <TipsCard v-if="tab === 'orders' || tab === 'garage'" />

    <div v-if="tab === 'orders'" class="stack">
      <p v-if="orderError" class="error">{{ orderError }}</p>
      <div v-if="!orders.length" class="empty">
        <b>Заказов пока нет</b>
        <p>Первый заказ проверим вручную, дальше всё идёт автоматически. Статусы и экономию увидите здесь.</p>
        <NuxtLink to="/search" class="btn">Найти запчасти</NuxtLink>
      </div>
      <OrderView v-for="o in orders" :key="o.id" :order="o">
        <button v-if="o.payment_url" class="btn btn-sm" @click="pay(o)">Оплатить {{ rub(o.total) }}</button>
        <HandoverCode v-if="o.handover_ready" :order-id="o.id" />
        <button v-if="['awaiting_payment', 'review'].includes(o.status)" class="btn btn-ghost btn-sm" @click="cancelOrder(o)">Отменить</button>
        <button v-if="!['awaiting_payment', 'review'].includes(o.status)" class="btn btn-ghost btn-sm" @click="reorder(o)">Заказать снова</button>
        <NuxtLink v-if="['in_transit', 'ready', 'completed'].includes(o.status)" :to="{ path: '/services', query: { kind: 'service', order: o.id } }" class="btn btn-ghost btn-sm">Записаться на установку</NuxtLink>
        <template #after><ReturnPanel v-if="o.status === 'completed'" :order="o" @done="myReturns?.load()" /></template>
      </OrderView>
      <MyReturns ref="myReturns" />
    </div>

    <div v-else-if="tab === 'subscription'" class="subgrid">
      <SavingsCard />
      <SubscriptionPanel />
      <PointsCard />
      <div class="card stack more">
        <NuxtLink to="/gift">Подарить подписку</NuxtLink>
        <NuxtLink to="/gift">Активировать подарочный код</NuxtLink>
        <NuxtLink to="/corporate">Подписка для компании</NuxtLink>
        <NuxtLink to="/partner">Партнёрская программа</NuxtLink>
      </div>
    </div>

    <GarageTab v-else-if="tab === 'garage'" />
    <WatchesTab v-else-if="tab === 'watches'" />
    <ListsTab v-else-if="tab === 'lists'" />
    <ReviewsTab v-else-if="tab === 'reviews'" />

<div v-else class="stack">
      <form class="card stack profile" @submit.prevent="save">
      <label class="field">Почта<input class="input" :value="user?.email" disabled /></label>
      <label class="field">Имя<input v-model="profile.name" class="input" maxlength="120" /></label>
      <label class="field">Телефон<input v-model="profile.phone" class="input" placeholder="+79991234567" /></label>
      <div><button class="btn">Сохранить</button></div>
      <p v-if="saved" class="ok">Сохранено</p>
      <p v-if="error" class="error">{{ error }}</p>
    </form>
      <ChannelsCard />
    </div>
  </div>
</template>

<style scoped>
.more { align-self: start; font-weight: 700; }
p { margin: 0; }
.profile { max-width: 480px; }
.subgrid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; align-items: start; }
@media (max-width: 800px) { .subgrid { grid-template-columns: 1fr; } }
</style>
