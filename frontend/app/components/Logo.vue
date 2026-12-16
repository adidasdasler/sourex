<template>
  <NuxtLink to="/" class="logo">
    <svg width="34" height="34" viewBox="0 0 28 28" aria-hidden="true">
      <rect x="1" y="1" width="26" height="26" rx="8" fill="var(--accent)" />
      <path
        d="M9 18c1 1.4 2.6 2 4.4 2 2.4 0 4-1.1 4-3 0-4-7.6-2.2-7.6-6.2 0-1.8 1.5-2.9 3.7-2.9 1.6 0 2.9.6 3.7 1.6"
        fill="none" stroke="var(--accent-ink)" stroke-width="2.4" stroke-linecap="round"
      />
    </svg>
    <span>Sourex</span>
  </NuxtLink>
</template>

<style scoped>
.logo { display: flex; align-items: center; gap: 10px; color: inherit; text-decoration: none; font-weight: 800; font-size: 22px; letter-spacing: -0.02em; }
</style>
