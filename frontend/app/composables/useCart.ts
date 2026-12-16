export interface CartItem {
  id: string; brand: string; code: string; name: string; qty: number; packing: number
  price: number; retail_price: number; sum: number; returnable: boolean; delivery_days_max: number | null
  eta_date?: string | null
}
export interface Cart { items: CartItem[]; subtotal: number; savings: number }

export interface AddResult { brand: string; code: string; ok: boolean; message: string }

export function useCart() {
  const cart = useState<Cart>('cart', () => ({ items: [], subtotal: 0, savings: 0 }))
  const count = computed(() => cart.value.items.reduce((n, i) => n + i.qty, 0))

  async function refresh() {
    cart.value = await api<Cart>('/cart').catch(() => ({ items: [], subtotal: 0, savings: 0 }))
  }
  async function add(offer: { brand: string; code: string; offer_key: string }, qty = 1) {
    cart.value = await api<Cart>('/cart', { method: 'POST', body: { ...offer, qty } })
  }
  async function setQty(id: string, qty: number) {
    cart.value = await api<Cart>(`/cart/${id}`, { method: 'PATCH', body: { qty } })
  }
  /** Итоги массового добавления (повтор заказа, список, смета): покажем в корзине. */
  const notes = useState<AddResult[]>('cart-notes', () => [])
  async function addMany(path: string) {
    const r = await api<AddResult[]>(path, { method: 'POST' })
    notes.value = r
    await refresh()
    return r
  }
  return { cart, count, refresh, add, setQty, notes, addMany }
}

/** Оплатить по ссылке: тестовый провайдер подтверждаем сразу, настоящий открываем. */
export async function payByUrl(url: string, after: string) {
  if (url.startsWith('/api/payments/fake/')) {
    await api(url.replace(/^\/api/, ''), { method: 'POST' })
    await navigateTo(after)
  } else {
    window.location.href = url
  }
}

/** «до 12 января» */
export const shortDate = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long' }) : ''
