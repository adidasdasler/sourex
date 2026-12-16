<script setup lang="ts">
interface W { id: string; brand: string; code: string; name: string; last_price: number | null; start_price: number | null; in_stock: boolean; checked_at: string | null }
const list = ref<W[]>([])
async function load() { list.value = await api<W[]>('/watches') }
onMounted(load)
async function remove(w: W) { await api(`/watches/${w.id}`, { method: 'DELETE' }); await load() }
</script>

<template>
  <div class="stack">
    <p class="muted">Сообщим в кабинете и на почту, когда деталь подешевеет или снова появится в наличии. Поставить на отслеживание можно в поиске.</p>
    <div v-if="!list.length" class="card muted">Вы пока ни за чем не следите.</div>
    <div v-else class="table-wrap">
      <table class="table">
        <thead><tr><th>Деталь</th><th>Наличие</th><th class="num">Цена сейчас</th><th class="num">Когда начали</th><th></th></tr></thead>
        <tbody>
          <tr v-for="w in list" :key="w.id">
            <td><NuxtLink :to="{ path: '/search', query: { code: w.code, brand: w.brand } }"><b>{{ w.brand }} {{ w.code }}</b></NuxtLink><div class="muted small">{{ w.name }}</div></td>
            <td><span v-if="w.in_stock" class="badge badge-good">Есть</span><span v-else class="badge">Нет</span></td>
            <td class="num"><b>{{ w.last_price ? rub(w.last_price) : '—' }}</b></td>
            <td class="num muted">{{ w.start_price ? rub(w.start_price) : '—' }}</td>
            <td class="num"><button class="btn btn-ghost btn-sm" @click="remove(w)">Не следить</button></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
p { margin: 0; }
.small { font-size: 13px; }
</style>
