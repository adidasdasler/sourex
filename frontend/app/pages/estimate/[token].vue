<script setup lang="ts">
interface E {
  token: string; title: string; note: string | null; author: string; created_at: string
  items: { brand: string; code: string; name: string; qty: number; price: number | null; retail_price: number; client_price?: number | null }[]
  total: number | null; retail_total: number; prices_visible: boolean; is_mine: boolean
  business?: boolean; company?: string | null; client_total?: number | null; client_name?: string | null
}
const route = useRoute()
const { user, ensureLoaded } = useAuth()
const { addMany } = useCart()
const e = ref<E | null>(null)
const error = ref('')
onMounted(async () => {
  await ensureLoaded()
  try { e.value = await api<E>(`/estimates/${route.params.token}`) } catch (x: any) { error.value = x.message }
})
async function toCart() {
  error.value = ''
  try { await addMany(`/estimates/${route.params.token}/to-cart`); await navigateTo('/cart') } catch (x: any) { error.value = x.message }
}
</script>

<template>
  <div class="container section stack">
    <p v-if="error" class="error">{{ error }}</p>
    <template v-if="e">
      <div>
        <span class="muted">Смета от {{ e.author }}, {{ date(e.created_at) }}<template v-if="e.client_name"> · для клиента {{ e.client_name }}</template></span>
        <h1>{{ e.title }}</h1>
        <p v-if="e.note">{{ e.note }}</p>
      </div>
      <div v-if="e.business" class="table-wrap">
        <table class="table">
          <thead><tr><th>Деталь</th><th class="num">Кол-во</th><th v-if="e.is_mine" class="num">Опт</th><th class="num">Цена</th><th class="num">Сумма</th></tr></thead>
          <tbody>
            <tr v-for="(i, n) in e.items" :key="n">
              <td><b>{{ i.brand }} {{ i.code }}</b><div class="muted small">{{ i.name }}</div></td>
              <td class="num">{{ i.qty }}</td>
              <td v-if="e.is_mine" class="num muted">{{ rub(i.price) }}</td>
              <td class="num">{{ rub(i.client_price) }}</td>
              <td class="num"><b>{{ rub((i.client_price || 0) * i.qty) }}</b></td>
            </tr>
            <tr><td><b>Итого</b></td><td></td><td v-if="e.is_mine" class="num muted">{{ rub(e.total) }}</td><td></td><td class="num"><b>{{ rub(e.client_total) }}</b></td></tr>
            <tr v-if="e.is_mine && e.total != null"><td class="muted">Ваша наценка</td><td></td><td></td><td></td><td class="num ok">{{ rub((e.client_total || 0) - e.total) }}</td></tr>
          </tbody>
        </table>
      </div>
      <p v-if="e.business && !e.is_mine" class="muted">Цены указаны за детали, без работы. Вопросы по смете — {{ e.company }}.</p>
      <div v-if="!e.business" class="table-wrap">
        <table class="table">
          <thead><tr><th>Деталь</th><th class="num">Кол-во</th><th class="num">В рознице</th><th v-if="e.prices_visible" class="num">Оптом</th></tr></thead>
          <tbody>
            <tr v-for="(i, n) in e.items" :key="n">
              <td><NuxtLink :to="{ path: '/search', query: { code: i.code, brand: i.brand } }"><b>{{ i.brand }} {{ i.code }}</b></NuxtLink><div class="muted small">{{ i.name }}</div></td>
              <td class="num">{{ i.qty }}</td>
              <td class="num" :class="{ strike: e.prices_visible }">~{{ rub(i.retail_price * i.qty) }}</td>
              <td v-if="e.prices_visible" class="num"><b>{{ rub((i.price || 0) * i.qty) }}</b></td>
            </tr>
            <tr>
              <td><b>Итого</b></td><td></td>
              <td class="num" :class="{ strike: e.prices_visible }"><b>~{{ rub(e.retail_total) }}</b></td>
              <td v-if="e.prices_visible" class="num"><b>{{ rub(e.total) }}</b></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="e.business && !e.is_mine" />
      <div v-else-if="e.prices_visible" class="row">
        <button class="btn" @click="toCart">Положить всё в корзину</button>
        <span class="muted">Цены в корзине обновятся на сегодняшние.</span>
      </div>
      <div v-else class="card gate row">
        <div class="grow">
          <b>Это розничные цены</b>
          <div class="muted">С подпиской Sourex те же детали стоят по оптовым ценам. От 299 ₽ за сутки.</div>
        </div>
        <NuxtLink v-if="!user" :to="{ path: '/login', query: { next: route.fullPath } }" class="btn btn-ghost">Войти</NuxtLink>
        <NuxtLink to="/tariffs" class="btn">Открыть оптовые цены</NuxtLink>
      </div>
    </template>
  </div>
</template>

<style scoped>
h1, p { margin: 0; }
.small { font-size: 13px; }
.strike { color: var(--muted); text-decoration: line-through; }
.gate { background: var(--rec); border-color: #f0d3c4; }
</style>
