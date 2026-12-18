<script setup lang="ts">
interface Vehicle {
  id: string; vin: string | null; make: string | null; model: string | null
  year: number | null; engine: string | null; title: string | null; comment: string | null; mileage_km: number | null
}
const list = ref<Vehicle[]>([])
const form = reactive({ vin: '', title: '', make: '', model: '', year: '', mileage_km: '' })
const error = ref('')
const busy = ref(false)

async function load() {
  list.value = await api<Vehicle[]>('/garage')
}
onMounted(load)

async function add() {
  error.value = ''
  busy.value = true
  const body: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(form)) if (String(v).trim()) body[k] = k === 'year' || k === 'mileage_km' ? Number(v) : String(v).trim()
  try {
    await api('/garage', { method: 'POST', body })
    Object.assign(form, { vin: '', title: '', make: '', model: '', year: '', mileage_km: '' })
    await load()
  } catch (e: any) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

async function remove(v: Vehicle) {
  if (!window.confirm(`Удалить ${v.title || v.make || 'машину'} из гаража?`)) return
  await api(`/garage/${v.id}`, { method: 'DELETE' })
  await load()
}
</script>

<template>
  <div class="stack">
    <div v-if="!list.length" class="muted">В гараже пока пусто.</div>
    <div class="cars">
      <div v-for="v in list" :key="v.id" class="card car">
        <b>{{ v.title || [v.make, v.model].filter(Boolean).join(' ') || 'Машина' }}</b>
        <div class="muted">{{ [v.make, v.model, v.year].filter(Boolean).join(' · ') }}</div>
        <div v-if="v.vin" class="vin">{{ v.vin }}</div>
        <VinSelection v-if="v.vin" :vin="v.vin" :vehicle-id="v.id" />
        <div v-if="v.mileage_km != null" class="muted">Пробег {{ v.mileage_km.toLocaleString('ru-RU') }} км</div>
        <div class="row">
          <NuxtLink :to="`/garage/${v.id}`" class="btn btn-dark btn-sm">Сервисная книжка</NuxtLink>
          <button class="btn btn-ghost btn-sm" @click="remove(v)">Удалить</button>
        </div>
      </div>
    </div>
    <form class="card stack" @submit.prevent="add">
      <h3>Добавить машину</h3>
      <p class="muted">Укажите VIN: марку и год определим сами.</p>
      <div class="fields">
        <label class="field">VIN<input v-model="form.vin" class="input" maxlength="17" placeholder="XTA219170K0123456" /></label>
        <label class="field">Название<input v-model="form.title" class="input" placeholder="Моя Гранта" /></label>
        <label class="field">Марка<input v-model="form.make" class="input" /></label>
        <label class="field">Модель<input v-model="form.model" class="input" /></label>
        <label class="field">Год<input v-model="form.year" class="input" inputmode="numeric" maxlength="4" /></label>
        <label class="field">Пробег, км<input v-model="form.mileage_km" class="input" inputmode="numeric" maxlength="7" /></label>
      </div>
      <div><button class="btn" :disabled="busy">Добавить</button></div>
      <p v-if="error" class="error">{{ error }}</p>
    </form>
  </div>
</template>

<style scoped>
.cars { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; }
.car { display: flex; flex-direction: column; gap: 6px; align-items: flex-start; }
.vin { font-family: ui-monospace, monospace; font-size: 14px; }
.fields { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 12px; }
p { margin: 0; }
</style>
