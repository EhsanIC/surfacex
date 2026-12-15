"use client"

import { useApiQuery } from "@/hooks/use-api-query"
import type { HttpSummary } from "@/lib/types"

export function useHttpSummary(programId: number, refreshInterval?: number) {
  const { data, loading, error, reload } = useApiQuery<HttpSummary>(
    `/programs/${programId}/http-summary`,
    { refreshInterval }
  )

  return { summary: data, loading, error, reload }
}
