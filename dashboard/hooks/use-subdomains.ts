"use client"

import { useMemo } from "react"

import { useApiQuery } from "@/hooks/use-api-query"
import type { Subdomain } from "@/lib/types"

type UseSubdomainsOptions = {
  programId: number
  newOnly: boolean
  search?: string
  limit?: number
  offset?: number
  refreshInterval?: number
}

export function useSubdomains({
  programId,
  newOnly,
  search = "",
  limit = 50,
  offset = 0,
  refreshInterval,
}: UseSubdomainsOptions) {
  const path = useMemo(() => {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    })
    if (newOnly) {
      params.set("new", "true")
    }
    if (search.trim()) {
      params.set("search", search.trim())
    }
    return `/programs/${programId}/subdomains?${params.toString()}`
  }, [limit, newOnly, offset, programId, search])

  const { data, loading, error, reload } = useApiQuery<Subdomain[]>(path, {
    refreshInterval,
  })

  return { subdomains: data ?? [], loading, error, reload }
}
