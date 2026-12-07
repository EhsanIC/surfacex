"use client"

import { useCallback, useEffect, useState } from "react"

import { errorMessage } from "@/lib/api"
import { cachedApiFetch } from "@/lib/query-cache"
import type { Program } from "@/lib/types"

export function usePrograms() {
  const [programs, setPrograms] = useState<Program[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (silent = false, force = false) => {
    if (!silent) {
      setLoading(true)
    }
    setError(null)

    try {
      const data = await cachedApiFetch<Program[]>("/programs", { force })
      setPrograms(data)
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      if (!silent) {
        setLoading(false)
      }
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  // A user refresh (or a mutation callback) bypasses the short-lived cache.
  const reload = useCallback(
    (silent = false) => load(silent, true),
    [load]
  )

  return { programs, loading, error, reload }
}
