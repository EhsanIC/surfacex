"use client"

import { useCallback, useEffect, useState } from "react"

import { errorMessage } from "@/lib/api"
import { cachedApiFetch } from "@/lib/query-cache"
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
  const [services, setServices] = useState<HttpService[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(
    async (silent = false, force = false) => {
      if (!silent) {
        setLoading(true)
      }
      setError(null)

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

      try {
        const data = await cachedApiFetch<HttpService[]>(
          `/programs/${programId}/http?${params.toString()}`,
          { force }
        )
        setServices(data)
      } catch (cause) {
        setError(errorMessage(cause))
      } finally {
        if (!silent) {
          setLoading(false)
        }
      }
    },
    [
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
    ]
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

  return { services, loading, error, reload }
}
