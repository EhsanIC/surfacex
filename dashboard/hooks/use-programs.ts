"use client"

import { useCallback, useEffect, useState } from "react"

import { apiFetch, errorMessage } from "@/lib/api"
import type { Program } from "@/lib/types"

export function usePrograms() {
  const [programs, setPrograms] = useState<Program[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true)
    }
    setError(null)

    try {
      const data = await apiFetch<Program[]>("/programs")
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

  return { programs, loading, error, reload: load }
}
