export interface CartItem {
  id: string; brand: string; code: string; name: string; qty: number; packing: number
  price: number; retail_price: number; sum: number; returnable: boolean; delivery_days_max: number | null
}
export interface Cart { items: CartItem[]; subtotal: number; savings: number }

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
  return { cart, count, refresh, add, setQty }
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
