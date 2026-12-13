"use client"

import { useCallback, useEffect, useState } from "react"

import { errorMessage } from "@/lib/api"
import { cachedApiFetch } from "@/lib/query-cache"
import type { DataCounts } from "@/lib/types"

type UseDataCountsOptions = {
  programId?: number | null
  search?: string
  refreshInterval?: number
}

export function useDataCounts({
  programId = null,
  search = "",
  refreshInterval,
}: UseDataCountsOptions) {
  const [counts, setCounts] = useState<DataCounts | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(
    async (force = false) => {
      const params = new URLSearchParams()
      if (programId !== null) {
        params.set("program_id", String(programId))
      }
      if (search.trim()) {
        params.set("search", search.trim())
      }
      try {
        const data = await cachedApiFetch<DataCounts>(
          `/data/counts?${params.toString()}`,
          { force }
        )
        setCounts(data)
        setError(null)
      } catch (cause) {
        setError(errorMessage(cause))
      }
    },
    [programId, search]
  )

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!refreshInterval) {
      return
    }
    const timer = window.setInterval(() => {
      void load(true)
    }, refreshInterval)
    return () => window.clearInterval(timer)
  }, [load, refreshInterval])

  const reload = useCallback(() => load(true), [load])

  return { counts, error, reload }
}
