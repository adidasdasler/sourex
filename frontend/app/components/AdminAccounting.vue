<script setup lang="ts">
// Учёт ИП на УСН «доходы»: доход по книге, налог и взносы по кварталам, сроки и файлы.
interface Period { code: string; title: string; income: number; tax: number; deduction: number; payable_total: number; due: number; paid: number; notice_code: string; notice_until: string | null; pay_until: string; declaration_until: string | null }
interface Dl { until: string; what: string; amount: number | null; done: boolean; code: string }
interface Pay { id: string; kind: string; title: string; period: string; amount: number; paid_on: string; note: string | null }
interface Sum { year: number; rate: number; income: number; entries_count: number; inn: string; oktmo: string; kbk: string; periods: Period[]; contribs: { kind: string; title: string; amount: number; until: string; paid: number }[]; deadlines: Dl[]; payments: Pay[]; warnings: string[] }
const year = ref(new Date().getFullYear())
const s = ref<Sum | null>(null)
const error = ref('')
async function load() { s.value = await api<Sum>('/admin/accounting', { query: { year: year.value } }) }
watch(year, load, { immediate: true })
const today = new Date().toISOString().slice(0, 10)
const next = computed(() => s.value?.deadlines.filter((d) => !d.done && d.until >= today) || [])
const form = reactive({ kind: 'usn', period: 'q1', amount: 0, paid_on: today, note: '' })
async function add() {
  error.value = ''
  try { await api('/admin/accounting/payments', { method: 'POST', body: { ...form, year: year.value, note: form.note || null } }); form.amount = 0; form.note = ''; await load() } catch (e: any) { error.value = e.message }
}
async function del(p: Pay) { await api(`/admin/accounting/payments/${p.id}`, { method: 'DELETE' }); await load() }
async function noticeFiled(p: Period) { await api('/admin/accounting/payments', { method: 'POST', body: { year: year.value, kind: 'notice', period: p.code, amount: p.due, paid_on: today } }); await load() }
const left = (d: string) => Math.ceil((new Date(d).getTime() - Date.now()) / 86400000)
</script>

