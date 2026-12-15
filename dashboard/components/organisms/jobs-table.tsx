"use client"

import { Trash2Icon } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/atoms/button"
import { Skeleton } from "@/components/atoms/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/atoms/table"
import { EmptyState } from "@/components/molecules/empty-state"
import { FormMessage } from "@/components/molecules/form-message"
import { StatusBadge } from "@/components/molecules/status-badge"
import { apiFetch, errorMessage } from "@/lib/api"
import { formatDate, formatNumber } from "@/lib/format"
import type { Job } from "@/lib/types"

type JobsTableProps = {
  jobs: Job[]
  loading: boolean
  onRemoved?: () => void | Promise<void>
}

export function JobsTable({ jobs, loading, onRemoved }: JobsTableProps) {
  const [removingId, setRemovingId] = useState<number | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  async function removeJob(job: Job) {
    if (!onRemoved || removingId !== null) {
      return
    }
    if (
      !window.confirm(
        `Remove job #${job.id} for ${job.domain}? This cannot be undone.`
      )
    ) {
      return
    }

    setRemovingId(job.id)
    setActionError(null)
    try {
      await apiFetch<void>(`/jobs/${job.id}`, { method: "DELETE" })
      await onRemoved()
    } catch (cause) {
      setActionError(`Job #${job.id}: ${errorMessage(cause)}`)
    } finally {
      setRemovingId(null)
    }
  }

  if (loading && jobs.length === 0) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-12 w-full" />
      </div>
    )
  }

  if (jobs.length === 0) {
    return (
      <EmptyState
        title="No jobs yet"
        description="Open a program and queue a scan. The worker will pick it up from the API queue."
      />
    )
  }

  return (
    <div className="space-y-2">
      <FormMessage message={actionError} />

      <Table aria-busy={loading} className={loading ? "opacity-60 transition-opacity" : "transition-opacity"}>
        <TableHeader>
          <TableRow>
            <TableHead>Job</TableHead>
            <TableHead className="hidden md:table-cell">Program</TableHead>
            <TableHead>Domain</TableHead>
            <TableHead className="hidden lg:table-cell">Stage</TableHead>
            <TableHead>Status</TableHead>
            <TableHead className="hidden xl:table-cell">Counts</TableHead>
            <TableHead className="hidden lg:table-cell">Started</TableHead>
            <TableHead className="hidden xl:table-cell">Finished</TableHead>
            <TableHead className="hidden md:table-cell">Error</TableHead>
            {onRemoved ? (
              <TableHead className="text-right">Actions</TableHead>
            ) : null}
          </TableRow>
        </TableHeader>
        <TableBody>
          {jobs.map((job) => (
            <TableRow key={job.id}>
              <TableCell className="font-medium">#{job.id}</TableCell>
              <TableCell className="hidden whitespace-nowrap md:table-cell">
                {job.program_name}
              </TableCell>
              <TableCell className="font-mono text-xs">
                {job.domain}
                <div className="font-sans text-[0.625rem] text-muted-foreground lg:hidden">
                  {job.program_name} · {job.stages.join(", ") || "—"}
                </div>
              </TableCell>
              <TableCell className="hidden whitespace-nowrap lg:table-cell">
                {job.stages.join(", ") || "—"}
                {job.remaining_stages?.length > 0 ? (
                  <div className="text-[0.625rem] text-muted-foreground">
                    next: {job.remaining_stages.join(", ")}
                  </div>
                ) : null}
              </TableCell>
              <TableCell>
                <StatusBadge status={job.status} />
                {job.error ? (
                  <div
                    className={
                      job.status === "done"
                        ? "mt-1 max-w-40 truncate text-[0.625rem] text-amber-700 md:hidden dark:text-amber-300"
                        : "mt-1 max-w-40 truncate text-[0.625rem] text-destructive md:hidden"
                    }
                    title={job.error}
                  >
                    {job.error}
                  </div>
                ) : null}
              </TableCell>
              <TableCell className="hidden whitespace-nowrap text-muted-foreground xl:table-cell">
                {job.stages.includes("http")
                  ? `C ${formatNumber(job.checked)} · R ${formatNumber(job.responded)}`
                  : job.stages.includes("dns")
                    ? `R ${formatNumber(job.newly_resolved)} · No longer ${formatNumber(job.no_longer_resolving)}`
                    : `F ${formatNumber(job.found)} · N ${formatNumber(job.new)} · U ${formatNumber(job.updated)} · D ${formatNumber(job.dropped)}`}
              </TableCell>
              <TableCell className="hidden whitespace-nowrap text-muted-foreground lg:table-cell">
                {formatDate(job.started_at)}
              </TableCell>
              <TableCell className="hidden whitespace-nowrap text-muted-foreground xl:table-cell">
                {formatDate(job.finished_at)}
              </TableCell>
              <TableCell
                className={
                  job.error && job.status === "done"
                    ? "hidden max-w-56 truncate text-amber-700 md:table-cell dark:text-amber-300"
                    : "hidden max-w-56 truncate text-destructive md:table-cell"
                }
                title={job.error ?? undefined}
              >
                {job.error ?? "—"}
              </TableCell>
              {onRemoved ? (
                <TableCell className="text-right">
                  {job.status === "pending" ? (
                    <Button
                      size="xs"
                      variant="ghost"
                      className="text-muted-foreground hover:text-destructive"
                      onClick={() => void removeJob(job)}
                      disabled={removingId !== null}
                      title={`Remove pending job #${job.id}`}
                    >
                      <Trash2Icon />
                      {removingId === job.id ? "Removing…" : "Remove"}
                    </Button>
                  ) : (
                    <span className="text-muted-foreground">—</span>
                  )}
                </TableCell>
              ) : null}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
