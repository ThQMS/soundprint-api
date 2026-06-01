import { useState, useEffect, useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../lib/api'
import type { HistoryResponse } from '../types/api.types'
import { DEFAULT_PAGE_SIZE } from '../lib/constants'

export interface HistoryFilters {
  status: string
  dateFrom: string
  dateTo: string
}

export function useHistory(pageSize = DEFAULT_PAGE_SIZE) {
  const [searchParams, setSearchParams] = useSearchParams()
  const [data, setData] = useState<HistoryResponse | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const page     = Number(searchParams.get('page')      ?? '1')
  const status   = searchParams.get('status')    ?? ''
  const dateFrom = searchParams.get('date_from') ?? ''
  const dateTo   = searchParams.get('date_to')   ?? ''

  const setPage = useCallback((p: number) => {
    setSearchParams(prev => {
      const next = new URLSearchParams(prev)
      next.set('page', String(p))
      return next
    })
  }, [setSearchParams])

  const setFilters = useCallback((f: Partial<HistoryFilters>) => {
    setSearchParams(prev => {
      const next = new URLSearchParams(prev)
      if (f.status   !== undefined) f.status   ? next.set('status',    f.status)   : next.delete('status')
      if (f.dateFrom !== undefined) f.dateFrom ? next.set('date_from', f.dateFrom) : next.delete('date_from')
      if (f.dateTo   !== undefined) f.dateTo   ? next.set('date_to',   f.dateTo)   : next.delete('date_to')
      next.set('page', '1')
      return next
    })
  }, [setSearchParams])

  useEffect(() => {
    const id = setTimeout(async () => {
      setIsLoading(true)
      setError(null)
      const params: Record<string, string> = {
        page:      String(page),
        page_size: String(pageSize),
      }
      if (status)   params.status    = status
      if (dateFrom) params.date_from = dateFrom
      if (dateTo)   params.date_to   = dateTo
      try {
        setData(await api.history(params))
      } catch (err) {
        setError((err as Error).message)
      } finally {
        setIsLoading(false)
      }
    }, 300)
    return () => clearTimeout(id)
  }, [page, pageSize, status, dateFrom, dateTo])

  const filters: HistoryFilters = { status, dateFrom, dateTo }

  return { data, isLoading, error, page, filters, setPage, setFilters }
}
