<script setup lang="ts">
interface P { balance: number; history: { delta: number; reason: string; created_at: string }[]; for_review: number; for_photo: number }
const { refresh } = useAuth()
const p = ref<P | null>(null)
const tariffs = ref<{ code: string; title: string; price: number; hours: number; kind?: string }[]>([])
const msg = reactive({ ok: '', err: '' })
async function load() {
  p.value = await api<P>('/points')
  tariffs.value = (await api<typeof tariffs.value>('/tariffs').catch(() => [])).filter((t) => t.kind !== 'business' && t.hours >= 720)
}
onMounted(load)
async function redeem(code: string) {
  msg.ok = msg.err = ''
  try {
    const r = await api<{ ends_at: string }>('/points/redeem', { method: 'POST', body: { tariff: code } })
    msg.ok = `Оплачено баллами. Подписка до ${date(r.ends_at)}.`
    await Promise.all([load(), refresh()])
  } catch (e: any) { msg.err = e.message }
}
</script>

<template>
  <div v-if="p" class="card stack">
    <div class="row"><h3 class="grow">Баллы</h3><b class="bal">{{ p.balance }}</b></div>
    <p class="muted small">{{ p.for_review }} баллов за отзыв о детали и ещё {{ p.for_photo }} за фото. 1 балл = 1 ₽ при оплате подписки.</p>
    <div class="row">
      <button v-for="t in tariffs" :key="t.code" class="btn btn-sm" :class="p.balance >= t.price ? '' : 'btn-ghost'" :disabled="p.balance < t.price" @click="redeem(t.code)">{{ t.title }} за {{ t.price }}</button>
    </div>
    <p v-if="msg.ok" class="ok">{{ msg.ok }}</p>
    <p v-if="msg.err" class="error">{{ msg.err }}</p>
    <div v-for="h in p.history.slice(0, 5)" :key="h.created_at + h.reason" class="row small">
      <span class="grow">{{ h.reason }}</span><b :class="h.delta > 0 ? 'ok' : ''">{{ h.delta > 0 ? '+' : '' }}{{ h.delta }}</b>
    </div>
    <NuxtLink to="/cabinet?tab=reviews" class="small">Оставить отзыв и получить баллы</NuxtLink>
  </div>
</template>

<style scoped>
h3, p { margin: 0; }
.bal { font-size: 24px; }
.small { font-size: 13px; }
</style>