<template>
  <div v-if="s" class="stack">
    <div class="row">
      <p class="muted grow">Доход ИП по агентской схеме: подписки и агентское вознаграждение. Деньги за детали и доставку уходят поставщику и перевозчику и в доход не входят. Налог уменьшается на взносы «за себя». В налоговую сайт ничего не отправляет: цифры и файлы для личного кабинета ИП на nalog.ru.</p>
      <select v-model.number="year" class="input sel" aria-label="Год"><option v-for="y in [2026, 2027, 2028]" :key="y" :value="y">{{ y }}</option></select>
    </div>
    <div v-for="w in s.warnings" :key="w" class="warnline">{{ w }}</div>

    <div class="stats">
      <div><span class="st-l">Доход за {{ s.year }}</span><span class="st-v">{{ rub(s.income) }}</span><span class="st-s">{{ s.entries_count }} записей в книге</span></div>
      <div><span class="st-l">Налог УСН {{ s.rate }}% за год</span><span class="st-v">{{ rub(s.periods[3]!.tax) }}</span><span class="st-s">минус взносы {{ rub(s.periods[3]!.deduction) }}</span></div>
      <div><span class="st-l">Налог к уплате за год</span><span class="st-v">{{ rub(s.periods[3]!.payable_total) }}</span></div>
      <div><span class="st-l">Взносы за себя</span><span class="st-v">{{ rub(s.contribs[0]!.amount + s.contribs[1]!.amount) }}</span><span class="st-s">фикс {{ rub(s.contribs[0]!.amount) }} + 1% {{ rub(s.contribs[1]!.amount) }}</span></div>
    </div>

    <h2 class="sec-title">Ближайшие сроки</h2>
    <div v-if="!next.length" class="muted">Всё сделано, ближайших сроков нет.</div>
    <div class="rows">
      <div v-for="d in next.slice(0, 5)" :key="d.code" class="rowlink">
        <div class="grow"><div class="rl-t">{{ d.what }}</div><div class="rl-d">до {{ date(d.until) }} · осталось {{ left(d.until) }} дн.</div></div>
        <b v-if="d.amount" class="num">{{ rub(d.amount) }}</b>
      </div>
    </div>

    <h2 class="sec-title">По кварталам</h2>
    <div class="table-wrap">
      <table class="table">
        <thead><tr><th>Период</th><th class="num">Доход нарастающим</th><th class="num">Налог</th><th class="num">Взносы в зачёт</th><th class="num">К уплате</th><th>Уведомление</th><th>Оплата</th></tr></thead>
        <tbody>
          <tr v-for="p in s.periods" :key="p.code">
            <td><b>{{ p.title }}</b></td>
            <td class="num">{{ rub(p.income) }}</td>
            <td class="num">{{ rub(p.tax) }}</td>
            <td class="num">{{ rub(p.deduction) }}</td>
            <td class="num"><b>{{ rub(p.due) }}</b></td>
            <td>
              <template v-if="p.notice_until">
                <span class="small">до {{ shortDate(p.notice_until) }}</span>
                <div v-if="p.due" class="small muted">КНД 1110355, код {{ p.notice_code }}, КБК {{ s.kbk }}<template v-if="s.oktmo">, ОКТМО {{ s.oktmo }}</template></div>
                <span v-if="!p.due" class="badge">не нужно</span>
                <span v-else-if="s.payments.some((x) => x.kind === 'notice' && x.period === p.code)" class="badge badge-good">подано</span>
                <button v-else class="btn btn-ghost btn-sm" @click="noticeFiled(p)">Отметить поданным</button>
              </template>
              <template v-else>
                <span class="small">декларация до {{ shortDate(p.declaration_until!) }}</span>
                <span v-if="s.payments.some((x) => x.kind === 'notice' && x.period === 'y')" class="badge badge-good">подана</span>
                <button v-else class="btn btn-ghost btn-sm" @click="noticeFiled(p)">Отметить поданной</button>
              </template>
            </td>
            <td><span class="small">до {{ shortDate(p.pay_until) }}</span>
              <span v-if="p.due && p.paid >= p.due" class="badge badge-good">оплачено</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="row">
      <a class="btn btn-dark btn-sm" :href="`/api/admin/accounting/kudir.xlsx?year=${s.year}`">Книга доходов (КУДиР), Excel</a>
      <a class="btn btn-ghost btn-sm" :href="`/api/admin/accounting/declaration.xlsx?year=${s.year}`">Декларация УСН по строкам</a>
      <a class="btn btn-ghost btn-sm" :href="`/api/admin/reports/orders?fmt=xlsx&date_from=${s.year}-01-01&date_to=${s.year}-12-31`">Отчёт по заказам</a>
    </div>

    <h2 class="sec-title">Что уже заплачено</h2>
    <form class="row card pay" @submit.prevent="add">
      <select v-model="form.kind" class="input sel"><option value="usn">Налог УСН</option><option value="contrib_fixed">Фиксированные взносы</option><option value="contrib_1pct">Взнос 1%</option></select>
      <select v-if="form.kind === 'usn'" v-model="form.period" class="input sel"><option value="q1">I квартал</option><option value="h1">Полугодие</option><option value="9m">9 месяцев</option><option value="y">Год</option></select>
      <input v-model.number="form.amount" class="input amt" type="number" min="1" placeholder="Сумма" required />
      <input v-model="form.paid_on" class="input dt" type="date" required />
      <input v-model="form.note" class="input grow" placeholder="Платёжка, комментарий" maxlength="200" />
      <button class="btn btn-sm">Добавить</button>
    </form>
    <p v-if="error" class="error">{{ error }}</p>
    <div class="rows">
      <div v-for="p in s.payments.filter((x) => x.kind !== 'notice')" :key="p.id" class="rowlink">
        <div class="grow"><div class="rl-t">{{ p.title }}<template v-if="p.period"> · {{ s.periods.find((x) => x.code === p.period)?.title }}</template></div><div class="rl-d">{{ date(p.paid_on) }}<template v-if="p.note"> · {{ p.note }}</template></div></div>
        <b class="num">{{ rub(p.amount) }}</b>
        <button class="btn btn-ghost btn-sm" @click="del(p)">Убрать</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sel { max-width: 200px; }
.amt { max-width: 140px; }
.dt { max-width: 170px; }
.small { font-size: 13px; }
.warnline { background: #fff1d6; color: #8a5a00; padding: 10px 14px; border-radius: var(--r); font-weight: 600; }
.pay { padding: 14px; }
.table td { vertical-align: top; }
</style>
