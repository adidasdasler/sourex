<script setup lang="ts">
export interface Tariff { code: string; title: string; hours: number; price: number; badge: string | null; kind?: string }

defineProps<{ tariffs: Tariff[]; selectable?: boolean; busy?: string | null }>()
defineEmits<{ buy: [code: string] }>()

const months = (t: Tariff) => Math.round(t.hours / 720)
const perMonth = (t: Tariff) =>
  t.hours < 720 ? 'Разовый доступ на сутки' : t.hours === 720 ? `${rub(t.price)} в месяц` : `${rub(Math.round(t.price / months(t)))} в месяц`
</script>

<template>
  <div class="grid">
    <div v-for="(t, i) in tariffs" :key="t.code" class="t rise" :style="{ '--i': i }" :class="{ best: i === tariffs.length - 1 }">
      <div class="row top">
        <span class="name">{{ t.title }}</span>
        <span v-if="t.badge" class="badge" :class="{ 'badge-accent': i === tariffs.length - 1 }">{{ t.badge }}</span>
      </div>
      <div class="price">{{ rub(t.price) }}</div>
      <div class="per">{{ perMonth(t) }}</div>
      <button v-if="selectable" class="btn" :class="{ 'btn-dark': i !== tariffs.length - 1 }" :disabled="!!busy" @click="$emit('buy', t.code)">
        {{ busy === t.code ? 'Оформляем…' : 'Оформить' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; }
.t { border-radius: var(--r-lg); padding: 22px; background: var(--surface); border: 1px solid var(--line); display: flex; flex-direction: column; gap: 6px; }
.t { transition: transform var(--dur) var(--ease-out), box-shadow var(--dur) var(--ease-out); }
.t:hover { transform: translateY(-2px); box-shadow: var(--shadow-2); }
.t.best { background: var(--brand); color: var(--brand-ink); border-color: var(--brand); }
.top { justify-content: space-between; }
.name { font-weight: 800; font-size: 18px; }
.price { font-weight: 800; font-size: 28px; white-space: nowrap; }
.per { font-size: 14px; opacity: 0.85; flex: 1; }
.t .btn { margin-top: 10px; }
.t.best .btn { background: var(--accent); }
</style>
