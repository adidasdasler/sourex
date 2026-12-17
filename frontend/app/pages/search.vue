<script setup lang="ts">
interface Brand { brand: string; code: string; name: string }
interface Offer {
  offer_key: string; brand: string; code: string; name: string; price: string | null; retail_price: string
  amount: number; packing: number; delivery_days_min: number | null; delivery_days_max: number | null
  returnable: boolean; rejects_percent: number | null; is_cross: boolean; warehouse: string
  eta_date: string | null
  supplier_title?: string
  reliability: { orders: number; on_time_percent: number; avg_delay_days: number } | null
}

const ratings = ref<Record<string, { avg: number; count: number }>>({})
const reviewBrand = ref('')
async function loadRatings() {
  const names = [...new Set(offers.value.map((o) => o.brand.toUpperCase()))]
  ratings.value = names.length ? await api('/reviews/summary', { query: { brands: names.join(',') } }).catch(() => ({})) as any : {}
}
const rate = (b: string) => ratings.value[b.toUpperCase()]

const later = reactive({ lists: [] as { id: string; title: string }[], pick: '', open: false, msg: '' })
async function saveLater() {
  later.msg = ''
  try {
    if (!later.open) {
      later.lists = await api('/lists')
      if (!later.lists.length) later.lists = [await api('/lists', { method: 'POST', body: { title: 'На потом' } })]
      later.pick = later.lists[0]!.id
      if (later.lists.length > 1) { later.open = true; return }
    }
    await api(`/lists/${later.pick}/items`, { method: 'POST', body: { brand: brand.value, code: code.value } })
    later.open = false
    later.msg = `Добавили в «${later.lists.find((l) => l.id === later.pick)?.title}». Следим за ценой.`
  } catch (e: any) { later.msg = e.message }
}

const route = useRoute()
const { user } = useAuth()
const { add } = useCart()
const watchMsg = ref('')
async function watchPart() {
  watchMsg.value = ''
  try {
    await api('/watches', { method: 'POST', body: { brand: brand.value, code: code.value } })
    watchMsg.value = 'Следим. Сообщим, когда подешевеет или появится в наличии.'
  } catch (e: any) {
    watchMsg.value = e.message
  }
}
const added = ref<Record<string, string>>({})
async function toCart(o: Offer) {
  try {
    await add({ brand: brand.value, code: code.value, offer_key: o.offer_key }, o.packing)
    added.value = { ...added.value, [o.offer_key]: 'В корзине' }
  } catch (e: any) {
    added.value = { ...added.value, [o.offer_key]: e.message }
  }
}
const code = computed(() => (route.query.code as string) || '')
const brand = computed(() => (route.query.brand as string) || '')

const brands = ref<Brand[]>([])
const offers = ref<Offer[]>([])
const pricesVisible = ref(false)
const suppliers = ref<string[]>([])
const multi = computed(() => suppliers.value.length > 1)
const loading = ref(false)
const error = ref('')

async function load() {
  error.value = ''
  brands.value = []
  offers.value = []
  if (!code.value) return
  loading.value = true
  try {
    if (brand.value) {
      const r = await api<{ prices_visible: boolean; offers: Offer[]; suppliers?: string[] }>('/catalog/offers', {
        query: { brand: brand.value, code: code.value },
      })
      offers.value = r.offers
      pricesVisible.value = r.prices_visible
      suppliers.value = r.suppliers || []
      loadRatings()
    } else {
      brands.value = await api<Brand[]>('/catalog/brands', { query: { code: code.value } })
      if (brands.value.length === 1) {
        const b = brands.value[0]!
        await navigateTo({ query: { code: b.code, brand: b.brand } }, { replace: true })
      }
    }
  } catch (e: any) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}
watch(() => route.query, load, { immediate: true })

const originals = computed(() => offers.value.filter((o) => !o.is_cross))
const crosses = computed(() => offers.value.filter((o) => o.is_cross))

function days(o: Offer) {
  const a = o.delivery_days_min, b = o.delivery_days_max
  if (a == null) return '—'
  if (a === 0 && (b ?? 0) <= 1) return 'Сегодня–завтра'
  return b && b !== a ? `${a}–${b} дн.` : `${a} дн.`
}
const eta = (o: Offer) => (o.eta_date ? `до ${shortDate(o.eta_date)}` : days(o))
const relTitle = (o: Offer) => o.reliability
  ? `По нашим ${o.reliability.orders} заказам с этого склада: вовремя ${o.reliability.on_time_percent}%, средняя задержка ${o.reliability.avg_delay_days} дн.`
  : ''
