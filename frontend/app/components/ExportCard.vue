<script setup lang="ts">
const today = new Date()
const iso = (d: Date) => d.toISOString().slice(0, 10)
const from = ref(iso(new Date(today.getFullYear(), today.getMonth(), 1)))
const to = ref(iso(today))
const link = (kind: string, fmt: string) => `/api/business/export?kind=${kind}&fmt=${fmt}&date_from=${from.value}&date_to=${to.value}`
</script>

<template>
  <div class="card stack">
    <h3>Выгрузка для бухгалтерии</h3>
    <p class="muted small">Закупки (оплаченные заказы) и сметы клиентам за период. Excel для себя, CSV для загрузки в 1С.</p>
    <div class="row">
      <label class="field">С<input v-model="from" type="date" class="input" /></label>
      <label class="field">По<input v-model="to" type="date" class="input" /></label>
    </div>
    <div class="row">
      <a :href="link('orders', 'xlsx')" class="btn btn-sm">Закупки, Excel</a>
      <a :href="link('orders', 'csv')" class="btn btn-ghost btn-sm">Закупки, CSV для 1С</a>
      <a :href="link('estimates', 'xlsx')" class="btn btn-sm">Сметы, Excel</a>
      <a :href="link('estimates', 'csv')" class="btn btn-ghost btn-sm">Сметы, CSV для 1С</a>
    </div>
  </div>
</template>

<style scoped>
h3, p { margin: 0; }
.small { font-size: 13px; }
</style>
