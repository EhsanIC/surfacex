"use client"

import { useMemo } from "react"

import { useApiQuery } from "@/hooks/use-api-query"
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
  enabled?: boolean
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
  enabled = true,
}: UseDataRowsOptions) {
  const path = useMemo(() => {
    if (!enabled) {
      return null
    }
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
    return `/data?${params.toString()}`
  }, [
    enabled,
    hasHttp,
    id,
    limit,
    newOnly,
    offset,
    port,
    programId,
    query,
    resolved,
    search,
    view,
  ])

  const { data, loading, error, reload } = useApiQuery<DataRow[]>(path, {
    refreshInterval,
    clearOnNull: false,
  })

  return { rows: data ?? [], loading, error, reload }
}
