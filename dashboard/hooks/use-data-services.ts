"use client"

import { useCallback, useEffect, useState } from "react"

import { errorMessage } from "@/lib/api"
import { cachedApiFetch } from "@/lib/query-cache"
import type { DataService, DataView } from "@/lib/types"

type UseDataServicesOptions = {
  programId?: number | null
  view?: DataView | null
  query?: string
  limit?: number
  offset?: number
  refreshInterval?: number
}

/** Services mode of the Data page: one row per HTTP service, same q syntax. */
export function useDataServices({
  programId = null,
  view = null,
  query = "",
  limit = 50,
  offset = 0,
  refreshInterval,
}: UseDataServicesOptions) {
  const [rows, setRows] = useState<DataService[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(
    async (silent = false, force = false) => {
      if (!silent) {
        setLoading(true)
      }
      setError(null)

      const params = new URLSearchParams({
        limit: String(limit),
        offset: String(offset),
      })
      if (programId !== null) {
        params.set("program_id", String(programId))
      }
      if (view !== null) {
        params.set("view", view)
      }
      if (query.trim()) {
        params.set("q", query.trim())
      }

      try {
        const data = await cachedApiFetch<DataService[]>(
          `/data/services?${params.toString()}`,
          { force }
        )
        setRows(data)
      } catch (cause) {
        setError(errorMessage(cause))
      } finally {
        if (!silent) {
          setLoading(false)
        }
      }
    },
    [limit, offset, programId, query, view]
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

  return { rows, loading, error, reload }
}
