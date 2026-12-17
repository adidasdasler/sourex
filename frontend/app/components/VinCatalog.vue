<script setup lang="ts">
// Бесплатный каталог оригинальных деталей по VIN. Глубокой ссылки с VIN у 7zap нет
// в открытой документации, поэтому копируем VIN и открываем страницу поиска по VIN.
const props = defineProps<{ vin: string; vehicleId?: string }>()
const CATALOG = 'https://7zap.com/ru/vin-decoder/'
const copied = ref(false)
async function open() {
  try { await navigator.clipboard.writeText(props.vin); copied.value = true } catch {}
  window.open(CATALOG, '_blank', 'noopener')
}
</script>

<template>
  <div class="vc">
    <div class="row">
      <button type="button" class="btn btn-ghost btn-sm" @click="open">Каталог 7zap по VIN</button>
      <NuxtLink :to="{ path: '/selection', query: vehicleId ? { vehicle: vehicleId } : { vin } }" class="btn btn-ghost btn-sm">Подобрать с экспертом</NuxtLink>
    </div>
    <span v-if="copied" class="muted small">VIN скопирован: вставьте его в поиск на 7zap, найдите номер детали и ищите его у нас.</span>
  </div>
</template>

<style scoped>
.vc { display: flex; flex-direction: column; gap: 6px; }
.small { font-size: 13px; }
</style>
