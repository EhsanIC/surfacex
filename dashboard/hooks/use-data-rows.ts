"use client"

import { useCallback, useEffect, useState } from "react"

import { errorMessage } from "@/lib/api"
import { cachedApiFetch } from "@/lib/query-cache"
import type { DataRow, DataView } from "@/lib/types"

type UseDataRowsOptions = {
  programId?: number | null
  id?: number | null
  view?: DataView | null
  resolved?: boolean | null
  hasHttp?: boolean | null
  newOnly?: boolean
  port?: number | null
  query?: string
  search?: string
  limit?: number
  offset?: number
  refreshInterval?: number
}

export function useDataRows({
  programId = null,
  id = null,
  view = null,
  resolved = null,
  hasHttp = null,
  newOnly = false,
  port = null,
  query = "",
  search = "",
  limit = 50,
  offset = 0,
  refreshInterval,
}: UseDataRowsOptions) {
  const [rows, setRows] = useState<DataRow[]>([])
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
      if (id !== null) {
        params.set("id", String(id))
      }
      if (view !== null) {
        params.set("view", view)
      }
      if (resolved !== null) {
        params.set("resolved", String(resolved))
      }
      if (hasHttp !== null) {
        params.set("has_http", String(hasHttp))
      }
      if (newOnly) {
        params.set("new", "true")
      }
      if (port !== null) {
        params.set("port", String(port))
      }
      if (query.trim()) {
        params.set("q", query.trim())
      }
      if (search.trim()) {
        params.set("search", search.trim())
      }

      try {
        const data = await cachedApiFetch<DataRow[]>(
          `/data?${params.toString()}`,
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
    [hasHttp, id, limit, newOnly, offset, port, programId, query, resolved, search, view]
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
