import type {
  IdentificationResponse,
  HistoryResponse,
  StatsResponse,
  HealthResponse,
} from '../types/api.types'

export class APIError extends Error {
  status: number
  retryAfter?: number

  constructor(status: number, message: string, retryAfter?: number) {
    super(message)
    this.status = status
    this.retryAfter = retryAfter
  }
}

const BASE = import.meta.env.VITE_API_URL ?? ''

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, init)
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    const retryAfter = res.status === 429
      ? Number(res.headers.get('Retry-After') ?? 60)
      : undefined
    throw new APIError(res.status, body.detail ?? res.statusText, retryAfter)
  }
  return res.json()
}

export const api = {
  identify(file: File) {
    const fd = new FormData()
    fd.append('audio', file)
    return request<IdentificationResponse>('/api/v1/identify', { method: 'POST', body: fd })
  },
  history: (p: Record<string, string>) =>
    request<HistoryResponse>('/api/v1/history?' + new URLSearchParams(p)),
  stats: () => request<StatsResponse>('/api/v1/stats'),
  health: () => request<HealthResponse>('/health'),
}
