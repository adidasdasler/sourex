<script setup lang="ts">
interface Recall { id: string; title: string; description: string; url: string | null; demo: boolean }
interface Res { vin: string; make: string | null; model: string | null; year: number | null; general: string[]; make_tips: string[]; recalls: Recall[]; first_year: { title: string; due: string; cost: number | null }[]; first_year_total: number }
const { user, ensureLoaded } = useAuth()
const route = useRoute()
const form = reactive({ vin: '', model: '', mileage_km: '' })
const res = ref<Res | null>(null)
const error = ref('')
const busy = ref(false)
onMounted(ensureLoaded)
async function check() {
  if (!user.value) return navigateTo({ path: '/login', query: { next: route.fullPath } })
  error.value = ''
  busy.value = true
  try {
    res.value = await api<Res>('/check', { method: 'POST', body: { vin: form.vin, model: form.model || null, mileage_km: form.mileage_km ? Number(form.mileage_km) : null } })
  } catch (e: any) { error.value = e.message } finally { busy.value = false }
}
const monthYear = (s: string) => new Date(s).toLocaleDateString('ru-RU', { month: 'long', year: 'numeric' })
</script>

<template>
  <div class="container section stack">
    <PageHead kicker="Перед покупкой" title="Проверка машины по VIN" lead="Введите VIN машины, которую смотрите. Расскажем, что проверить на осмотре, есть ли отзывные кампании и сколько уйдёт на обслуживание в первый год." />
    <form class="card form" @submit.prevent="check">
      <label class="field">VIN<input v-model="form.vin" class="input up" maxlength="17" required placeholder="XTA219170K0123456" /></label>
      <label class="field">Модель<input v-model="form.model" class="input" maxlength="64" placeholder="Rio" /></label>
      <label class="field">Пробег, км<input v-model="form.mileage_km" class="input" inputmode="numeric" placeholder="87000" /></label>
      <button class="btn" :disabled="busy">{{ busy ? 'Проверяем…' : 'Проверить' }}</button>
    </form>
    <p v-if="error" class="error">{{ error }}</p>

    <template v-if="res">
      <h2>{{ [res.make, res.model, res.year].filter(Boolean).join(' ') || 'Машина' }}</h2>
      <VinSelection :vin="res.vin" />
      <div class="grid">
        <div class="card stack">
          <h3>На что смотреть</h3>
          <ul v-if="res.make_tips.length" class="list tips"><li v-for="t in res.make_tips" :key="t"><b>{{ t }}</b></li></ul>
          <ul class="list"><li v-for="t in res.general" :key="t">{{ t }}</li></ul>
        </div>
        <div class="stack">
          <div class="card stack">
            <h3>Отзывные кампании</h3>
            <p v-if="!res.recalls.length" class="muted">Не нашли кампаний для этой машины.</p>
            <div v-for="r in res.recalls" :key="r.id" class="stack">
              <b>{{ r.title }}</b><span>{{ r.description }}</span>
              <span v-if="r.demo" class="badge demo">демо-данные</span>
            </div>
            <p class="muted small">Если кампания есть, а продавец о ней не знает, работы у дилера бесплатные.</p>
          </div>
          <div class="card stack">
            <h3>Обслуживание в первый год</h3>
            <p class="muted small">История ТО неизвестна, поэтому считаем от пробега. Цены — типовые для такого класса машин по нашим ценам.</p>
            <div v-for="u in res.first_year" :key="u.title" class="row"><span class="grow">{{ u.title }}<span class="muted small"> · {{ monthYear(u.due) }}</span></span><b>{{ rub(u.cost) }}</b></div>
            <div class="row tot"><span class="grow">Итого за год</span><b>{{ rub(res.first_year_total) }}</b></div>
          </div>
        </div>
      </div>
      <div class="card row rec">
        <span class="grow">Купили? Добавьте машину в гараж: напомним о ТО и отзывных кампаниях.</span>
        <NuxtLink to="/cabinet?tab=garage" class="btn">В гараж</NuxtLink>
      </div>
    </template>
  </div>
</template>

<style scoped>
h1, h2, h3, p { margin: 0; }
.lead { font-size: 17px; max-width: 760px; }
.form { display: grid; grid-template-columns: 2fr 1fr 1fr auto; gap: 12px; align-items: end; }
@media (max-width: 860px) { .form { grid-template-columns: 1fr; } }
.grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; align-items: start; }
@media (max-width: 860px) { .grid { grid-template-columns: 1fr; } }
.list { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px; }
.tips { color: var(--accent-hover); }
.tot { border-top: 1px solid var(--line); padding-top: 8px; }
.up { text-transform: uppercase; }
.rec { background: var(--rec); }
.demo { align-self: flex-start; }
.small { font-size: 13px; }
</style>
