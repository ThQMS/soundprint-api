import { useState, useCallback } from 'react'
import { api, APIError } from '../lib/api'
import type { IdentificationResponse } from '../types/api.types'

export type IdentifyState = 'idle' | 'uploading' | 'identified' | 'not_found' | 'error'

interface HookReturn {
  state: IdentifyState
  result: IdentificationResponse | null
  error: string | null
  rateLimitSeconds: number
  identify: (file: File) => Promise<void>
  reset: () => void
}

export function useIdentify(): HookReturn {
  const [state, setState] = useState<IdentifyState>('idle')
  const [result, setResult] = useState<IdentificationResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [rateLimitSeconds, setRateLimitSeconds] = useState(0)

  const identify = useCallback(async (file: File) => {
    setState('uploading')
    setResult(null)
    setError(null)
    setRateLimitSeconds(0)
    try {
      const data = await api.identify(file)
      setResult(data)
      setState(data.status === 'identified' ? 'identified' : 'not_found')
    } catch (err) {
      if (err instanceof APIError && err.status === 429) {
        setRateLimitSeconds(err.retryAfter ?? 60)
      }
      setError(err instanceof Error ? err.message : 'Unexpected error')
      setState('error')
    }
  }, [])

  const reset = useCallback(() => {
    setState('idle')
    setResult(null)
    setError(null)
    setRateLimitSeconds(0)
  }, [])

  return { state, result, error, rateLimitSeconds, identify, reset }
}
