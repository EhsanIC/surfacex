"use client"

import { useCallback, useEffect, useState } from "react"

import { errorMessage } from "@/lib/api"
import { cachedApiFetch } from "@/lib/query-cache"
import type { HttpSummary } from "@/lib/types"

export function useHttpSummary(programId: number, refreshInterval?: number) {
  const [summary, setSummary] = useState<HttpSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(
    async (silent = false, force = false) => {
      if (!silent) {
        setLoading(true)
      }
      setError(null)

      try {
        const data = await cachedApiFetch<HttpSummary>(
          `/programs/${programId}/http-summary`,
          { force }
        )
        setSummary(data)
      } catch (cause) {
        setError(errorMessage(cause))
      } finally {
        if (!silent) {
          setLoading(false)
        }
      }
    },
    [programId]
  )

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!refreshInterval) {
      return
    }

    const timer = window.setInterval(() => {
      if (document.hidden) {
        return
      }
      void load(true, true)
    }, refreshInterval)

    return () => window.clearInterval(timer)
  }, [load, refreshInterval])

  const reload = useCallback(
    (silent = false) => load(silent, true),
    [load]
  )

  return { summary, loading, error, reload }
}
