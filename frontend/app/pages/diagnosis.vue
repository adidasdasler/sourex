<script setup lang="ts">
interface Cause { title: string; how_often: string; parts: string[] }
interface Sym { id: string; title: string; urgency: string; advice: string; causes: Cause[] }
interface Obd { code: string; title: string; meaning: string; parts: string[]; urgency: string }
interface Res { car: string | null; found: Sym[]; obd: Obd[]; disclaimer: string; selection_text: string }
interface V { id: string; make: string | null; model: string | null; year: number | null; title: string | null }
const { user, ensureLoaded } = useAuth()
const text = ref('')
const vehicle = ref('')
const cars = ref<V[]>([])
const res = ref<Res | null>(null)
const examples = ref<string[]>([])
const obdCode = ref('')
const obd = ref<(Obd & { disclaimer: string }) | null>(null)
const error = reactive({ d: '', o: '' })
onMounted(async () => {
  await ensureLoaded()
  examples.value = (await api<{ title: string }[]>('/diagnosis/symptoms').catch(() => [])).slice(0, 6).map((s) => s.title)
  if (user.value) cars.value = await api<V[]>('/garage').catch(() => [])
})
async function diagnose() {
  error.d = ''
  try { res.value = await api<Res>('/diagnosis', { method: 'POST', body: { text: text.value, vehicle_id: vehicle.value || null } }) } catch (e: any) { error.d = e.message }
}
async function lookup() {
  error.o = ''
  obd.value = null
  try { obd.value = await api(`/obd/${encodeURIComponent(obdCode.value.trim())}`) } catch (e: any) { error.o = e.message }
}
const label = (v: V) => v.title || [v.make, v.model, v.year].filter(Boolean).join(' ')
const tone = (u: string) => (u.startsWith('не ездите') ? 'badge-bad' : u.startsWith('не затяг') ? 'badge-warn' : 'badge-good')
const toSelection = () => navigateTo({ path: '/selection', query: { text: res.value?.selection_text } })
</script>

<template>
  <div class="container section stack">
    <PageHead kicker="Диагностика" title="Что с машиной?" lead="Опишите своими словами, что слышите или чувствуете. Подскажем частые причины, какие детали обычно меняют и насколько это срочно." />
    <div class="lay">
      <form class="card stack" @submit.prevent="diagnose">
        <label v-if="cars.length" class="field">Машина
          <select v-model="vehicle" class="input"><option value="">Не указывать</option><option v-for="v in cars" :key="v.id" :value="v.id">{{ label(v) }}</option></select>
        </label>
        <textarea v-model="text" class="input ta" minlength="3" maxlength="1000" required placeholder="Например: стучит спереди справа на кочках, руль тянет вправо" />
        <div v-if="examples.length" class="chips"><button v-for="e in examples" :key="e" type="button" class="chip" @click="text = e">{{ e }}</button></div>
        <button class="btn">Подсказать причины</button>
        <p v-if="error.d" class="error">{{ error.d }}</p>
      </form>
      <form class="card stack" @submit.prevent="lookup">
        <h2>Код ошибки OBD</h2>
        <p class="muted">Код с диагностического сканера или из приложения, например P0300.</p>
        <div class="row"><input v-model="obdCode" class="input grow up" placeholder="P0300" maxlength="5" required /><button class="btn btn-dark">Расшифровать</button></div>
        <p v-if="error.o" class="error">{{ error.o }}</p>
        <div v-if="obd" class="stack">
          <div class="row"><b class="grow">{{ obd.code }}: {{ obd.title }}</b><span class="badge" :class="tone(obd.urgency)">{{ obd.urgency }}</span></div>
          <p>{{ obd.meaning }}</p>
          <p class="muted">Что обычно проверяют и меняют: {{ obd.parts.join(', ') }}</p>
        </div>
      </form>
    </div>

    <template v-if="res">
      <div v-if="!res.found.length && !res.obd.length" class="card">Не узнали описание. Попробуйте другими словами или отправьте в подбор под ключ: эксперт разберётся.</div>
      <div v-for="s in res.found" :key="s.id" class="card stack">
        <div class="row"><h3 class="grow">{{ s.title }}</h3><span class="badge" :class="tone(s.urgency)">{{ s.urgency }}</span></div>
        <p>{{ s.advice }}</p>
        <div class="causes">
          <div v-for="c in s.causes" :key="c.title" class="cause">
            <div><b>{{ c.title }}</b> <span class="muted">· {{ c.how_often }}</span></div>
            <div class="parts"><NuxtLink v-for="p in c.parts" :key="p" :to="{ path: '/search', query: { q: p } }" class="chip">{{ p }}</NuxtLink></div>
          </div>
        </div>
      </div>
      <div v-for="o in res.obd" :key="o.code" class="card"><b>{{ o.code }}: {{ o.title }}</b> — {{ o.meaning }}</div>
      <div class="card stack rec">
        <b>Не хотите разбираться сами?</b>
        <p>Эксперт по VIN подберёт точные детали и пришлёт готовую корзину.</p>
        <div><button class="btn" @click="toSelection">Отправить в подбор под ключ</button></div>
      </div>
      <p class="muted small">{{ res.disclaimer }}</p>
    </template>
  </div>
</template>

<style scoped>
h1, h2, h3, p { margin: 0; }
.lead { font-size: 17px; max-width: 760px; }
.lay { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 16px; align-items: start; }
@media (max-width: 860px) { .lay { grid-template-columns: 1fr; } }
.ta { min-height: 90px; padding-top: 10px; resize: vertical; font: inherit; }
.chips, .parts { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { border: 1px solid var(--line); background: var(--soft); border-radius: 14px; padding: 4px 10px; font: inherit; font-size: 13px; cursor: pointer; color: var(--ink); text-decoration: none; }
.causes { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px 20px; }
.cause { display: flex; flex-direction: column; gap: 6px; border-left: 3px solid var(--line); padding-left: 10px; }
.up { text-transform: uppercase; }
.rec { background: var(--rec); }
.small { font-size: 13px; }
</style>
