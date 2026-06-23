import { useState, useEffect, useCallback } from 'react'
import { api } from '../lib/api'
import type { StatsResponse } from '../types/api.types'

const INTERVAL_MS = 60_000

export function useStats() {
  const [data, setData] = useState<StatsResponse | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refetch = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    try {
      setData(await api.stats())
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    // Fetch on mount, then poll on an interval — a deliberate side effect.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    refetch()
    const id = setInterval(refetch, INTERVAL_MS)
    return () => clearInterval(id)
  }, [refetch])

  return { data, isLoading, error, refetch }
}
