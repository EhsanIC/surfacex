"use client"

import { useMemo } from "react"

import { useApiQuery } from "@/hooks/use-api-query"
import type { Change, ChangeList } from "@/lib/types"

/** Latest change events for one host (used by the host detail dialog). */
export function useHostChanges(
  programId: number | null,
  hostname: string | null
) {
  const path = useMemo(() => {
    if (programId === null || hostname === null) {
      return null
    }
    const params = new URLSearchParams({
      hostname,
      limit: "50",
    })
    return `/programs/${programId}/changes?${params.toString()}`
  }, [hostname, programId])

  const { data, loading, error, reload } = useApiQuery<ChangeList>(path)

  return {
    items: data?.items ?? ([] as Change[]),
    loading,
    error,
    reload,
  }
}
