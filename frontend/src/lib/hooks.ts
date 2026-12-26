import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from './api'
import type { Filters } from './types'

const FILTER_KEYS = ['platform', 'session_type', 'verdict', 'period', 'from', 'to'] as const

/** Filters live in the URL, so a filtered view can be reloaded or shared. */
export function useFilters() {
  const [params, setParams] = useSearchParams()
  const filters = useMemo<Filters>(
    () => Object.fromEntries(FILTER_KEYS.map((k) => [k, params.get(k) ?? undefined])),
    [params],
  )
  const setFilters = useCallback(
    (patch: Partial<Filters>) =>
      setParams((prev) => {
        const next = new URLSearchParams(prev)
        for (const [k, v] of Object.entries(patch)) {
          if (v) next.set(k, String(v))
          else next.delete(k)
        }
        return next
      }, { replace: true }),
    [setParams],
  )
  const active = FILTER_KEYS.some((k) => params.has(k))
  return { filters, setFilters, active }
}

export function useLive() {
  return useQuery({ queryKey: ['live'], queryFn: api.live, refetchInterval: 1000 })
}

/** Lab data: refreshes quickly while an experiment runs, slowly otherwise. */
export function useLab<T>(key: unknown[], queryFn: () => Promise<T>, enabled = true) {
  const running = Boolean(useLive().data)
  return useQuery({
    queryKey: ['lab', ...key], queryFn, enabled,
    refetchInterval: running ? 2000 : 8000,
    placeholderData: keepPreviousData,
  })
}

/** Refresh everything the moment an experiment ends. Mount once. */
export function useRefreshOnFinish() {
  const client = useQueryClient()
  const id = useLive().data?.id
  const previous = useRef(id)
  useEffect(() => {
    if (previous.current !== undefined && previous.current !== id) {
      void client.invalidateQueries({ queryKey: ['lab'] })
    }
    previous.current = id
  }, [id, client])
}
