export default defineNuxtRouteMiddleware(async (to) => {
  const { user, ensureLoaded } = useAuth()
  await ensureLoaded()
  if (!user.value) return navigateTo({ path: '/login', query: { next: to.fullPath } })
})
