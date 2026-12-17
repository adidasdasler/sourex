<script setup lang="ts">
interface C { make: string; title: string; members: number; mine: boolean }
const { ensureLoaded } = useAuth()
const clubs = ref<C[]>([])
onMounted(async () => { await ensureLoaded(); clubs.value = await api<C[]>('/clubs') })
const word = (n: number) => (n % 10 === 1 && n % 100 !== 11 ? 'владелец' : [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100) ? 'владельца' : 'владельцев')
</script>

<template>
  <div class="container section stack">
    <PageHead kicker="Сообщество" title="Клубы владельцев" lead="Владельцы одной марки делятся опытом, смотрят, что чаще берут для их машин, и собирают совместные закупки. Вступить просто: добавьте машину в гараж." />
    <div class="grid">
      <NuxtLink v-for="c in clubs" :key="c.make" :to="`/clubs/${encodeURIComponent(c.make)}`" class="card club">
        <b>{{ c.title }}</b>
        <span class="muted">{{ c.members }} {{ word(c.members) }}</span>
        <span v-if="c.mine" class="badge badge-accent">ваш клуб</span>
      </NuxtLink>
    </div>
    <p v-if="!clubs.length" class="card muted">Клубы появятся, когда владельцы добавят машины в гараж.</p>
  </div>
</template>

<style scoped>
h1, p { margin: 0; }
.lead { font-size: 17px; max-width: 760px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 12px; }
.club { display: flex; flex-direction: column; gap: 4px; text-decoration: none; color: var(--ink); }
.club:hover { border-color: var(--ink); }
.club .badge { align-self: flex-start; }
</style>
