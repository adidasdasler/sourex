<script setup lang="ts">
const { ensureLoaded } = useAuth()
await ensureLoaded()
</script>

<template>
  <NuxtLayout>
    <NuxtPage />
  </NuxtLayout>
</template>
