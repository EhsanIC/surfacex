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
import {
  HostStatus,
  primaryService,
  uniqueTech,
} from "@/components/molecules/host-status"
import { TagList } from "@/components/molecules/tag-list"
import { formatDate, formatRelativeTime } from "@/lib/format"
import type { DataRow } from "@/lib/types"

type DataTableProps = {
  rows: DataRow[]
  loading: boolean
  filtered: boolean
  showProgram?: boolean
  onSelectHost?: (row: DataRow) => void
}

export function DataTable({
  rows,
  loading,
  filtered,
  showProgram = true,
  onSelectHost,
}: DataTableProps) {
  if (loading && rows.length === 0) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    )
  }

  if (rows.length === 0) {
    return (
      <EmptyState
        title={filtered ? "No hostnames match" : "No hostnames yet"}
        description={
          filtered
            ? "Change or clear the filters to see more results."
            : "Queue a discovery job and wait for the worker to post results."
        }
      />
    )
  }

  return (
    <Table aria-busy={loading} className={loading ? "opacity-60 transition-opacity" : "transition-opacity"}>
      <TableHeader>
        <TableRow>
          <TableHead>Host</TableHead>
          <TableHead className="hidden sm:table-cell">Status</TableHead>
          <TableHead>Title / Technologies</TableHead>
          <TableHead className="hidden md:table-cell">Last seen</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => {
          const primary = primaryService(row)
          return (
            <TableRow
              key={row.id}
              className={onSelectHost ? "cursor-pointer" : undefined}
              onClick={onSelectHost ? () => onSelectHost(row) : undefined}
              title={onSelectHost ? "Open host details" : undefined}
            >
              <TableCell>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="break-all font-mono text-xs">
                    {row.hostname}
                  </span>
                  {row.is_new ? (
                    <Badge variant="success">New</Badge>
                  ) : null}
                  {row.has_unacked_changes ? (
                    <Badge variant="warning">Changed</Badge>
                  ) : null}
                </div>
                {showProgram ? (
                  <Link
                    href={`/programs/${row.program_id}`}
                    className="text-[0.625rem] text-muted-foreground hover:underline"
                    title={`Open ${row.program_name}`}
                    onClick={(event) => event.stopPropagation()}
                  >
                    {row.program_name}
                  </Link>
                ) : null}
                <div className="mt-1 sm:hidden">
                  <HostStatus row={row} />
                </div>
              </TableCell>
              <TableCell className="hidden sm:table-cell">
                <HostStatus row={row} />
              </TableCell>
              <TableCell className="max-w-64">
                <div
                  className="truncate text-xs"
                  title={primary?.title ?? undefined}
                >
                  {primary?.title ?? "—"}
                </div>
                <div className="mt-1">
                  <TagList values={uniqueTech(row.http)} limit={2} />
                </div>
              </TableCell>
              <TableCell
                className="hidden whitespace-nowrap text-muted-foreground md:table-cell"
                title={formatDate(row.last_seen)}
              >
                {formatRelativeTime(row.last_seen)}
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}
