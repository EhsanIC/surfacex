"use client"

import { useCallback, useEffect, useState } from "react"

import { apiFetch } from "@/lib/api"
import type { DataRow } from "@/lib/types"

function readHostIdFromUrl(): number | null {
  const raw = new URLSearchParams(window.location.search).get("host")
  const parsed = raw ? Number(raw) : NaN
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null
}

function writeHostIdToUrl(id: number | null) {
  const params = new URLSearchParams(window.location.search)
  if (id === null) {
    params.delete("host")
  } else {
    params.set("host", String(id))
  }
  const query = params.toString()
  window.history.replaceState(
    null,
    "",
    query ? `${window.location.pathname}?${query}` : window.location.pathname
  )
}

/**
 * Host-detail selection backed by the `?host=<subdomain id>` URL param, so a
 * host can be deep-linked. Rows come from the current list when present;
 * otherwise the single host is fetched by id (e.g. after a refresh, or when
 * the host is on another page of the list).
 */
export function useHostSelection(rows: DataRow[]) {
  const [hostId, setHostId] = useState<number | null>(null)
  const [fetchedRow, setFetchedRow] = useState<DataRow | null>(null)

  useEffect(() => {
    setHostId(readHostIdFromUrl())
  }, [])

  const listedRow =
    hostId === null ? undefined : rows.find((row) => row.id === hostId)
  const selectedRow: DataRow | null =
    listedRow ?? (fetchedRow && fetchedRow.id === hostId ? fetchedRow : null)

  useEffect(() => {
    if (hostId === null || listedRow) {
      return
    }
    let cancelled = false
    void apiFetch<DataRow[]>(`/data?id=${hostId}`)
      .then((matches) => {
        if (!cancelled && matches[0]) {
          setFetchedRow(matches[0])
        }
      })
      .catch(() => {
        // Keep the sheet closed; the list itself surfaces API errors.
      })
    return () => {
      cancelled = true
    }
  }, [hostId, listedRow])

  const selectHost = useCallback((row: DataRow) => {
    setFetchedRow(row)
    setHostId(row.id)
    writeHostIdToUrl(row.id)
  }, [])

  const closeHost = useCallback(() => {
    setHostId(null)
    setFetchedRow(null)
    writeHostIdToUrl(null)
  }, [])

  const currentIndex =
    hostId === null ? -1 : rows.findIndex((row) => row.id === hostId)

  const selectAdjacent = useCallback(
    (delta: number) => {
      if (currentIndex < 0) {
        return
      }
      const target = rows[currentIndex + delta]
      if (target) {
        selectHost(target)
      }
    },
    [currentIndex, rows, selectHost]
  )

  const selectPrevious = useCallback(
    () => selectAdjacent(-1),
    [selectAdjacent]
  )
  const selectNext = useCallback(() => selectAdjacent(1), [selectAdjacent])

  return {
    selectedRow,
    selectHost,
    closeHost,
    canPrevious: currentIndex > 0,
    canNext: currentIndex >= 0 && currentIndex < rows.length - 1,
    selectPrevious,
    selectNext,
  }
}
