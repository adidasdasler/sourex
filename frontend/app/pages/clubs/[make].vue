<script setup lang="ts">
interface Post { id: string; author: string; text: string; created_at: string }
interface Gb { id: string; brand: string; code: string; title: string; note: string | null; target_qty: number; joined_qty: number; participants: number; my_qty: number; deadline: string; status: string }
interface Top { brand: string; code: string; name: string; buyers: number }
interface Club { make: string; members: number; is_member: boolean; posts: Post[]; top_parts: Top[]; group_buys: Gb[] }
const route = useRoute()
const make = route.params.make as string
const { user, ensureLoaded } = useAuth()
const club = ref<Club | null>(null)
const text = ref('')
const qty = reactive<Record<string, number>>({})
const error = ref('')
async function load() {
  club.value = await api<Club>(`/clubs/${encodeURIComponent(make)}`)
  for (const g of club.value.group_buys) qty[g.id] = g.my_qty || 1
}
onMounted(async () => { await ensureLoaded(); await load() })
const title = computed(() => make.charAt(0).toUpperCase() + make.slice(1))
async function post() {
  error.value = ''
  try { await api(`/clubs/${encodeURIComponent(make)}/posts`, { method: 'POST', body: { text: text.value } }); text.value = ''; await load() } catch (e: any) { error.value = e.message }
}
async function join(g: Gb, n: number) {
  if (!user.value) return navigateTo({ path: '/login', query: { next: route.fullPath } })
  error.value = ''
  try { await api(`/group-buys/${g.id}/join`, { method: 'POST', body: { qty: n } }); await load() } catch (e: any) { error.value = e.message }
}
const pct = (g: Gb) => Math.min(100, Math.round((g.joined_qty / g.target_qty) * 100))
</script>

<template>
  <div v-if="club" class="container section stack">
    <NuxtLink to="/clubs" class="muted">← Все клубы</NuxtLink>
    <h1>Клуб {{ title }}</h1>
    <p class="muted">{{ club.members }} в клубе<span v-if="club.is_member"> · вы участник</span></p>
    <p v-if="error" class="error">{{ error }}</p>
    <div class="lay">
      <div class="stack">
        <template v-if="club.group_buys.length">
          <h2>Совместные закупки</h2>
          <div v-for="g in club.group_buys" :key="g.id" class="card stack">
            <div class="row"><b class="grow">{{ g.title }}</b><span class="muted small">до {{ shortDate(g.deadline) }}</span></div>
            <span class="muted">{{ g.brand }} {{ g.code }}</span>
            <p v-if="g.note">{{ g.note }}</p>
            <div class="bar" role="progressbar" :aria-valuenow="pct(g)" aria-valuemin="0" aria-valuemax="100"><div :style="{ width: pct(g) + '%' }" /></div>
            <span class="small">Набрано {{ g.joined_qty }} из {{ g.target_qty }} шт., участников: {{ g.participants }}</span>
            <div class="row">
              <input v-model.number="qty[g.id]" type="number" min="1" max="100" class="input qty" aria-label="Количество" />
              <button class="btn btn-sm" @click="join(g, qty[g.id] || 1)">{{ g.my_qty ? 'Изменить' : 'Участвую' }}</button>
              <button v-if="g.my_qty" class="btn btn-ghost btn-sm" @click="join(g, 0)">Выйти</button>
              <span v-if="g.my_qty" class="ok small">вы записаны на {{ g.my_qty }} шт.</span>
            </div>
          </div>
        </template>
        <h2>Обсуждение</h2>
        <form v-if="club.is_member" class="card stack" @submit.prevent="post">
          <textarea v-model="text" class="input ta" minlength="3" maxlength="2000" required placeholder="Совет, вопрос или находка для владельцев" />
          <div><button class="btn">Написать</button></div>
        </form>
        <p v-else class="card muted">Писать могут владельцы {{ title }}. <NuxtLink to="/cabinet?tab=garage">Добавьте машину в гараж</NuxtLink>, чтобы вступить.</p>
        <div v-for="p in club.posts" :key="p.id" class="card stack">
          <span class="muted small"><b>{{ p.author }}</b> · {{ date(p.created_at) }}</span>
          <p class="pre">{{ p.text }}</p>
        </div>
        <p v-if="!club.posts.length" class="muted">Пока никто не написал. Будьте первым.</p>
      </div>
      <aside class="card stack">
        <h3>Что берут для {{ title }}</h3>
        <p v-if="!club.top_parts.length" class="muted small">Покажем, когда в клубе наберётся больше заказов.</p>
        <NuxtLink v-for="t in club.top_parts" :key="t.brand + t.code" :to="{ path: '/search', query: { q: t.code } }" class="top">
          <b>{{ t.brand }} {{ t.code }}</b><span class="muted small">{{ t.name }} · брали {{ t.buyers }}</span>
        </NuxtLink>
      </aside>
    </div>
  </div>
</template>

<style scoped>
h1, h2, h3, p { margin: 0; }
.lay { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 16px; align-items: start; }
@media (max-width: 860px) { .lay { grid-template-columns: 1fr; } }
.ta { min-height: 80px; padding-top: 10px; resize: vertical; font: inherit; }
.bar { height: 8px; background: var(--soft); border-radius: 4px; overflow: hidden; }
.bar div { height: 100%; background: var(--accent); border-radius: 4px; }
.qty { width: 80px; }
.top { display: flex; flex-direction: column; text-decoration: none; color: var(--ink); }
.pre { white-space: pre-wrap; }
.small { font-size: 13px; }
</style>
