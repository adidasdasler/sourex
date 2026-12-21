<script setup lang="ts">
definePageMeta({ middleware: 'auth' })
interface N { id: string; kind: string; title: string; body: string; link: string | null; created_at: string; read: boolean }
const items = ref<N[]>([])
const unread = useState('unread', () => 0)
onMounted(async () => {
  items.value = (await api<{ items: N[] }>('/notifications')).items
  if (items.value.some((n) => !n.read)) {
    await api('/notifications/read', { method: 'POST' })
    unread.value = 0
  }
})
const icon: Record<string, string> = { price_drop: '↓', back_in_stock: '✓', service_due: '⚙' }
</script>

<template>
  <div class="container section stack">
    <PageHead title="Уведомления" />
    <div v-if="!items.length" class="empty"><b>Пока тихо</b><p>Здесь появятся напоминания о ТО, ответы по возвратам и новости по деталям, за которыми вы следите.</p></div>
    <div v-for="n in items" :key="n.id" class="card n" :class="{ fresh: !n.read }">
      <span class="ic">{{ icon[n.kind] || '•' }}</span>
      <div class="grow stack gap">
        <div class="row"><b class="grow">{{ n.title }}</b><span class="muted small">{{ new Date(n.created_at).toLocaleString('ru-RU') }}</span></div>
        <div class="body">{{ n.body }}</div>
        <div v-if="n.link"><NuxtLink :to="n.link">Открыть</NuxtLink></div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.n { display: flex; gap: 14px; }
.n.fresh { border-color: var(--accent); }
.ic { width: 36px; height: 36px; border-radius: 8px; background: var(--soft); display: grid; place-items: center; font-weight: 800; flex: none; }
.gap { gap: 4px; }
.body { white-space: pre-line; }
.small { font-size: 13px; }
</style>
