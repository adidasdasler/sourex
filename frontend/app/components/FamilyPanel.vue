<script setup lang="ts">
interface F { slots: number; members: { id: string; email: string }[]; owner: string | null }
const f = ref<F | null>(null)
const email = ref('')
const error = ref('')
async function load() { f.value = await api<F>('/family') }
onMounted(load)
async function add() {
  error.value = ''
  try {
    f.value = await api<F>('/family/members', { method: 'POST', body: { email: email.value.trim() } })
    email.value = ''
  } catch (e: any) { error.value = e.message }
}
async function remove(id: string) { f.value = await api<F>(`/family/members/${id}`, { method: 'DELETE' }) }
</script>

<template>
  <div v-if="f" class="card stack">
    <h3>Семья</h3>
    <p v-if="f.owner" class="muted">Вы подключены к семейной подписке: {{ f.owner }}.</p>
    <template v-if="f.slots">
      <p class="muted">Подключите до {{ f.slots }} человек. Они входят со своей почтой и тоже видят оптовые цены.</p>
      <ul v-if="f.members.length" class="ml">
        <li v-for="m in f.members" :key="m.id" class="row">
          <span class="grow">{{ m.email }}</span>
          <button class="btn btn-ghost btn-sm" @click="remove(m.id)">Отключить</button>
        </li>
      </ul>
      <form v-if="f.members.length < f.slots" class="row" @submit.prevent="add">
        <input v-model="email" class="input grow" type="email" placeholder="Почта родственника" required />
        <button class="btn btn-dark">Подключить</button>
      </form>
    </template>
    <p v-else-if="!f.owner" class="muted">На семейном тарифе можно открыть оптовые цены ещё двум близким. <NuxtLink to="/tariffs">Посмотреть тарифы</NuxtLink></p>
    <p v-if="error" class="error">{{ error }}</p>
  </div>
</template>

<style scoped>
p, h3 { margin: 0; }
.ml { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
</style>
