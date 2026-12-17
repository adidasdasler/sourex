<script setup lang="ts">
definePageMeta({ middleware: 'auth' })
interface C { id: string; name: string; phone: string | null; note: string | null; vehicles: number }
interface FV { id: string; label: string; client: string | null; mileage_km: number | null; due: number; soon: number; spent: number; orders: number; by_month: Record<string, number> }
interface Fleet { months: string[]; vehicles: FV[]; total: number; unassigned: number }
const { profile, biz, load: loadBiz } = useBusiness()
const route = useRoute()
const tab = ref((route.query.tab as string) || 'fleet')
const clients = ref<C[]>([])
const fleet = ref<Fleet | null>(null)
const error = ref('')
const saved = ref(false)
const pf = reactive({ kind: 'service', company_name: '', phone: '', markup_percent: 20 })
const nc = reactive({ name: '', phone: '', note: '' })
const nv = reactive({ title: '', vin: '', mileage_km: '', client_id: '' })

async function loadAll() {
  if (!biz.value) return
  ;[clients.value, fleet.value] = await Promise.all([api<C[]>('/business/clients'), api<Fleet>('/business/fleet')])
}
onMounted(async () => {
  await loadBiz()
  if (profile.value) Object.assign(pf, { kind: profile.value.kind, company_name: profile.value.company_name, phone: profile.value.phone || '', markup_percent: profile.value.markup_percent })
  await loadAll()
})
async function saveProfile() {
  error.value = ''
  saved.value = false
  try {
    profile.value = await api('/business/profile', { method: 'PUT', body: { ...pf, phone: pf.phone || null } })
    saved.value = true
  } catch (e: any) { error.value = e.message }
}
async function addClient() {
  error.value = ''
  try {
    await api('/business/clients', { method: 'POST', body: { name: nc.name, phone: nc.phone || null, note: nc.note || null } })
    Object.assign(nc, { name: '', phone: '', note: '' })
    await loadAll()
  } catch (e: any) { error.value = e.message }
}
async function removeClient(c: C) {
  if (!window.confirm(`Удалить клиента ${c.name}? Машины останутся в гараже.`)) return
  await api(`/business/clients/${c.id}`, { method: 'DELETE' })
  await loadAll()
}
async function addVehicle() {
  error.value = ''
  try {
    await api('/garage', { method: 'POST', body: { title: nv.title || null, vin: nv.vin || null, mileage_km: nv.mileage_km ? Number(nv.mileage_km) : null, client_id: nv.client_id || null } })
    Object.assign(nv, { title: '', vin: '', mileage_km: '', client_id: '' })
    await loadAll()
  } catch (e: any) { error.value = e.message }
}
const monthName = (k: string) => new Date(Number(k.slice(0, 4)), Number(k.slice(5)) - 1, 1).toLocaleDateString('ru-RU', { month: 'short' }).replace('.', '')
const k = (n: number) => (n ? (n >= 1000 ? `${(n / 1000).toLocaleString('ru-RU', { maximumFractionDigits: 1 })} тыс` : String(n)) : '—')
</script>

