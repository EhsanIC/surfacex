"use client"

import { useMemo } from "react"

import { useApiQuery } from "@/hooks/use-api-query"
import type { DataCounts } from "@/lib/types"

type UseDataCountsOptions = {
  programId?: number | null
  search?: string
  newOnly?: boolean
  port?: number | null
  query?: string
}

export function useDataCounts({
  programId = null,
  search = "",
  newOnly = false,
  port = null,
  query = "",
}: UseDataCountsOptions) {
  const path = useMemo(() => {
    const params = new URLSearchParams()
    if (programId !== null) {
      params.set("program_id", String(programId))
    }
    if (search.trim()) {
      params.set("search", search.trim())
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
    return `/data/counts?${params.toString()}`
  }, [newOnly, port, programId, query, search])

  const { data, error, reload } = useApiQuery<DataCounts>(path)

  return { counts: data, error, reload }
}
