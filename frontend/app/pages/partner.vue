<script setup lang="ts">
definePageMeta({ middleware: 'auth' })
interface S { name: string; code: string; link: string; percent: number; discount_percent: number; is_active: boolean; referrals: number; paying: number; earned: number; unpaid: number }
const s = ref<S | null | undefined>(undefined)
const copied = ref(false)
onMounted(async () => { s.value = await api<S | null>('/affiliate/me') })
async function copy() { await navigator.clipboard.writeText(s.value!.link); copied.value = true }
</script>

<template>
  <div class="container section stack">
    <PageHead kicker="Блогерам" title="Партнёрская программа" />
    <template v-if="s">
      <p class="lead">Ваш промокод <b>{{ s.code }}</b> даёт подписчикам скидку {{ s.discount_percent }}% на первую подписку, а вам — {{ s.percent }}% с их оплат в течение года.</p>
      <div class="card stack">
        <span class="muted">Ссылка для описания видео или поста</span>
        <div class="row"><input class="input grow" :value="s.link" readonly @focus="($event.target as HTMLInputElement).select()" /><button class="btn btn-sm" @click="copy">{{ copied ? 'Скопировано' : 'Копировать' }}</button></div>
      </div>
      <div class="stats">
        <div><span class="st-l">Пришли по ссылке</span><span class="st-v">{{ s.referrals }}</span></div>
        <div><span class="st-l">Оплатили</span><span class="st-v">{{ s.paying }}</span></div>
        <div><span class="st-l">Заработано всего</span><span class="st-v">{{ rub(s.earned) }}</span></div>
        <div><span class="st-l">К выплате</span><span class="st-v">{{ rub(s.unpaid) }}</span></div>
      </div>
      <p class="muted">Выплаты раз в месяц. Реквизиты для выплаты пришлите в поддержку.</p>
    </template>
    <div v-else-if="s === null" class="card stack">
      <p>Ведёте автоблог, канал или сообщество водителей? Дадим личный промокод: вашим подписчикам скидка на подписку, вам процент с их оплат.</p>
      <p class="muted">Напишите в поддержку, расскажите о площадке. Подключим за день.</p>
    </div>
  </div>
</template>

<style scoped>
h1, p { margin: 0; }
.lead { font-size: 17px; max-width: 760px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }
.kpi { display: flex; flex-direction: column; gap: 4px; }
.kpi b { font-size: 24px; }
</style>
