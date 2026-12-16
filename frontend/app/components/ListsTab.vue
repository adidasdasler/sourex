<script setup lang="ts">
interface Item { id: string; brand: string; code: string; name: string; qty: number; note: string | null; price: number | null; start_price: number | null; in_stock: boolean; sum: number | null }
interface L { id: string; title: string; items: Item[]; total: number; total_at_start: number; unknown: number }
const lists = ref<L[]>([])
const title = ref('')
const error = ref('')
const { addMany } = useCart()
async function load() { lists.value = await api<L[]>('/lists') }
onMounted(load)
async function create() {
  error.value = ''
  try {
    await api('/lists', { method: 'POST', body: { title: title.value.trim() } })
    title.value = ''
    await load()
  } catch (e: any) { error.value = e.message }
}
async function removeList(l: L) {
  if (!window.confirm(`Удалить список «${l.title}»?`)) return
  await api(`/lists/${l.id}`, { method: 'DELETE' })
  await load()
}
async function removeItem(l: L, i: Item) {
  const r = await api<L>(`/lists/${l.id}/items/${i.id}`, { method: 'DELETE' })
  lists.value = lists.value.map((x) => (x.id === r.id ? r : x))
}
async function toCart(l: L) {
  error.value = ''
  try {
    await addMany(`/lists/${l.id}/to-cart`)
    await navigateTo('/cart')
  } catch (e: any) { error.value = e.message }
}
</script>

<template>
  <div class="stack">
    <p class="muted">Собирайте детали заранее: на ТО, к сезону, «когда будут деньги». Мы следим за ценами в списке и напишем, если что-то подешевеет. Добавлять детали можно из поиска.</p>
    <p v-if="error" class="error">{{ error }}</p>
    <div v-for="l in lists" :key="l.id" class="card stack">
      <div class="row">
        <h3 class="grow">{{ l.title }}</h3>
        <button v-if="l.items.length" class="btn btn-sm" @click="toCart(l)">Всё в корзину</button>
        <button class="btn btn-ghost btn-sm" @click="removeList(l)">Удалить</button>
      </div>
      <p v-if="!l.items.length" class="muted">Пусто. Найдите деталь в поиске и нажмите «На потом».</p>
      <div v-else class="table-wrap">
        <table class="table">
          <tbody>
            <tr v-for="i in l.items" :key="i.id">
              <td><NuxtLink :to="{ path: '/search', query: { code: i.code, brand: i.brand } }"><b>{{ i.brand }} {{ i.code }}</b></NuxtLink><div class="muted small">{{ i.name }}<span v-if="i.note"> · {{ i.note }}</span></div></td>
              <td class="num">{{ i.qty }} шт.</td>
              <td class="num">
                <template v-if="i.price != null">
                  <b>{{ rub(i.sum) }}</b>
                  <div v-if="i.start_price && i.start_price > i.price" class="down small">было {{ rub(i.start_price * i.qty) }}</div>
                </template>
                <span v-else class="badge">Нет в наличии</span>
              </td>
              <td class="num"><button class="btn btn-ghost btn-sm" aria-label="Убрать из списка" @click="removeItem(l, i)">×</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="l.items.length" class="row tot">
        <span class="grow">Сейчас по списку</span>
        <b>{{ rub(l.total) }}</b>
      </div>
      <div v-if="l.total_at_start > l.total" class="down">Подешевело на {{ rub(l.total_at_start - l.total) }} с момента, как вы добавили</div>
      <div v-if="l.unknown" class="muted small">Без {{ l.unknown }} поз., которых сейчас нет в наличии</div>
    </div>
    <form class="row" @submit.prevent="create">
      <input v-model="title" class="input grow" placeholder="Новый список, например «ТО-2 весной»" maxlength="120" required />
      <button class="btn btn-dark">Создать</button>
    </form>
  </div>
</template>

<style scoped>
p, h3 { margin: 0; }
.small { font-size: 13px; }
.down { color: var(--good); font-weight: 600; }
.tot { font-size: 18px; }
</style>
