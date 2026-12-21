<script setup lang="ts">
// Единая шапка страницы: тёмная полоса как на главной. Надзаголовок, заголовок, вводный текст,
// справа необязательный блок, снизу необязательные вкладки.
defineProps<{ kicker?: string; title: string; lead?: string; back?: { to: string; label: string } }>()
</script>

<template>
  <header class="phead" :class="{ 'ph-has-tabs': $slots.tabs }">
    <div class="ph-main">
      <div class="ph-text">
        <NuxtLink v-if="back" :to="back.to" class="ph-back">← {{ back.label }}</NuxtLink>
        <p v-if="kicker" class="ph-kicker rise">{{ kicker }}</p>
        <h1 class="rise" style="--i: 1">{{ title }}</h1>
        <p v-if="lead" class="ph-lead rise" style="--i: 2">{{ lead }}</p>
        <div v-if="$slots.default" class="ph-extra rise" style="--i: 3"><slot /></div>
      </div>
      <div v-if="$slots.aside" class="ph-aside rise" style="--i: 3"><slot name="aside" /></div>
    </div>
    <nav v-if="$slots.tabs" class="ph-tabs"><slot name="tabs" /></nav>
  </header>
</template>
