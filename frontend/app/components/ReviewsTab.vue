<script setup lang="ts">
interface R { order_item_id: string; order_number: number; brand: string; code: string; name: string }
interface V { id: string; make: string | null; model: string | null; year: number | null; title: string | null }
const items = ref<R[]>([])
const cars = ref<V[]>([])
const open = ref<string | null>(null)
const form = reactive({ rating: 5, text: '', vehicle_id: '' })
const error = ref('')
const done = ref('')
const photoFor = ref<{ id: string; label: string } | null>(null)
const photoMsg = ref('')
async function upload(ev: Event) {
  const file = (ev.target as HTMLInputElement).files?.[0]
  if (!file || !photoFor.value) return
  photoMsg.value = ''
  const fd = new FormData()
  fd.append('file', file)
  try {
    await $fetch(`/api/reviews/${photoFor.value.id}/photo`, { method: 'POST', body: fd, credentials: 'include' })
    photoMsg.value = 'Фото добавлено, баллы начислены. Спасибо!'
    photoFor.value = null
  } catch (e: any) { photoMsg.value = e?.data?.detail || 'Не получилось загрузить фото' }
}
async function load() {
  items.value = await api<R[]>('/reviews/mine/reviewable')
  cars.value = await api<V[]>('/garage').catch(() => [])
}
onMounted(load)
function start(r: R) {
  open.value = r.order_item_id
  Object.assign(form, { rating: 5, text: '', vehicle_id: cars.value.length === 1 ? cars.value[0]!.id : '' })
  error.value = ''
}
async function send(r: R) {
  error.value = ''
  try {
    const rv = await api<{ id: string }>('/reviews', { method: 'POST', body: { order_item_id: r.order_item_id, rating: form.rating, text: form.text, vehicle_id: form.vehicle_id || null } })
    done.value = `Спасибо! Отзыв о ${r.brand} ${r.code} опубликован, баллы начислены.`
    photoFor.value = { id: rv.id, label: `${r.brand} ${r.code}` }
    open.value = null
    await load()
  } catch (e: any) { error.value = e.message }
}
const carLabel = (v: V) => v.title || [v.make, v.model, v.year].filter(Boolean).join(' ')
</script>

<template>
  <div class="stack">
    <p class="muted">Расскажите, как деталь показала себя на вашей машине. Отзывы видят все покупатели в поиске, рядом с брендом.</p>
    <p v-if="done" class="ok">{{ done }}</p>
    <div v-if="photoFor" class="card row photo">
      <span class="grow">Добавьте фото {{ photoFor.label }} на машине или в коробке: ещё баллы за пару секунд.</span>
      <label class="btn btn-sm">Выбрать фото<input type="file" accept="image/jpeg,image/png" hidden @change="upload" /></label>
    </div>
    <p v-if="photoMsg" class="muted">{{ photoMsg }}</p>
    <div v-if="!items.length" class="card muted">Здесь появятся детали из полученных заказов.</div>
    <div v-for="r in items" :key="r.order_item_id" class="card stack">
      <div class="row">
        <div class="grow"><b>{{ r.brand }} {{ r.code }}</b><div class="muted small">{{ r.name }} · заказ №{{ r.order_number }}</div></div>
        <button v-if="open !== r.order_item_id" class="btn btn-ghost btn-sm" @click="start(r)">Оставить отзыв</button>
      </div>
      <form v-if="open === r.order_item_id" class="stack" @submit.prevent="send(r)">
        <div class="stars" role="radiogroup" aria-label="Оценка">
          <button v-for="n in 5" :key="n" type="button" class="star" :class="{ on: n <= form.rating }" :aria-label="`${n} из 5`" @click="form.rating = n">★</button>
        </div>
        <label v-if="cars.length" class="field">На какой машине
          <select v-model="form.vehicle_id" class="input"><option value="">Не указывать</option><option v-for="v in cars" :key="v.id" :value="v.id">{{ carLabel(v) }}</option></select>
        </label>
        <textarea v-model="form.text" class="input ta" minlength="10" maxlength="2000" required placeholder="Подошла ли деталь, как ходит, что с качеством" />
        <div class="row"><button class="btn">Опубликовать</button><button type="button" class="btn btn-ghost" @click="open = null">Отмена</button></div>
        <p v-if="error" class="error">{{ error }}</p>
      </form>
    </div>
  </div>
</template>

<style scoped>
p { margin: 0; }
.small { font-size: 13px; }
.photo { background: var(--rec); }
.stars { display: flex; gap: 4px; }
.star { background: none; border: 0; font-size: 28px; color: var(--line); cursor: pointer; padding: 0; line-height: 1; }
.star.on { color: var(--accent); }
.ta { min-height: 96px; padding-top: 10px; resize: vertical; font: inherit; }
</style>