</script>

<template>
  <div class="container section stack">
    <PageHead kicker="Поиск по артикулу" :title="brand ? `${brand} ${code}` : code ? `Чей артикул ${code}?` : 'Найдите деталь по номеру'">
      <SearchBox :key="code" :initial="code" />
    </PageHead>

    <p v-if="loading" class="muted">Ищем…</p>
    <p v-else-if="error" class="error">{{ error }}</p>

    <template v-else-if="code && !brand">
      <p v-if="!brands.length" class="empty-s muted">Ничего не нашли. Проверьте артикул или отправьте задачу в <NuxtLink to="/selection">подбор под ключ</NuxtLink>.</p>
      <p v-else class="muted">Такой номер есть у нескольких производителей. Выберите нужного.</p>
      <div class="brands">
        <NuxtLink v-for="b in brands" :key="b.brand" :to="{ query: { code: b.code, brand: b.brand } }" class="card brand">
          <b>{{ b.brand }}</b>
          <span class="muted">{{ b.name }}</span>
        </NuxtLink>
      </div>
    </template>

    <template v-else-if="brand">
      <div class="row">
        <span class="grow"></span>
        <button v-if="rate(brand)" class="btn btn-ghost btn-sm" @click="reviewBrand = brand.toUpperCase()">★ {{ rate(brand)!.avg }} · отзывы</button>
        <button v-if="pricesVisible" class="btn btn-ghost btn-sm" @click="watchPart">Следить за ценой</button>
        <button v-if="pricesVisible" class="btn btn-ghost btn-sm" @click="saveLater">На потом</button>
        <NuxtLink :to="{ query: { code } }">Другой бренд</NuxtLink>
      </div>

      <p v-if="watchMsg" class="muted">{{ watchMsg }}</p>
      <div v-if="later.open" class="row">
        <span>В какой список?</span>
        <select v-model="later.pick" class="input sel"><option v-for="l in later.lists" :key="l.id" :value="l.id">{{ l.title }}</option></select>
        <button class="btn btn-sm" @click="saveLater">Добавить</button>
      </div>
      <p v-if="later.msg" class="muted">{{ later.msg }} <NuxtLink to="/cabinet?tab=lists">Мои списки</NuxtLink></p>
      <BrandReviews v-if="reviewBrand" :brand="reviewBrand" @close="reviewBrand = ''" />
      <div v-if="!pricesVisible" class="card gate row">
        <div class="grow">
          <b>Цены видны по подписке</b>
          <div class="muted">От 299 ₽ за сутки. Наличие и сроки показываем всем.</div>
        </div>
        <NuxtLink v-if="!user" :to="{ path: '/login', query: { next: route.fullPath } }" class="btn btn-ghost">Войти</NuxtLink>
        <NuxtLink to="/tariffs" class="btn">Открыть оптовые цены</NuxtLink>
      </div>

      <p v-if="!offers.length" class="muted">Предложений нет.</p>
      <p v-else-if="multi" class="muted small">Искали сразу у {{ suppliers.length }} поставщиков: {{ suppliers.join(', ') }}.</p>
      <template v-for="group in [{ title: 'Запрошенный артикул', list: originals }, { title: 'Аналоги', list: crosses }]" :key="group.title">
        <template v-if="group.list.length">
          <h3>{{ group.title }}</h3>
          <div class="cards-m">
            <div v-for="o in group.list" :key="o.offer_key" class="card om">
              <div class="row"><b class="grow">{{ o.brand }} {{ o.code }}</b>
                <span class="col-r"><b v-if="o.price">{{ rub(o.price) }}</b><span v-else class="price-hidden">0 000 ₽</span>
                  <span class="retail">в рознице ~{{ rub(o.retail_price) }}</span></span>
              </div>
              <div>{{ o.name }}</div>
              <div class="row muted small">
                <span>{{ multi ? `${o.supplier_title}, ${o.warehouse}` : o.warehouse }}</span><span>{{ o.amount }} шт.</span><span class="eta">{{ eta(o) }}</span>
                <span v-if="o.reliability" class="rel" :title="relTitle(o)">вовремя {{ o.reliability.on_time_percent }}%</span>
                <button v-if="rate(o.brand)" class="linkbtn" @click="reviewBrand = o.brand.toUpperCase()">★ {{ rate(o.brand)!.avg }}</button>
                <span v-if="o.returnable" class="badge badge-good">Возврат</span>
              </div>
              <div v-if="pricesVisible" class="row">
                <button class="btn btn-sm" @click="toCart(o)">В корзину</button>
                <span class="small muted">{{ added[o.offer_key] }}</span>
              </div>
            </div>
          </div>
          <div class="table-wrap desk">
            <table class="table">
              <thead>
                <tr>
                  <th>Бренд / артикул</th><th>Название</th><th>{{ multi ? 'Поставщик, склад' : 'Склад' }}</th>
                  <th class="num">Наличие</th><th class="num">Привезём</th><th>Возврат</th><th class="num">В рознице</th><th class="num">Цена</th><th v-if="pricesVisible"></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="o in group.list" :key="o.offer_key">
                  <td><b>{{ o.brand }}</b><div class="muted">{{ o.code }}</div>
                    <button v-if="rate(o.brand)" class="linkbtn" :title="`${rate(o.brand)!.count} отзывов`" @click="reviewBrand = o.brand.toUpperCase()">★ {{ rate(o.brand)!.avg }}</button></td>
                  <td>{{ o.name }}</td>
                  <td><template v-if="multi">{{ o.supplier_title }}<div class="muted small">{{ o.warehouse }}</div></template><template v-else>{{ o.warehouse }}</template></td>
                  <td class="num">{{ o.amount }} шт.</td>
                  <td class="num"><span class="eta">{{ eta(o) }}</span>
                    <div v-if="o.reliability" class="rel" :title="relTitle(o)">вовремя {{ o.reliability.on_time_percent }}%</div></td>
                  <td><span v-if="o.returnable" class="badge badge-good">Можно</span><span v-else class="badge">Нет</span></td>
                  <td class="num retail-td">~{{ rub(o.retail_price) }}</td>
                  <td class="num">
                    <b v-if="o.price">{{ rub(o.price) }}</b>
                    <span v-else class="price-hidden" aria-label="Цена скрыта">0 000 ₽</span>
                  </td>
                  <td v-if="pricesVisible" class="num">
                    <NuxtLink v-if="added[o.offer_key] === 'В корзине'" to="/cart" class="btn btn-ghost btn-sm">В корзине</NuxtLink>
                    <button v-else class="btn btn-sm" :title="added[o.offer_key]" @click="toCart(o)">В корзину</button>
                    <div v-if="added[o.offer_key] && added[o.offer_key] !== 'В корзине'" class="error small">{{ added[o.offer_key] }}</div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </template>
    </template>

    <template v-else>
      <div class="hint-box">
        <h2 class="sec-title plain">С чего начать</h2>
        <p class="muted">Номер детали есть на самой детали, на упаковке или в каталоге производителя. Попробуйте один из частых:</p>
        <div class="chips"><NuxtLink v-for="c in ['OC90', 'GDB3332', 'C2433', 'BKR6E']" :key="c" :to="{ path: '/search', query: { code: c } }" class="chip">{{ c }}</NuxtLink></div>
        <p class="muted">Номера не знаете? Отправьте VIN в <NuxtLink to="/selection">подбор под ключ</NuxtLink>, и эксперт соберёт корзину за вас.</p>
      </div>
    </template>
  </div>
