"use client"

import { useCallback, useEffect, useState } from "react"

import { apiFetch, errorMessage } from "@/lib/api"
import type { Subdomain } from "@/lib/types"

type UseSubdomainsOptions = {
  programId: number
  newOnly: boolean
  limit?: number
  offset?: number
  refreshInterval?: number
}

export function useSubdomains({
  programId,
  newOnly,
  limit = 50,
  offset = 0,
  refreshInterval,
}: UseSubdomainsOptions) {
  const [subdomains, setSubdomains] = useState<Subdomain[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(
    async (silent = false) => {
      if (!silent) {
        setLoading(true)
      }
      setError(null)

      const params = new URLSearchParams({
        limit: String(limit),
        offset: String(offset),
      })
      if (newOnly) {
        params.set("new", "true")
      }

      try {
        const data = await apiFetch<Subdomain[]>(
          `/programs/${programId}/subdomains?${params.toString()}`
        )
        setSubdomains(data)
      } catch (cause) {
        setError(errorMessage(cause))
      } finally {
        if (!silent) {
          setLoading(false)
        }
      }
    },
    [limit, newOnly, offset, programId]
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

  return { subdomains, loading, error, reload: load }
}
