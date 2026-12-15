import Link from "next/link"

import { Badge } from "@/components/atoms/badge"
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
import { TagList } from "@/components/molecules/tag-list"
import { formatDate, formatRelativeTime } from "@/lib/format"
import type { DataService } from "@/lib/types"

type DataServicesTableProps = {
  rows: DataService[]
  loading: boolean
  filtered: boolean
}

function statusVariant(
  code: number | null
): "success" | "warning" | "destructive" | "muted" {
  if (code === null) {
    return "muted"
  }
  if (code >= 200 && code < 300) {
    return "success"
  }
  if (code >= 300 && code < 400) {
    return "warning"
  }
  if (code >= 400) {
    return "destructive"
  }
  return "muted"
}

export function DataServicesTable({
  rows,
  loading,
  filtered,
}: DataServicesTableProps) {
  if (loading && rows.length === 0) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    )
  }

  if (rows.length === 0) {
    return (
      <EmptyState
        title={filtered ? "No services match" : "No web services yet"}
        description={
          filtered
            ? "Change or clear the search to see more results."
            : "Run DNS, then an HTTP job, to probe web services."
        }
      />
    )
  }

  return (
    <Table aria-busy={loading} className={loading ? "opacity-60 transition-opacity" : "transition-opacity"}>
      <TableHeader>
        <TableRow>
          <TableHead>Host</TableHead>
          <TableHead>Port</TableHead>
          <TableHead>Status</TableHead>
          <TableHead>Title / Technologies</TableHead>
          <TableHead className="hidden lg:table-cell">Final URL</TableHead>
          <TableHead className="hidden md:table-cell">Last checked</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => (
          <TableRow key={row.id}>
            <TableCell>
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="break-all font-mono text-xs">
                  {row.hostname}
                </span>
                {row.is_new ? <Badge variant="success">New</Badge> : null}
                {row.changed ? (
                  <Badge variant="warning">Changed</Badge>
                ) : null}
                {row.stale ? <Badge variant="muted">Stale</Badge> : null}
                {row.wildcard ? (
                  <Badge variant="muted">Wildcard</Badge>
                ) : null}
              </div>
              <Link
                href={`/programs/${row.program_id}`}
                className="text-[0.625rem] text-muted-foreground hover:underline"
                title={`Open ${row.program_name}`}
              >
                {row.program_name}
              </Link>
            </TableCell>
            <TableCell className="whitespace-nowrap font-mono text-xs">
              {row.port}/{row.scheme}
            </TableCell>
            <TableCell>
              <Badge variant={statusVariant(row.status_code)}>
                {row.status_code ?? "—"}
              </Badge>
            </TableCell>
            <TableCell className="max-w-64">
              <div className="truncate text-xs" title={row.title ?? undefined}>
                {row.title ?? "—"}
              </div>
              <div className="mt-1">
                <TagList values={row.tech} limit={2} />
              </div>
            </TableCell>
            <TableCell className="hidden max-w-48 lg:table-cell">
              <span className="block truncate font-mono text-[0.625rem] text-muted-foreground" title={row.final_url ?? undefined}>
                {row.final_url ?? row.url}
              </span>
            </TableCell>
            <TableCell
              className="hidden whitespace-nowrap text-muted-foreground md:table-cell"
              title={formatDate(row.last_checked_at)}
            >
              {formatRelativeTime(row.last_checked_at)}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
