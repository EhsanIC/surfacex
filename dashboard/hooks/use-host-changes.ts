"use client"

import { useCallback, useEffect, useRef, useState } from "react"

import { errorMessage } from "@/lib/api"
import { cachedApiFetch } from "@/lib/query-cache"
import type { Change, ChangeList } from "@/lib/types"

/**
 * Latest change events for one host (used by the host detail dialog).
 * Switching hosts quickly must not let a slower earlier response overwrite
 * the newer host's timeline, hence the request counter.
 */
export function useHostChanges(
  programId: number | null,
  hostname: string | null
) {
  const [items, setItems] = useState<Change[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const requestRef = useRef(0)

  const load = useCallback(
    async (force = false) => {
      const requestId = ++requestRef.current
      if (programId === null || hostname === null) {
        setItems([])
        setLoading(false)
        setError(null)
        return
      }

      setLoading(true)
      setError(null)
      const params = new URLSearchParams({
        hostname,
        limit: "50",
      })
      try {
        const data = await cachedApiFetch<ChangeList>(
          `/programs/${programId}/changes?${params.toString()}`,
          { force }
        )
        if (requestRef.current === requestId) {
          setItems(data.items)
        }
      } catch (cause) {
        if (requestRef.current === requestId) {
          setError(errorMessage(cause))
        }
      } finally {
        if (requestRef.current === requestId) {
          setLoading(false)
        }
      }
    },
    [hostname, programId]
  )

  useEffect(() => {
    void load()
  }, [load])

  const reload = useCallback(() => load(true), [load])

  return { items, loading, error, reload }
}
