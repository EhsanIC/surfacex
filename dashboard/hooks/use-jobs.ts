"use client"

import { useEffect, useMemo } from "react"

import { useApiQuery } from "@/hooks/use-api-query"
import type { Job } from "@/lib/types"

type UseJobsOptions = {
  programId?: number
  limit?: number
}

export function useJobs({ programId, limit = 50 }: UseJobsOptions = {}) {
  const path = useMemo(() => {
    const params = new URLSearchParams({ limit: String(limit) })
    if (programId !== undefined) {
      params.set("program_id", String(programId))
    }
    return `/jobs?${params.toString()}`
  }, [limit, programId])

  const { data, loading, error, reload } = useApiQuery<Job[]>(path)
  const jobs = useMemo(() => data ?? [], [data])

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
      void reload(true)
    }, 4000)

    return () => window.clearInterval(timer)
  }, [hasActiveJobs, reload])

  return { jobs, hasActiveJobs, loading, error, reload }
}
