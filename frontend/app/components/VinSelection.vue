<script setup lang="ts">
// Подбор деталей по VIN: ручной подбор у эксперта (сторонние каталоги не подключаем).
const props = defineProps<{ vin: string; vehicleId?: string }>()
const to = computed(() => ({ path: '/selection', query: props.vehicleId ? { vehicle: props.vehicleId } : { vin: props.vin } }))
</script>

<template>
  <NuxtLink :to="to" class="btn btn-ghost btn-sm">Подобрать детали по VIN</NuxtLink>
</template>
