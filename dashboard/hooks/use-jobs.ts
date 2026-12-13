"use client"

import { useCallback, useEffect, useState } from "react"

import { errorMessage } from "@/lib/api"
import { cachedApiFetch } from "@/lib/query-cache"
import type { Job } from "@/lib/types"

type UseJobsOptions = {
  programId?: number
  limit?: number
}

export function useJobs({ programId, limit = 50 }: UseJobsOptions = {}) {
  const [jobs, setJobs] = useState<Job[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(
    async (silent = false, force = false) => {
      if (!silent) {
        setLoading(true)
      }
      setError(null)

      const params = new URLSearchParams({ limit: String(limit) })
      if (programId !== undefined) {
        params.set("program_id", String(programId))
      }

      try {
        const data = await cachedApiFetch<Job[]>(
          `/jobs?${params.toString()}`,
          { force }
        )
        setJobs(data)
      } catch (cause) {
        setError(errorMessage(cause))
      } finally {
        if (!silent) {
          setLoading(false)
        }
      }
    },
    [limit, programId]
  )

  useEffect(() => {
    void load()
  }, [load])

  const hasActiveJobs = jobs.some(
    (job) => job.status === "pending" || job.status === "running"
  )

  useEffect(() => {
    if (!hasActiveJobs) {
      return
    }

    const timer = window.setInterval(() => {
      if (document.hidden) {
        return
      }
      // Polling must see new rows, so it bypasses the cache.
      void load(true, true)
    }, 4000)

    return () => window.clearInterval(timer)
  }, [hasActiveJobs, load])

  const reload = useCallback(
    (silent = false) => load(silent, true),
    [load]
  )

  return { jobs, hasActiveJobs, loading, error, reload }
}
