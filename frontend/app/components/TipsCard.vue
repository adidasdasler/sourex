<script setup lang="ts">
interface Tip { id: string; title: string; body: string; notes: string[]; link?: string | null }
const tips = ref<Tip[]>([])
onMounted(async () => { tips.value = await api<Tip[]>('/tips').catch(() => []) })
</script>

<template>
  <div v-if="tips.length" class="stack">
    <div v-for="t in tips" :key="t.id" class="card tip">
      <b>{{ t.title }}</b>
      <p>{{ t.body }}</p>
      <ul v-if="t.notes.length"><li v-for="n in t.notes" :key="n">{{ n }}</li></ul>
      <div v-if="t.link"><NuxtLink :to="t.link" class="btn btn-ghost btn-sm">Записаться на шиномонтаж</NuxtLink></div>
    </div>
  </div>
</template>

<style scoped>
.tip { border-left: 4px solid var(--accent); display: flex; flex-direction: column; gap: 6px; }
p { margin: 0; }
ul { margin: 0; padding-left: 20px; color: var(--muted); }
</style>
