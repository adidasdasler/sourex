<script setup lang="ts">
const route = useRoute()
const { refresh } = useAuth()
const email = ref('')
const code = ref('')
const step = ref<'email' | 'code'>('email')
const error = ref('')
const busy = ref(false)

async function sendCode() {
  error.value = ''
  busy.value = true
  try {
    await api('/auth/request-code', { method: 'POST', body: { email: email.value } })
    step.value = 'code'
  } catch (e: any) {
    if (e.status === 429) step.value = 'code'
    error.value = e.message
  } finally {
    busy.value = false
  }
}

async function verify() {
  error.value = ''
  busy.value = true
  try {
    await api('/auth/verify-code', { method: 'POST', body: { email: email.value, code: code.value.trim() } })
    await refresh()
    await navigateTo((route.query.next as string) || '/cabinet')
  } catch (e: any) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="container section">
    <PageHead kicker="Вход и регистрация" title="Войдите по почте" lead="Пришлём код, пароль не нужен. Если аккаунта ещё нет, он создастся сам." />
    <div class="card box stack">
      <h2>Почта</h2>
      <form v-if="step === 'email'" class="stack" @submit.prevent="sendCode">
        <label class="field">Почта
          <input v-model="email" class="input" type="email" required autocomplete="email" placeholder="you@example.ru" />
        </label>
        <button class="btn" :disabled="busy">Получить код</button>
      </form>
      <form v-else class="stack" @submit.prevent="verify">
        <p class="muted">Код отправлен на <b>{{ email }}</b>. Он действует 10 минут.</p>
        <label class="field">Код из письма
          <input v-model="code" class="input" inputmode="numeric" maxlength="6" required autocomplete="one-time-code" placeholder="000000" />
        </label>
        <button class="btn" :disabled="busy || code.length !== 6">Войти</button>
        <button type="button" class="btn btn-ghost" @click="step = 'email'; code = ''">Другая почта</button>
      </form>
      <p v-if="error" class="error">{{ error }}</p>
    </div>
  </div>
</template>

<style scoped>
.box { max-width: 440px; margin: 0 auto; padding: 28px; }
.box p { margin: 0; }
</style>
