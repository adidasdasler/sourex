<script setup lang="ts">
const props = defineProps<{ initial?: string; big?: boolean }>()
const code = ref(props.initial || '')
const candidates = ref<string[]>([])
const heard = ref('')
const msg = ref('')
const listening = ref(false)
const photoOn = ref(false)
const voiceOn = ref(false)
const fileEl = ref<HTMLInputElement | null>(null)

onMounted(async () => {
  const w = window as any
  voiceOn.value = !!(w.SpeechRecognition || w.webkitSpeechRecognition)
  photoOn.value = (await api<{ photo: boolean }>('/recognize/status').catch(() => ({ photo: false }))).photo
})

async function go(c = code.value.trim()) {
  if (c.length < 2) return
  candidates.value = []
  await navigateTo({ path: '/search', query: { code: c } })
}

async function useCandidates(r: { text: string; candidates: string[] }) {
  heard.value = r.text
  candidates.value = r.candidates
  if (!r.candidates.length) msg.value = 'Не нашли артикул. Попробуйте ещё раз или введите вручную.'
  else if (r.candidates.length === 1) { code.value = r.candidates[0]!; await go() }
}

function voice() {
  const w = window as any
  const R = w.SpeechRecognition || w.webkitSpeechRecognition
  const rec = new R()
  rec.lang = 'ru-RU'
  rec.interimResults = false
  msg.value = ''
  candidates.value = []
  listening.value = true
  rec.onresult = async (e: any) => {
    const text = e.results[0][0].transcript as string
    try { await useCandidates(await api('/recognize/text', { method: 'POST', body: { text } })) } catch (err: any) { msg.value = err.message }
  }
  rec.onerror = () => { msg.value = 'Не расслышали. Проверьте доступ к микрофону.' }
  rec.onend = () => { listening.value = false }
  rec.start()
}

async function photo(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  msg.value = 'Распознаём…'
  candidates.value = []
  const fd = new FormData()
  fd.append('file', f)
  try {
    const r = await api<{ text: string; candidates: string[] }>('/recognize/photo', { method: 'POST', body: fd })
    msg.value = ''
    await useCandidates(r)
  } catch (err: any) { msg.value = err.message }
  if (fileEl.value) fileEl.value.value = ''
}
</script>

<template>
  <div class="stack sbw">
    <form class="sb" :class="{ big }" @submit.prevent="go()">
      <input v-model="code" class="input" placeholder="Артикул, например OC90 или GDB3332" aria-label="Артикул" />
      <button v-if="voiceOn" type="button" class="btn btn-ghost ico" :class="{ live: listening }" :aria-label="listening ? 'Слушаю' : 'Сказать артикул'" title="Сказать артикул" @click="voice">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="3" width="6" height="12" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></svg>
      </button>
      <label v-if="photoOn" class="btn btn-ghost ico" title="Сфотографировать деталь или шильдик" aria-label="Найти по фото">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 8h3l2-3h6l2 3h3v11H4z" /><circle cx="12" cy="13" r="3.5" /></svg>
        <input ref="fileEl" type="file" accept="image/jpeg,image/png" capture="environment" hidden @change="photo" />
      </label>
      <button class="btn" type="submit">Найти</button>
    </form>
    <div v-if="candidates.length > 1" class="row cand">
      <span class="muted">{{ heard ? 'Похоже на артикул:' : '' }}</span>
      <button v-for="c in candidates" :key="c" type="button" class="btn btn-ghost btn-sm" @click="code = c; go(c)">{{ c }}</button>
    </div>
    <p v-if="listening" class="muted">Говорите артикул, например «О-Цэ девяносто»…</p>
    <p v-else-if="msg" class="muted">{{ msg }}</p>
  </div>
</template>

<style scoped>
.sbw { gap: 8px; }
.sb { display: flex; gap: 8px; flex-wrap: wrap; }
.sb .input { flex: 1 1 260px; }
.big .input, .big .btn { height: 52px; }
.ico { padding: 0 12px; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; }
.big .ico { width: 52px; }
.live { color: var(--accent); border-color: var(--accent); }
.cand { gap: 6px; }
p { margin: 0; }
</style>
