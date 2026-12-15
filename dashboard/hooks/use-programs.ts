"use client"

import { useApiQuery } from "@/hooks/use-api-query"
import type { Program } from "@/lib/types"

export function usePrograms() {
  const { data, loading, error, reload } = useApiQuery<Program[]>("/programs")

  return { programs: data ?? [], loading, error, reload }
}
