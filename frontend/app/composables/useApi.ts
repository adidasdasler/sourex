export interface ApiError {
  status: number
  message: string
  details?: any[]
}

/** Запрос к API бэкенда. Cookie сессии уходит автоматически (тот же домен). */
export async function api<T>(
  path: string,
  opts: { method?: string; body?: unknown; query?: Record<string, unknown> } = {},
): Promise<T> {
  try {
    return await $fetch<T>(`/api${path}`, {
      method: (opts.method || 'GET') as any,
      body: opts.body as any,
      query: opts.query,
      credentials: 'include',
    })
  } catch (e: any) {
    const status = e?.response?.status ?? 0
    const detail = e?.data?.detail
    let message = 'Что-то пошло не так. Попробуйте ещё раз.'
    if (typeof detail === 'string') message = detail
    else if (detail?.message) message = detail.message
    else if (Array.isArray(detail) && detail[0]?.msg) message = detail[0].msg.replace(/^Value error, /, '')
    else if (status === 0) message = 'Нет связи с сервером'
    throw { status, message, details: detail?.details } as ApiError
  }
}

export const rub = (n: number | string | null | undefined) =>
  n == null ? '' : `${Number(n).toLocaleString('ru-RU', { maximumFractionDigits: 2 })} ₽`

export const date = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' }) : ''