<template>
  <div class="container section stack">
    <h1>{{ biz ? profile?.company_name : 'Sourex для бизнеса' }}</h1>

    <div v-if="!biz" class="card stack promo">
      <p>Бизнес-тариф для автосервисов, частных мастеров, таксопарков и перекупов: база клиентов, все машины и расходы по ним в одном месте, сметы клиентам со своей наценкой и бесплатный подбор под ключ.</p>
      <div><NuxtLink to="/tariffs#business" class="btn">Посмотреть бизнес-тарифы</NuxtLink></div>
    </div>

    <template v-else>
      <div class="tabs">
        <button v-for="[id, label] in [['fleet', 'Машины и расходы'], ['clients', 'Клиенты'], ['stock', 'Склад'], ['export', 'Бухгалтерия'], ['profile', 'Настройки']]" :key="id" class="tab" :class="{ active: tab === id }" @click="tab = id!">{{ label }}</button>
      </div>
      <p v-if="error" class="error">{{ error }}</p>

      <template v-if="tab === 'fleet' && fleet">
        <div class="kpis">
          <div class="card kpi"><span class="muted">Машин</span><b>{{ fleet.vehicles.length }}</b></div>
          <div class="card kpi" :class="{ hot: fleet.vehicles.some((v) => v.due) }"><span class="muted">Пора на ТО</span><b>{{ fleet.vehicles.filter((v) => v.due).length }}</b><span class="muted small">ещё {{ fleet.vehicles.filter((v) => !v.due && v.soon).length }} скоро</span></div>
          <div class="card kpi"><span class="muted">Запчасти за {{ fleet.months.length }} мес.</span><b>{{ rub(fleet.total) }}</b><span v-if="fleet.unassigned" class="muted small">из них {{ rub(fleet.unassigned) }} без привязки к машине</span></div>
        </div>
        <div class="table-wrap">
          <table class="table fleet">
            <thead><tr><th>Машина</th><th class="num">Пробег</th><th>ТО</th><th v-for="m in fleet.months" :key="m" class="num">{{ monthName(m) }}</th><th class="num">Итого</th></tr></thead>
            <tbody>
              <tr v-for="v in fleet.vehicles" :key="v.id">
                <td><NuxtLink :to="`/garage/${v.id}`"><b>{{ v.label }}</b></NuxtLink><div v-if="v.client" class="muted small">{{ v.client }}</div></td>
                <td class="num">{{ v.mileage_km ? `${v.mileage_km.toLocaleString('ru-RU')} км` : '—' }}</td>
                <td><span v-if="v.due" class="badge badge-accent">Пора: {{ v.due }}</span><span v-else-if="v.soon" class="badge badge-warn">Скоро: {{ v.soon }}</span><span v-else class="badge badge-good">В норме</span></td>
                <td v-for="m in fleet.months" :key="m" class="num muted">{{ k(v.by_month[m] || 0) }}</td>
                <td class="num"><b>{{ rub(v.spent) }}</b></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="muted small">Чтобы расходы попадали на машину, выбирайте её при оформлении заказа.</p>
        <form class="card row" @submit.prevent="addVehicle">
          <input v-model="nv.title" class="input grow" placeholder="Название, например «Солярис 017»" maxlength="120" required />
          <input v-model="nv.vin" class="input grow" placeholder="VIN (необязательно)" maxlength="17" />
          <input v-model="nv.mileage_km" class="input w140" placeholder="Пробег, км" inputmode="numeric" />
          <select v-model="nv.client_id" class="input w200"><option value="">Без клиента</option><option v-for="c in clients" :key="c.id" :value="c.id">{{ c.name }}</option></select>
          <button class="btn btn-dark">Добавить машину</button>
        </form>
      </template>

      <template v-else-if="tab === 'clients'">
        <div v-if="!clients.length" class="card muted">Клиентов пока нет.</div>
        <div v-else class="table-wrap">
          <table class="table">
            <tbody>
              <tr v-for="c in clients" :key="c.id">
                <td><b>{{ c.name }}</b><div class="muted small">{{ c.phone }}<template v-if="c.note"> · {{ c.note }}</template></div></td>
                <td class="num">{{ c.vehicles }} маш.</td>
                <td class="num"><button class="btn btn-ghost btn-sm" @click="removeClient(c)">Удалить</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <form class="card row" @submit.prevent="addClient">
          <input v-model="nc.name" class="input grow" :placeholder="profile?.kind === 'fleet' ? 'Водитель' : 'Имя клиента'" required maxlength="120" />
          <input v-model="nc.phone" class="input w200" placeholder="Телефон" maxlength="20" />
          <input v-model="nc.note" class="input grow" placeholder="Заметка" maxlength="500" />
          <button class="btn btn-dark">Добавить</button>
        </form>
      </template>

      <StockTab v-else-if="tab === 'stock'" />
      <ExportCard v-else-if="tab === 'export'" />
      <form v-else-if="tab === 'profile'" class="card stack pf" @submit.prevent="saveProfile">
        <label class="field">Кто вы<select v-model="pf.kind" class="input"><option v-for="(t, key) in profile?.kinds" :key="key" :value="key">{{ t }}</option></select></label>
        <label class="field">Название для клиентов<input v-model="pf.company_name" class="input" required minlength="2" maxlength="120" /></label>
        <label class="field">Телефон<input v-model="pf.phone" class="input" maxlength="20" /></label>
        <label class="field">Наценка в сметах для клиентов, %<input v-model.number="pf.markup_percent" type="number" min="0" max="300" class="input" /></label>
        <p class="muted small">Клиент увидит в смете ваши цены с наценкой и название сервиса. Оптовые цены видите только вы.</p>
        <div><button class="btn">Сохранить</button></div>
        <p v-if="saved" class="ok">Сохранено</p>
      </form>
    </template>
  </div>
</template>

<style scoped>
h1, p { margin: 0; }
.small { font-size: 13px; }
.promo { max-width: 760px; font-size: 17px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
.kpi { display: flex; flex-direction: column; gap: 4px; }
.kpi b { font-size: 26px; }
.kpi.hot { border-color: var(--accent); }
.fleet td, .fleet th { padding: 10px 10px; }
.w140 { width: 140px; }
.w200 { width: 200px; }
.pf { max-width: 520px; }
</style>
