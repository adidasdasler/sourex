<script setup lang="ts">
const { sub, refresh } = useAuth()
const days = ref(14)
const error = ref('')
const busy = ref(false)

async function call(path: string, body?: unknown) {
  error.value = ''
  busy.value = true
  try {
    await api(path, { method: 'POST', body })
    await refresh()
  } catch (e: any) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
const freeze = () => call('/subscriptions/freeze', { days: days.value })
const unfreeze = () => call('/subscriptions/unfreeze')
</script>

<template>
  <div class="card stack">
    <template v-if="sub?.frozen_until">
      <div><span class="badge badge-warn">На паузе</span></div>
      <p>Подписка заморожена до <b>{{ date(sub.frozen_until) }}</b>. Оплаченные дни сохранены, после паузы они продолжатся до <b>{{ date(sub.paid_until) }}</b></p>
      <div><button class="btn btn-dark" :disabled="busy" @click="unfreeze">Снять с паузы сейчас</button></div>
    </template>
    <template v-else-if="sub?.active">
      <div><span class="badge badge-good">Активна</span></div>
      <p>Оптовые цены открыты до <b>{{ date(sub.paid_until || sub.active_until) }}</b></p>
      <div><NuxtLink to="/tariffs" class="btn btn-dark">Продлить</NuxtLink></div>
      <details class="fr">
        <summary>Уезжаете или машина в ремонте? Поставьте подписку на паузу</summary>
        <div class="stack pad">
          <p class="muted">От 7 до 30 дней за раз, до 60 дней в году, на тарифах от месяца. Дни паузы добавятся к концу подписки.</p>
          <div class="row">
            <select v-model.number="days" class="input sel" aria-label="Сколько дней">
              <option v-for="d in [7, 14, 21, 30]" :key="d" :value="d">{{ d }} дней</option>
            </select>
            <button class="btn btn-ghost" :disabled="busy" @click="freeze">Заморозить</button>
          </div>
        </div>
      </details>
    </template>
    <template v-else>
      <p>Подписки нет, поэтому цены в каталоге скрыты.</p>
      <div><NuxtLink to="/tariffs" class="btn">Открыть оптовые цены</NuxtLink></div>
    </template>
    <p v-if="error" class="error">{{ error }}</p>
  </div>
</template>

<style scoped>
p { margin: 0; }
.fr summary { cursor: pointer; font-weight: 600; color: var(--link); }
.pad { padding-top: 10px; }
.sel { width: 140px; }
</style>
