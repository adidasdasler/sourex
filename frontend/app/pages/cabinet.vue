<script setup lang="ts">
definePageMeta({ middleware: 'auth' })

const { user, sub, refresh } = useAuth()
const route = useRoute()
const tab = ref((route.query.tab as string) || 'subscription')
watch(tab, (t) => navigateTo({ query: { tab: t } }, { replace: true }))

const profile = reactive({ name: user.value?.name || '', phone: user.value?.phone || '' })
const saved = ref(false)
const error = ref('')

async function save() {
  error.value = ''
  saved.value = false
  try {
    await api('/me', { method: 'PATCH', body: { name: profile.name || null, phone: profile.phone || null } })
    await refresh()
    saved.value = true
  } catch (e: any) {
    error.value = e.message
  }
}
</script>

<template>
  <div class="container section stack">
    <h1>Кабинет</h1>
    <div class="tabs">
      <button v-for="[id, label] in [['subscription', 'Подписка'], ['garage', 'Гараж'], ['profile', 'Профиль']]" :key="id" class="tab" :class="{ active: tab === id }" @click="tab = id!">
        {{ label }}
      </button>
    </div>

    <div v-if="tab === 'subscription'" class="card stack">
      <template v-if="sub?.active">
        <div><span class="badge badge-good">Активна</span></div>
        <p>Оптовые цены открыты до <b>{{ date(sub.active_until) }}</b>.</p>
        <div><NuxtLink to="/tariffs" class="btn btn-dark">Продлить</NuxtLink></div>
      </template>
      <template v-else>
        <p>Подписки нет, поэтому цены в каталоге скрыты.</p>
        <div><NuxtLink to="/tariffs" class="btn">Открыть оптовые цены</NuxtLink></div>
      </template>
    </div>

    <GarageTab v-else-if="tab === 'garage'" />

    <form v-else class="card stack profile" @submit.prevent="save">
      <label class="field">Почта<input class="input" :value="user?.email" disabled /></label>
      <label class="field">Имя<input v-model="profile.name" class="input" maxlength="120" /></label>
      <label class="field">Телефон<input v-model="profile.phone" class="input" placeholder="+79991234567" /></label>
      <div><button class="btn">Сохранить</button></div>
      <p v-if="saved" class="ok">Сохранено</p>
      <p v-if="error" class="error">{{ error }}</p>
    </form>
  </div>
</template>

<style scoped>
p { margin: 0; }
.profile { max-width: 480px; }
</style>
