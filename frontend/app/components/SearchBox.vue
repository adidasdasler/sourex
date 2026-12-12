<script setup lang="ts">
const props = defineProps<{ initial?: string; big?: boolean }>()
const code = ref(props.initial || '')
async function go() {
  const c = code.value.trim()
  if (c.length < 2) return
  await navigateTo({ path: '/search', query: { code: c } })
}
</script>

<template>
  <form class="sb" :class="{ big }" @submit.prevent="go">
    <input v-model="code" class="input" placeholder="Артикул, например OC90 или GDB3332" aria-label="Артикул" />
    <button class="btn" type="submit">Найти</button>
  </form>
</template>

<style scoped>
.sb { display: flex; gap: 8px; flex-wrap: wrap; }
.sb .input { flex: 1 1 260px; }
.big .input, .big .btn { height: 52px; }
</style>
