"use client"

import { useApiQuery } from "@/hooks/use-api-query"
import type { DnsSummary } from "@/lib/types"

export function useDnsSummary(programId: number, refreshInterval?: number) {
  const { data, loading, error, reload } = useApiQuery<DnsSummary>(
    `/programs/${programId}/dns-summary`,
    { refreshInterval }
  )

  return { summary: data, loading, error, reload }
}
