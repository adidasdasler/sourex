<script setup lang="ts">
interface R { id: string; code: string; name: string; rating: number; text: string; vehicle_label: string | null; author_name: string; created_at: string; photo_url?: string | null }
const props = defineProps<{ brand: string }>()
defineEmits<{ close: [] }>()
const shown = ref(5)
const data = ref<{ avg: number | null; count: number; items: R[] } | null>(null)
watch(() => props.brand, async (b) => { data.value = await api(`/reviews/brand/${encodeURIComponent(b)}`) }, { immediate: true })
</script>

<template>
  <div class="card stack">
    <div class="row">
      <h3 class="grow">Отзывы о {{ brand }}<span v-if="data?.avg" class="muted"> · ★ {{ data.avg }} из 5, {{ data.count }}</span></h3>
      <button class="btn btn-ghost btn-sm" @click="$emit('close')">Закрыть</button>
    </div>
    <p v-if="data && !data.items.length" class="muted">Отзывов пока нет.</p>
    <div v-for="r in data?.items.slice(0, shown)" :key="r.id" class="rv">
      <div class="row"><span class="st">{{ '★'.repeat(r.rating) }}<span class="off">{{ '★'.repeat(5 - r.rating) }}</span></span><b>{{ r.code }}</b><span class="muted">{{ r.name }}</span></div>
      <p>{{ r.text }}</p>
      <img v-if="r.photo_url" :src="r.photo_url" alt="Фото покупателя" class="rph" loading="lazy" />
      <div class="muted small">{{ r.author_name }}<template v-if="r.vehicle_label">, {{ r.vehicle_label }}</template> · {{ date(r.created_at) }}</div>
    </div>
    <div v-if="data && data.items.length > shown"><button class="btn btn-ghost btn-sm" @click="shown += 10">Ещё отзывы</button></div>
  </div>
</template>

<style scoped>
.rph { max-width: 220px; max-height: 160px; border-radius: var(--r); object-fit: cover; }
p, h3 { margin: 0; }
.rv { border-top: 1px solid var(--line); padding-top: 10px; display: flex; flex-direction: column; gap: 4px; }
.st { color: var(--accent); letter-spacing: 1px; }
.off { color: var(--line); }
.small { font-size: 13px; }
</style>
