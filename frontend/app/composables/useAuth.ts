export interface User {
  id: string
  email: string
  phone: string | null
  name: string | null
  is_admin: boolean
}

export interface SubStatus {
  active: boolean
  active_until: string | null
  frozen_until?: string | null
  paid_until?: string | null
}

export function useAuth() {
  const user = useState<User | null>('user', () => null)
  const sub = useState<SubStatus | null>('sub', () => null)
  const loaded = useState('auth-loaded', () => false)

  async function refresh() {
    try {
      user.value = await api<User>('/me')
      sub.value = await api<SubStatus>('/subscriptions/me')
    } catch {
      user.value = null
      sub.value = null
    }
    loaded.value = true
  }

  async function ensureLoaded() {
    if (!loaded.value) await refresh()
  }

  async function logout() {
    await api('/auth/logout', { method: 'POST' }).catch(() => {})
    user.value = null
    sub.value = null
    await navigateTo('/')
  }

  const canSeePrices = computed(() => !!user.value?.is_admin || !!sub.value?.active)

  return { user, sub, loaded, refresh, ensureLoaded, logout, canSeePrices }
}
