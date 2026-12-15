"use client"

import { useMemo } from "react"

import { useApiQuery } from "@/hooks/use-api-query"
import type { DataService, DataView } from "@/lib/types"

type UseDataServicesOptions = {
  programId?: number | null
  view?: DataView | null
  query?: string
  limit?: number
  offset?: number
  refreshInterval?: number
  enabled?: boolean
}

/** Services mode of the Data page: one row per HTTP service, same q syntax. */
export function useDataServices({
  programId = null,
  view = null,
  query = "",
  limit = 50,
  offset = 0,
  refreshInterval,
  enabled = true,
}: UseDataServicesOptions) {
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
    if (view !== null) {
      params.set("view", view)
    }
    if (query.trim()) {
      params.set("q", query.trim())
    }
    return `/data/services?${params.toString()}`
  }, [enabled, limit, offset, programId, query, view])

  const { data, loading, error, reload } = useApiQuery<DataService[]>(path, {
    refreshInterval,
    clearOnNull: false,
  })

  return { rows: data ?? [], loading, error, reload }
}
