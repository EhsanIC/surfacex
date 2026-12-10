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
import { StatusBadge } from "@/components/molecules/status-badge"
import { formatDate, formatNumber } from "@/lib/format"
import type { Job } from "@/lib/types"

type JobsTableProps = {
  jobs: Job[]
  loading: boolean
}

export function JobsTable({ jobs, loading }: JobsTableProps) {
  if (loading) {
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
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Job</TableHead>
          <TableHead>Program</TableHead>
          <TableHead>Domain</TableHead>
          <TableHead>Stage</TableHead>
          <TableHead>Status</TableHead>
          <TableHead>Counts</TableHead>
          <TableHead>Started</TableHead>
          <TableHead>Finished</TableHead>
          <TableHead>Error</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {jobs.map((job) => (
          <TableRow key={job.id}>
            <TableCell className="font-medium">#{job.id}</TableCell>
            <TableCell className="whitespace-nowrap">
              {job.program_name}
            </TableCell>
            <TableCell className="font-mono text-xs">{job.domain}</TableCell>
            <TableCell className="whitespace-nowrap">
              {job.stages.join(", ") || "—"}
            </TableCell>
            <TableCell>
              <StatusBadge status={job.status} />
            </TableCell>
            <TableCell className="whitespace-nowrap text-muted-foreground">
              {job.stages.includes("dns")
                ? `R ${formatNumber(job.newly_resolved)} · No longer ${formatNumber(job.no_longer_resolving)}`
                : `F ${formatNumber(job.found)} · N ${formatNumber(job.new)} · U ${formatNumber(job.updated)} · D ${formatNumber(job.dropped)}`}
            </TableCell>
            <TableCell className="whitespace-nowrap text-muted-foreground">
              {formatDate(job.started_at)}
            </TableCell>
            <TableCell className="whitespace-nowrap text-muted-foreground">
              {formatDate(job.finished_at)}
            </TableCell>
            <TableCell
              className={
                job.error && job.status === "done"
                  ? "max-w-56 truncate text-amber-700 dark:text-amber-300"
                  : "max-w-56 truncate text-destructive"
              }
              title={job.error ?? undefined}
            >
              {job.error ?? "—"}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