</template>

<style scoped>
.hint-box { display: flex; flex-direction: column; gap: 12px; max-width: 680px; padding: 8px 0; }
.hint-box p { margin: 0; }
.chips { display: flex; gap: 8px; flex-wrap: wrap; }
.chip { border: 1px solid var(--line); background: var(--surface); border-radius: 18px; padding: 6px 14px; font-weight: 700; color: var(--ink); text-decoration: none; transition: border-color var(--dur-fast) var(--ease-out), background-color var(--dur-fast) var(--ease-out); }
.chip:hover { border-color: var(--ink); }
.brands { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
.brand { text-decoration: none; color: var(--ink); display: flex; flex-direction: column; }
.brand:hover { border-color: var(--ink); }
.cards-m { display: none; }
.retail-td { color: var(--muted); text-decoration: line-through; }
.col-r { display: flex; flex-direction: column; align-items: flex-end; }
.retail { font-size: 12px; color: var(--muted); }
.om { display: flex; flex-direction: column; gap: 6px; padding: 14px; }
.small { font-size: 14px; gap: 10px; }
@media (max-width: 720px) {
  .cards-m { display: flex; flex-direction: column; gap: 8px; }
  .desk { display: none; }
}
.eta { color: var(--ink); font-weight: 600; }
.rel { font-size: 12px; color: var(--good); font-weight: 600; }
.linkbtn { background: none; border: 0; padding: 0; color: var(--accent); font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; }
.sel { width: auto; min-width: 180px; }
.gate { background: var(--rec); border-color: #f0d3c4; }
</style>
