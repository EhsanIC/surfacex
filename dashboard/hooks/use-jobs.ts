"use client"

import { useCallback, useEffect, useState } from "react"

import { apiFetch, errorMessage } from "@/lib/api"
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
    async (silent = false) => {
      if (!silent) {
        setLoading(true)
      }
      setError(null)

      const params = new URLSearchParams({ limit: String(limit) })
      if (programId !== undefined) {
        params.set("program_id", String(programId))
      }

      try {
        const data = await apiFetch<Job[]>(`/jobs?${params.toString()}`)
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
      void load(true)
    }, 4000)

    return () => window.clearInterval(timer)
  }, [hasActiveJobs, load])

  return { jobs, hasActiveJobs, loading, error, reload: load }
}
