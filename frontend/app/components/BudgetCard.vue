<script setup lang="ts">
const props = defineProps<{ vehicleId: string; make: string | null }>()
interface F { monthly_budget: number | null; spent_this_month: number; items: { title: string; due: string; cost: number | null; overdue: boolean }[]; by_month: Record<string, number>; over_budget: string[]; big: { title: string; due: string; cost: number; per_month: number }[]; total: number }
interface Recall { id: string; title: string; description: string; demo: boolean }
const f = ref<F | null>(null)
const recalls = ref<Recall[]>([])
const budget = ref('')
const editing = ref(false)
async function load() {
  ;[f.value, recalls.value] = await Promise.all([api<F>(`/garage/${props.vehicleId}/forecast`), api<Recall[]>(`/garage/${props.vehicleId}/recalls`).catch(() => [])])
  budget.value = f.value.monthly_budget?.toString() || ''
}
onMounted(load)
watch(() => props.make, load)
async function save() {
  await api(`/garage/${props.vehicleId}/budget`, { method: 'PUT', body: { monthly_budget: budget.value ? Number(budget.value) : null } })
  editing.value = false
  await load()
}
const months = computed(() => {
  const now = new Date()
  return Array.from({ length: 12 }, (_, i) => {
    const d = new Date(now.getFullYear(), now.getMonth() + i, 1)
    const k = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
    return [k, f.value?.by_month[k] || 0] as [string, number]
  })
})
const maxM = computed(() => Math.max(1, ...months.value.map(([, v]) => v), f.value?.monthly_budget || 0))
const mLabel = (k: string) => new Date(k + '-01').toLocaleDateString('ru-RU', { month: 'short' }).replace('.', '')
const mFull = (k: string) => new Date(k + '-01').toLocaleDateString('ru-RU', { month: 'long', year: 'numeric' })
</script>

<template>
  <div class="stack">
    <div v-for="r in recalls" :key="r.id" class="card recall stack">
      <b>Отзывная кампания: {{ r.title }}</b>
      <span>{{ r.description }} Работы у официального дилера бесплатные.</span>
      <span v-if="r.demo" class="badge">демо-данные</span>
    </div>
    <div v-if="f" class="card stack">
      <div class="row">
        <h3 class="grow">Бюджет на год вперёд</h3>
        <template v-if="!editing">
          <span class="muted">{{ f.monthly_budget ? `Бюджет ${rub(f.monthly_budget)} в месяц` : 'Бюджет не задан' }}</span>
          <button class="btn btn-ghost btn-sm" @click="editing = true">Изменить</button>
        </template>
        <form v-else class="row" @submit.prevent="save">
          <input v-model="budget" class="input bud" inputmode="numeric" placeholder="₽ в месяц" aria-label="Бюджет в месяц" />
          <button class="btn btn-sm">Сохранить</button>
        </form>
      </div>
      <p class="muted small">По сервисной книжке и пробегу примерно {{ rub(f.total) }} за 12 месяцев. В этом месяце потрачено {{ rub(f.spent_this_month) }}.</p>
      <div class="chart" role="img" :aria-label="`Плановые траты по месяцам, всего ${f.total} рублей`">
        <div v-for="[k, v] in months" :key="k" class="col" :title="`${mFull(k)}: ${rub(v)}`">
          <span class="val">{{ v ? (v / 1000).toFixed(v < 10000 ? 1 : 0).replace('.', ',') + ' тыс.' : '' }}</span>
          <div class="track">
            <div v-if="v" class="bar" :class="{ over: f.over_budget.includes(k) }" :style="{ height: (v / maxM) * 100 + '%' }" />
            <div v-if="f.monthly_budget" class="line" :style="{ bottom: (f.monthly_budget / maxM) * 100 + '%' }" />
          </div>
          <span class="lbl">{{ mLabel(k) }}</span>
        </div>
      </div>
      <p v-if="f.over_budget.length" class="small"><span class="badge badge-warn">выше бюджета</span> {{ f.over_budget.map(mFull).join(', ') }}</p>
      <div v-for="b in f.big" :key="b.title + b.due" class="row big">
        <span class="grow"><b>{{ b.title }}</b> около {{ shortDate(b.due) }}: {{ rub(b.cost) }}</span>
        <span class="muted">откладывайте по {{ rub(b.per_month) }} в месяц</span>
      </div>
      <p class="muted small">Цены типовые для такого класса машин. Отметьте выполненные работы в книжке, и прогноз станет точнее.</p>
    </div>
  </div>
</template>

<style scoped>
h3, p { margin: 0; }
.recall { border-color: #f0c4b1; background: var(--rec); }
.recall .badge { align-self: flex-start; }
.bud { width: 130px; }
.chart { display: grid; grid-template-columns: repeat(12, 1fr); gap: 4px; }
.col { display: flex; flex-direction: column; align-items: center; gap: 4px; min-width: 0; }
.track { position: relative; width: 100%; height: 120px; display: flex; align-items: flex-end; justify-content: center; }
.bar { width: 100%; max-width: 32px; background: var(--brand); border-radius: 4px 4px 0 0; }
.bar.over { background: var(--accent); }
.val { font-size: 11px; color: var(--muted); height: 14px; white-space: nowrap; }
.lbl { font-size: 12px; color: var(--muted); height: 14px; }
.line { position: absolute; left: -2px; right: -2px; border-top: 2px dashed var(--muted); }
.big { border-top: 1px solid var(--line); padding-top: 8px; }
.small { font-size: 13px; }
</style>
