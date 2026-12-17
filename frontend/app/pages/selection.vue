<script setup lang="ts">
interface Req { id: string; number: number; car: string; description: string; status: string; status_title: string; price: number; estimate_token: string | null; expert_comment: string | null; created_at: string; payment_url?: string | null }
interface V { id: string; make: string | null; model: string | null; year: number | null; title: string | null; vin: string | null }
const { user, ensureLoaded } = useAuth()
const route = useRoute()
const cars = ref<V[]>([])
const list = ref<Req[]>([])
const price = ref<{ price: number; free: boolean } | null>(null)
const form = reactive({ vehicle_id: '', vin: '', car: '', description: (route.query.text as string) || '', phone: user.value?.phone || '' })
const error = ref('')
const busy = ref(false)
async function load() {
  if (!user.value) return
  ;[cars.value, list.value, price.value] = await Promise.all([api<V[]>('/garage'), api<Req[]>('/selection'), api<{ price: number; free: boolean }>('/selection/price')])
  const qv = route.query.vehicle as string | undefined
  if (qv && cars.value.some((c) => c.id === qv)) form.vehicle_id = qv
  else if (route.query.vin) { form.vehicle_id = ''; form.vin = route.query.vin as string }
  else if (!form.vehicle_id && cars.value.length) form.vehicle_id = cars.value[0]!.id
}
onMounted(async () => { await ensureLoaded(); await load() })
const label = (v: V) => v.title || [v.make, v.model, v.year].filter(Boolean).join(' ')
async function send() {
  error.value = ''
  busy.value = true
  try {
    const body: Record<string, unknown> = { description: form.description, phone: form.phone || null }
    if (form.vehicle_id) body.vehicle_id = form.vehicle_id
    else { body.vin = form.vin || null; body.car = form.car || null }
    const r = await api<Req>('/selection', { method: 'POST', body })
    if (r.payment_url) await payByUrl(r.payment_url, '/selection')
    form.description = ''
    await load()
  } catch (e: any) { error.value = e.message } finally { busy.value = false }
}
const tone: Record<string, string> = { done: 'badge-good', new: 'badge-accent', in_work: 'badge-warn' }
</script>

<template>
  <div class="container section stack">
    <h1>Подбор под ключ</h1>
    <div class="lay">
      <div class="stack">
        <p class="lead">Опишите, что случилось или что нужно на ТО. Эксперт по VIN подберёт детали, проверит совместимость и пришлёт готовую корзину. Вам останется нажать «Заказать».</p>
        <ol class="how">
          <li>Выберите машину из гаража или укажите VIN.</li>
          <li>Опишите задачу: «ТО на 60 000», «стучит спереди справа», «скрипят тормоза».</li>
          <li>Обычно в течение рабочего дня придёт уведомление со сметой.</li>
        </ol>
        <p class="muted">Бесплатно на годовом и бизнес-тарифе, для остальных — {{ rub(price?.price && !price.free ? price.price : 290) }} за заявку.</p>
      </div>

      <form v-if="user" class="card stack" @submit.prevent="send">
        <label v-if="cars.length" class="field">Машина
          <select v-model="form.vehicle_id" class="input"><option v-for="v in cars" :key="v.id" :value="v.id">{{ label(v) }}</option><option value="">Другая машина</option></select>
        </label>
        <template v-if="!form.vehicle_id">
          <label class="field">VIN<input v-model="form.vin" class="input" maxlength="17" placeholder="XTA219170K0123456" /></label>
          <label class="field">Марка, модель, год<input v-model="form.car" class="input" maxlength="120" placeholder="Lada Granta 2019" /></label>
        </template>
        <label class="field">Что нужно<textarea v-model="form.description" class="input ta" minlength="10" maxlength="2000" required placeholder="Например: ТО на 60 000 км, масло 5W-40" /></label>
        <label class="field">Телефон для уточнений<input v-model="form.phone" class="input" placeholder="+79991234567" pattern="\+7\d{10}" /></label>
        <button class="btn" :disabled="busy">{{ price && !price.free ? `Отправить и оплатить ${rub(price.price)}` : 'Отправить заявку' }}</button>
        <p v-if="error" class="error">{{ error }}</p>
      </form>
      <div v-else class="card stack">
        <p>Чтобы отправить заявку, войдите по почте.</p>
        <div><NuxtLink :to="{ path: '/login', query: { next: route.fullPath } }" class="btn">Войти</NuxtLink></div>
      </div>
    </div>

    <template v-if="list.length">
      <h2>Мои заявки</h2>
      <div v-for="r in list" :key="r.id" class="card stack">
        <div class="row"><b class="grow">№{{ r.number }} · {{ r.car }}</b><span class="badge" :class="tone[r.status]">{{ r.status_title }}</span></div>
        <p>{{ r.description }}</p>
        <p v-if="r.expert_comment" class="muted">Эксперт: {{ r.expert_comment }}</p>
        <div v-if="r.estimate_token"><NuxtLink :to="`/estimate/${r.estimate_token}`" class="btn btn-sm">Открыть подбор</NuxtLink></div>
      </div>
    </template>
  </div>
</template>

<style scoped>
h1, h2, p { margin: 0; }
.lead { font-size: 17px; }
.how { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px; }
.lay { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 20px; align-items: start; }
@media (max-width: 860px) { .lay { grid-template-columns: 1fr; } }
.ta { min-height: 110px; padding-top: 10px; resize: vertical; font: inherit; }
</style>
