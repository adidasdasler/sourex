export interface BizProfile { kind: string; company_name: string; phone: string | null; markup_percent: number; active: boolean; kinds: Record<string, string> }

/** Бизнес-тариф: профиль загружаем один раз после входа. */
export function useBusiness() {
  const profile = useState<BizProfile | null>('biz', () => null)
  const { user } = useAuth()
  async function load() {
    profile.value = user.value ? await api<BizProfile>('/business/profile').catch(() => null) : null
  }
  const biz = computed(() => !!profile.value?.active)
  return { profile, biz, load }
}
