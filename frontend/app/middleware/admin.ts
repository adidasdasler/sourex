export default defineNuxtRouteMiddleware(async () => {
  const { user, ensureLoaded } = useAuth()
  await ensureLoaded()
  if (!user.value) return navigateTo('/login?next=/admin')
  if (!user.value.is_admin) return navigateTo('/')
})
