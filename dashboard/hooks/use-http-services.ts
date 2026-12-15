"use client"

import { useMemo } from "react"

import { useApiQuery } from "@/hooks/use-api-query"
import type { HttpService, HttpSort } from "@/lib/types"

type UseHttpServicesOptions = {
  programId: number
  port?: number | null
  statusCode?: number | null
  tech?: string
  stale?: boolean | null
  wildcard?: boolean | null
  search?: string
  sort?: HttpSort
  order?: "asc" | "desc"
  limit?: number
  offset?: number
  refreshInterval?: number
}

export function useHttpServices({
  programId,
  port = null,
  statusCode = null,
  tech = "",
  stale = null,
  wildcard = null,
  search = "",
  sort = "hostname",
  order = "asc",
  limit = 50,
  offset = 0,
  refreshInterval,
}: UseHttpServicesOptions) {
  const path = useMemo(() => {
    const params = new URLSearchParams({
      sort,
      order,
      limit: String(limit),
      offset: String(offset),
    })
    if (port !== null) {
      params.set("port", String(port))
    }
    if (statusCode !== null) {
      params.set("status_code", String(statusCode))
    }
    if (tech.trim()) {
      params.set("tech", tech.trim())
    }
    if (stale !== null) {
      params.set("stale", String(stale))
    }
    if (wildcard !== null) {
      params.set("wildcard", String(wildcard))
    }
    if (search.trim()) {
      params.set("search", search.trim())
    }
    return `/programs/${programId}/http?${params.toString()}`
  }, [
    limit,
    offset,
    order,
    port,
    programId,
    search,
    sort,
    stale,
    statusCode,
    tech,
    wildcard,
  ])

  const { data, loading, error, reload } = useApiQuery<HttpService[]>(path, {
    refreshInterval,
  })

  return { services: data ?? [], loading, error, reload }
}
