<script setup lang="ts">
interface Tg { enabled: boolean; linked: boolean; url: string | null }
interface Push { enabled: boolean; public_key: string | null }
const tg = ref<Tg | null>(null)
const push = ref<Push | null>(null)
const pushOn = ref(false)
const pushSupported = ref(false)
const msg = ref('')
onMounted(async () => {
  ;[tg.value, push.value] = await Promise.all([api<Tg>('/telegram/link').catch(() => null), api<Push>('/push/key').catch(() => null)])
  pushSupported.value = 'serviceWorker' in navigator && 'PushManager' in window
  if (pushSupported.value) {
    const reg = await navigator.serviceWorker.getRegistration()
    pushOn.value = !!(await reg?.pushManager.getSubscription())
  }
})
async function unlinkTg() {
  await api('/telegram/link', { method: 'DELETE' })
  tg.value = await api<Tg>('/telegram/link')
}
function key(b64: string) {
  const pad = '='.repeat((4 - (b64.length % 4)) % 4)
  const raw = atob((b64 + pad).replace(/-/g, '+').replace(/_/g, '/'))
  return Uint8Array.from(raw, (c) => c.charCodeAt(0))
}
async function enablePush() {
  msg.value = ''
  try {
    if ((await Notification.requestPermission()) !== 'granted') { msg.value = 'Уведомления запрещены в настройках браузера.'; return }
    const reg = await navigator.serviceWorker.ready
    const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key(push.value!.public_key!) as BufferSource })
    await api('/push/subscribe', { method: 'POST', body: sub.toJSON() })
    pushOn.value = true
  } catch (e: any) { msg.value = e.message || 'Не получилось включить уведомления' }
}
async function disablePush() {
  const reg = await navigator.serviceWorker.getRegistration()
  const sub = await reg?.pushManager.getSubscription()
  if (sub) {
    await api('/push/unsubscribe', { method: 'POST', body: { endpoint: sub.endpoint } })
    await sub.unsubscribe()
  }
  pushOn.value = false
}
</script>

<template>
  <div class="card stack ch">
    <h3>Куда присылать уведомления</h3>
    <p class="muted">О снижении цены, ТО, заказах и подборе. На почту приходят всегда.</p>
    <div class="row line">
      <div class="grow"><b>Telegram</b><div class="muted small">Ещё бот подскажет цену: пришлите ему артикул.</div></div>
      <template v-if="tg?.linked">
        <span class="badge badge-good">Подключён</span>
        <button class="btn btn-ghost btn-sm" @click="unlinkTg">Отключить</button>
      </template>
      <a v-else-if="tg?.enabled && tg.url" :href="tg.url" target="_blank" rel="noopener" class="btn btn-dark btn-sm">Подключить</a>
      <span v-else class="muted small">Скоро</span>
    </div>
    <div class="row line">
      <div class="grow"><b>Уведомления на телефоне</b><div class="muted small">Установите Sourex на главный экран: «Поделиться» → «На экран „Домой“».</div></div>
      <template v-if="push?.enabled && pushSupported">
        <button v-if="pushOn" class="btn btn-ghost btn-sm" @click="disablePush">Выключить</button>
        <button v-else class="btn btn-dark btn-sm" @click="enablePush">Включить</button>
      </template>
      <span v-else class="muted small">{{ pushSupported ? 'Скоро' : 'Браузер не поддерживает' }}</span>
    </div>
    <p v-if="msg" class="error">{{ msg }}</p>
  </div>
</template>

<style scoped>
h3, p { margin: 0; }
.small { font-size: 13px; }
.line { border-top: 1px solid var(--line); padding-top: 12px; }
.ch { max-width: 640px; }
</style>
