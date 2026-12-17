<script setup lang="ts">
import type { Tariff } from '~/components/TariffGrid.vue'

const { user, sub, refresh } = useAuth()
const { load: loadBiz } = useBusiness()
const tariffs = ref<Tariff[]>([])
const busy = ref<string | null>(null)
const error = ref('')
const paid = ref(false)

const promo = ref('')
const promoInfo = ref<{ name: string; discount_percent: number } | null>(null)
const promoErr = ref('')
async function checkPromo() {
  promoErr.value = ''
  promoInfo.value = null
  if (!promo.value.trim()) return localStorage.removeItem('sourex:promo')
  try {
    promoInfo.value = await api(`/promo/${encodeURIComponent(promo.value.trim())}`)
    localStorage.setItem('sourex:promo', promo.value.trim().toUpperCase())
  } catch (e: any) { promoErr.value = e.message }
}
onMounted(async () => {
  tariffs.value = await api<Tariff[]>('/tariffs').catch(() => [])
  promo.value = localStorage.getItem('sourex:promo') || ''
  if (promo.value) await checkPromo()
})
const personal = computed(() => tariffs.value.filter((t) => t.kind !== 'business'))
const business = computed(() => tariffs.value.filter((t) => t.kind === 'business'))

async function buy(code: string) {
  if (!user.value) return navigateTo('/login?next=/tariffs')
  error.value = ''
  busy.value = code
  try {
    const r = await api<{ confirmation_url: string }>('/subscriptions/checkout', { method: 'POST', body: { tariff: code, promo_code: promoInfo.value ? promo.value.trim() : null } })
    if (r.confirmation_url.startsWith('/api/payments/fake/')) {
      // тестовая оплата в режиме разработки
      await api(r.confirmation_url.replace(/^\/api/, ''), { method: 'POST' })
      await refresh()
      await loadBiz()
      paid.value = true
    } else {
      window.location.href = r.confirmation_url
    }
  } catch (e: any) {
    error.value = e.message
  } finally {
    busy.value = null
  }
}
</script>

<template>
  <div class="container section stack">
    <h1>Тарифы</h1>
    <p class="muted">Подписка открывает оптовые цены во всём каталоге. Новая подписка продлевает текущую, дни не сгорают.</p>
    <div v-if="sub?.active" class="card ok-card">
      Подписка активна до <b>{{ date(sub.active_until) }}</b>.
      <span v-if="paid"> Оплата прошла, спасибо!</span>
    </div>
    <TariffGrid :tariffs="personal" selectable :busy="busy" @buy="buy" />
    <p v-if="error" class="error">{{ error }}</p>
    <form class="promo row" @submit.prevent="checkPromo">
      <input v-model="promo" class="input" placeholder="Промокод" maxlength="32" aria-label="Промокод" />
      <button class="btn btn-ghost btn-sm">Применить</button>
      <span v-if="promoInfo" class="ok">Промокод от «{{ promoInfo.name }}»: −{{ promoInfo.discount_percent }}% на первую подписку</span>
      <span v-if="promoErr" class="error">{{ promoErr }}</span>
    </form>
    <div class="extras">
      <NuxtLink to="/gift" class="card extra"><b>Подарить подписку</b><span class="muted">Сертификат на 1–12 месяцев с поздравлением</span></NuxtLink>
      <NuxtLink to="/corporate" class="card extra"><b>Для компании</b><span class="muted">Доступ сотрудникам, один счёт на всех</span></NuxtLink>
    </div>

    <template v-if="business.length">
      <h2 id="business">Для автосервисов, автопарков и перекупов</h2>
      <div class="biz">
        <ul class="perks">
          <li><b>Клиенты и их машины.</b> Ведите базу клиентов или водителей, машины в одном гараже, до 500 машин.</li>
          <li><b>Сметы со своей наценкой.</b> Клиент видит вашу цену и название сервиса, оптовые цены остаются у вас.</li>
          <li><b>Парк машин.</b> Кому пора на ТО и сколько ушло на запчасти по каждой машине помесячно.</li>
          <li><b>Подбор под ключ бесплатно.</b> Пришлите VIN и задачу, эксперт соберёт корзину.</li>
        </ul>
        <TariffGrid :tariffs="business" selectable :busy="busy" @buy="buy" />
      </div>
    </template>
  </div>
</template>

<style scoped>
.promo .input { max-width: 200px; }
.extras { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }
.extra { display: flex; flex-direction: column; gap: 4px; text-decoration: none; color: var(--ink); }
.extra:hover { border-color: var(--ink); }
.ok-card { background: #e3f1e8; border-color: #bfdcc9; }
h2 { margin: 24px 0 0; }
.biz { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; align-items: start; }
@media (max-width: 860px) { .biz { grid-template-columns: 1fr; } }
.perks { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 10px; }
</style>
