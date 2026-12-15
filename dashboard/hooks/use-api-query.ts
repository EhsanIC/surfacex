"use client"

import { useCallback, useEffect, useRef, useState } from "react"

import { errorMessage } from "@/lib/api"
import { cachedApiFetch, peekCached } from "@/lib/query-cache"

type UseApiQueryOptions = {
  refreshInterval?: number
  clearOnNull?: boolean
}

/**
 * Shared read hook for dashboard lists and summaries.
 *
 * Keeps the previous data visible while a new request is in flight, shows
 * cached data instantly when navigating back or changing filters, ignores
 * late responses from superseded requests, and only polls while the tab is
 * visible.
 */
export function useApiQuery<T>(
  path: string | null,
  { refreshInterval, clearOnNull = true }: UseApiQueryOptions = {}
) {
  // Paint cached data on the very first render (prefetched or visited page)
  // instead of flashing a skeleton for a frame.
  const [data, setData] = useState<T | null>(() =>
    path !== null ? (peekCached<T>(path) ?? null) : null
  )
  const [loading, setLoading] = useState(
    () => path !== null && peekCached<T>(path) === undefined
  )
  const [error, setError] = useState<string | null>(null)
  const requestRef = useRef(0)

  const load = useCallback(
    async (silent = false, force = false) => {
      const requestId = ++requestRef.current

      if (path === null) {
        if (clearOnNull) {
          setData(null)
        }
        setLoading(false)
        setError(null)
        return
      }

      if (!silent) {
        const cached = force ? undefined : peekCached<T>(path)
        if (cached !== undefined) {
          setData(cached)
          setLoading(false)
        } else {
          setLoading(true)
        }
      }
      setError(null)

      try {
        const result = await cachedApiFetch<T>(path, { force })
        if (requestRef.current === requestId) {
          setData(result)
        }
      } catch (cause) {
        if (requestRef.current === requestId) {
          setError(errorMessage(cause))
        }
      } finally {
        if (requestRef.current === requestId) {
          setLoading(false)
        }
      }
    },
    [clearOnNull, path]
  )

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!refreshInterval || path === null) {
      return
    }

    const timer = window.setInterval(() => {
      if (document.hidden) {
        return
      }
      // Polling must see new rows, so it bypasses the cache.
      void load(true, true)
    }, refreshInterval)

    return () => window.clearInterval(timer)
  }, [load, path, refreshInterval])

  const reload = useCallback(
    (silent = false) => load(silent, true),
    [load]
  )

  return { data, loading, error, reload }
}
