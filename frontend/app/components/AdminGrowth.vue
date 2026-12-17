<script setup lang="ts">
interface A { id: string; name: string; code: string; email: string | null; percent: number; discount_percent: number; referrals: number; paying: number; earned: number; unpaid: number }
interface Club { make: string; title: string; members: number }
const affs = ref<A[]>([])
const clubs = ref<Club[]>([])
const na = reactive({ email: '', name: '', code: '', percent: 20, discount_percent: 10 })
const deadline = new Date(Date.now() + 14 * 864e5).toISOString().slice(0, 10)
const ng = reactive({ make: '', brand: '', code: '', title: '', note: '', target_qty: 10, deadline })
const gbs = ref<{ id: string; title: string; make: string; joined_qty: number; target_qty: number }[]>([])
const msg = reactive({ ok: '', err: '' })
async function load() {
  affs.value = await api<A[]>('/admin/affiliates')
  clubs.value = await api<Club[]>('/clubs')
  const all = await Promise.all(clubs.value.map(async (c) => (await api<{ group_buys: any[] }>(`/clubs/${encodeURIComponent(c.make)}`)).group_buys.map((g) => ({ ...g, make: c.title }))))
  gbs.value = all.flat()
}
onMounted(load)
async function run(fn: () => Promise<unknown>, ok: string) {
  msg.ok = msg.err = ''
  try { await fn(); msg.ok = ok; await load() } catch (e: any) { msg.err = e.message }
}
const addAff = () => run(() => api('/admin/affiliates', { method: 'POST', body: na }), `Партнёр ${na.name} добавлен`)
const payout = (a: A) => window.confirm(`Отметить выплату ${a.unpaid} ₽ партнёру ${a.name}?`) && run(() => api(`/admin/affiliates/${a.id}/payout`, { method: 'POST' }), 'Выплата отмечена')
const addGb = () => run(() => api('/admin/group-buys', { method: 'POST', body: { ...ng, note: ng.note || null, deadline: new Date(ng.deadline + 'T23:59:00').toISOString() } }), 'Закупка открыта')
const closeGb = (g: { id: string; title: string }) => window.confirm(`Закрыть набор «${g.title}»?`) && run(() => api(`/admin/group-buys/${g.id}/close`, { method: 'POST' }), 'Закупка закрыта, участники получили уведомления')
</script>

<template>
  <div class="stack">
    <p v-if="msg.ok" class="ok">{{ msg.ok }}</p>
    <p v-if="msg.err" class="error">{{ msg.err }}</p>
    <h2>Партнёры-блогеры</h2>
    <div class="table-wrap">
      <table class="table">
        <thead><tr><th>Партнёр</th><th>Код</th><th class="num">Пришли</th><th class="num">Оплатили</th><th class="num">Заработал</th><th class="num">К выплате</th><th /></tr></thead>
        <tbody>
          <tr v-for="a in affs" :key="a.id">
            <td>{{ a.name }}<div class="muted small">{{ a.email }} · {{ a.percent }}% / скидка {{ a.discount_percent }}%</div></td>
            <td><code>{{ a.code }}</code></td>
            <td class="num">{{ a.referrals }}</td><td class="num">{{ a.paying }}</td>
            <td class="num">{{ rub(a.earned) }}</td><td class="num"><b>{{ rub(a.unpaid) }}</b></td>
            <td><button v-if="a.unpaid" class="btn btn-ghost btn-sm" @click="payout(a)">Выплачено</button></td>
          </tr>
          <tr v-if="!affs.length"><td colspan="7" class="muted">Партнёров пока нет.</td></tr>
        </tbody>
      </table>
    </div>
    <form class="card row" @submit.prevent="addAff">
      <input v-model="na.name" class="input" required placeholder="Название канала" />
      <input v-model="na.email" type="email" class="input" required placeholder="Почта" />
      <input v-model="na.code" class="input" required pattern="[A-Za-z0-9_]{3,32}" placeholder="Промокод" />
      <label class="field inline">% партнёру<input v-model.number="na.percent" type="number" min="0" max="90" class="input n" /></label>
      <label class="field inline">Скидка, %<input v-model.number="na.discount_percent" type="number" min="0" max="50" class="input n" /></label>
      <button class="btn">Добавить</button>
    </form>

    <h2>Совместные закупки</h2>
    <div v-for="g in gbs" :key="g.id" class="card row">
      <span class="grow"><b>{{ g.title }}</b> · клуб {{ g.make }} · набрано {{ g.joined_qty }} из {{ g.target_qty }}</span>
      <button class="btn btn-ghost btn-sm" @click="closeGb(g)">Закрыть набор</button>
    </div>
    <form class="card stack" @submit.prevent="addGb">
      <div class="row">
        <select v-model="ng.make" class="input" required><option value="" disabled>Клуб</option><option v-for="c in clubs" :key="c.make" :value="c.make">{{ c.title }}</option></select>
        <input v-model="ng.brand" class="input" required placeholder="Бренд" />
        <input v-model="ng.code" class="input" required placeholder="Артикул" />
        <label class="field inline">Цель, шт.<input v-model.number="ng.target_qty" type="number" min="2" class="input n" /></label>
        <label class="field inline">До<input v-model="ng.deadline" type="date" class="input" /></label>
      </div>
      <input v-model="ng.title" class="input" required minlength="3" placeholder="Заголовок: масляные фильтры на весеннее ТО" />
      <input v-model="ng.note" class="input" placeholder="В чём выгода: например, одной поставкой без доставки за каждый заказ" />
      <div><button class="btn">Открыть закупку</button></div>
    </form>
  </div>
</template>

<style scoped>
h2, p { margin: 0; }
.num { text-align: right; }
.n { width: 80px; }
.small { font-size: 13px; }
</style>
