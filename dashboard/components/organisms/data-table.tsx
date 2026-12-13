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
import { SourceBadges } from "@/components/molecules/source-badges"
import { TagList } from "@/components/molecules/tag-list"
import { formatDate, formatIps } from "@/lib/format"
import type { DataHttpService, DataRow } from "@/lib/types"

type DataTableProps = {
  rows: DataRow[]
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

function DnsBadge({ row }: { row: DataRow }) {
  const title = row.dns_checked_at
    ? `Last DNS check ${formatDate(row.dns_checked_at)}`
    : "DNS has not checked this hostname yet"

  if (!row.dns_checked_at) {
    return (
      <Badge variant="muted" title={title}>
        Not checked
      </Badge>
    )
  }
  if (row.resolved) {
    return (
      <Badge variant="success" title={title}>
        Resolves
      </Badge>
    )
  }
  return (
    <Badge variant="warning" title={title}>
      No DNS record
    </Badge>
  )
}

function primaryService(row: DataRow): DataHttpService | null {
  return (
    row.http.find((service) => service.port === 443 && !service.stale) ??
    row.http.find((service) => service.port === 443) ??
    row.http.find((service) => !service.stale) ??
    row.http[0] ??
    null
  )
}

function uniqueTech(services: DataHttpService[]): string[] {
  const seen = new Set<string>()
  const tech: string[] = []
  for (const service of services) {
    for (const value of service.tech) {
      if (!seen.has(value)) {
        seen.add(value)
        tech.push(value)
      }
    }
  }
  return tech
}

function servicePorts(services: DataHttpService[]): number[] {
  return Array.from(new Set(services.map((service) => service.port))).sort(
    (left, right) => left - right
  )
}

export function DataTable({ rows, loading, filtered }: DataTableProps) {
  if (loading) {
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
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Host</TableHead>
          <TableHead>DNS</TableHead>
          <TableHead>Sources</TableHead>
          <TableHead>HTTP</TableHead>
          <TableHead>Title</TableHead>
          <TableHead>Technologies</TableHead>
          <TableHead title="Open ports; the HTTP stage currently supplies them">
            Ports
          </TableHead>
          <TableHead>Last seen</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => {
          const primary = primaryService(row)
          const tech = uniqueTech(row.http)
          const ports = servicePorts(row.http)

          return (
            <TableRow key={row.id}>
              <TableCell>
                <Link
                  href={`/programs/${row.program_id}`}
                  className="break-all font-mono text-xs hover:underline"
                  title={`Open ${row.program_name}`}
                >
                  {row.hostname}
                </Link>
                <div className="text-[0.625rem] text-muted-foreground">
                  {row.program_name}
                </div>
              </TableCell>
              <TableCell>
                <div className="flex flex-wrap items-center gap-2">
                  <DnsBadge row={row} />
                  <span className="font-mono text-[0.625rem] break-all text-muted-foreground">
                    {formatIps(row.ips)}
                  </span>
                </div>
                {row.cname ? (
                  <div className="mt-1 font-mono text-[0.625rem] break-all text-muted-foreground">
                    CNAME {row.cname}
                  </div>
                ) : null}
              </TableCell>
              <TableCell>
                <SourceBadges sources={row.sources} />
              </TableCell>
              <TableCell>
                {row.http.length === 0 ? (
                  <span className="text-muted-foreground">—</span>
                ) : (
                  <div className="flex flex-wrap gap-1">
                    {row.http.map((service) => (
                      <Badge
                        key={service.port}
                        variant={statusVariant(service.status_code)}
                        className={service.stale ? "opacity-50" : undefined}
                        title={[
                          `${service.url} → ${service.final_url ?? service.url}`,
                          service.title,
                          service.wildcard ? "wildcard/parked" : null,
                          service.stale ? "stale (last check failed)" : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      >
                        <span className="font-mono">
                          {service.port} · {service.status_code ?? "—"}
                        </span>
                      </Badge>
                    ))}
                  </div>
                )}
              </TableCell>
              <TableCell
                className="max-w-64 truncate text-xs"
                title={primary?.title ?? undefined}
              >
                {primary?.title ?? "—"}
              </TableCell>
              <TableCell>
                <TagList values={tech} limit={3} />
              </TableCell>
              <TableCell className="font-mono text-xs">
                {ports.length > 0 ? ports.join(", ") : "—"}
              </TableCell>
              <TableCell className="whitespace-nowrap text-muted-foreground">
                {formatDate(row.last_seen)}
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}
