import {
  ArrowDownIcon,
  ArrowUpIcon,
  CornerDownRightIcon,
  SearchIcon,
} from "lucide-react"

import { Badge } from "@/components/atoms/badge"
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
import { TagList } from "@/components/molecules/tag-list"
import { formatDate } from "@/lib/format"
import type { HttpService, HttpSort } from "@/lib/types"

type HttpServicesTableProps = {
  services: HttpService[]
  loading: boolean
  filtered: boolean
  sort: HttpSort
  order: "asc" | "desc"
  onSort: (column: HttpSort) => void
  onFindSubdomain: (hostname: string) => void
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

function SortHead({
  label,
  column,
  sort,
  order,
  onSort,
  className,
}: {
  label: string
  column: HttpSort
  sort: HttpSort
  order: "asc" | "desc"
  onSort: (column: HttpSort) => void
  className?: string
}) {
  const active = sort === column
  return (
    <TableHead className={className}>
      <button
        type="button"
        onClick={() => onSort(column)}
        className="inline-flex items-center gap-1 hover:text-foreground"
        title={`Sort by ${label.toLowerCase()}`}
      >
        {label}
        {active ? (
          order === "asc" ? (
            <ArrowUpIcon className="size-3" />
          ) : (
            <ArrowDownIcon className="size-3" />
          )
        ) : null}
      </button>
    </TableHead>
  )
}

export function HttpServicesTable({
  services,
  loading,
  filtered,
  sort,
  order,
  onSort,
  onFindSubdomain,
}: HttpServicesTableProps) {
  if (loading && services.length === 0) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    )
  }

  if (services.length === 0) {
    return (
      <EmptyState
        title={filtered ? "No services match" : "No web services yet"}
        description={
          filtered
            ? "Change or clear the filters to see more results."
            : "Queue an HTTP job and wait for the worker to post results."
        }
      />
    )
  }

  return (
    <Table aria-busy={loading} className={loading ? "opacity-60 transition-opacity" : "transition-opacity"}>
      <TableHeader>
        <TableRow>
          <TableHead>Host</TableHead>
          <SortHead
            label="Status"
            column="status"
            sort={sort}
            order={order}
            onSort={onSort}
          />
          <SortHead
            label="Title"
            column="title"
            sort={sort}
            order={order}
            onSort={onSort}
          />
          <SortHead
            label="Technologies"
            column="tech"
            sort={sort}
            order={order}
            onSort={onSort}
            className="hidden md:table-cell"
          />
          <SortHead
            label="Final URL"
            column="final_url"
            sort={sort}
            order={order}
            onSort={onSort}
            className="hidden lg:table-cell"
          />
          <TableHead className="hidden xl:table-cell">Last checked</TableHead>
          <TableHead className="text-right">Subdomain</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {services.map((service) => {
          const dimmed = service.redirects_to_sibling || service.stale
          return (
            <TableRow
              key={service.id}
              className={dimmed ? "opacity-60" : undefined}
              title={
                service.redirects_to_sibling
                  ? `${service.hostname}:${service.port} redirects to the same host's other port`
                  : undefined
              }
            >
              <TableCell className="font-mono text-xs">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="break-all">{service.hostname}</span>
                  <span className="text-muted-foreground">
                    :{service.port}
                  </span>
                  {service.is_new ? (
                    <Badge variant="success">New</Badge>
                  ) : null}
                  {service.changed ? (
                    <Badge variant="warning">Changed</Badge>
                  ) : null}
                  {service.stale ? (
                    <Badge variant="muted">Stale</Badge>
                  ) : null}
                  {service.wildcard ? (
                    <Badge variant="muted">Wildcard</Badge>
                  ) : null}
                </div>
                <div className="text-[0.625rem] text-muted-foreground">
                  {service.scheme}
                </div>
              </TableCell>
              <TableCell>
                <Badge variant={statusVariant(service.status_code)}>
                  {service.status_code ?? "—"}
                </Badge>
              </TableCell>
              <TableCell
                className="max-w-64 truncate text-xs"
                title={service.title ?? undefined}
              >
                {service.title ?? "—"}
              </TableCell>
              <TableCell className="hidden md:table-cell">
                <TagList values={service.tech} limit={3} />
              </TableCell>
              <TableCell
                className="hidden max-w-64 truncate font-mono text-xs text-muted-foreground lg:table-cell"
                title={service.final_url ?? undefined}
              >
                {service.final_url ? (
                  <span className="inline-flex items-center gap-1">
                    <CornerDownRightIcon className="size-3 shrink-0" />
                    {service.final_url}
                  </span>
                ) : (
                  "—"
                )}
              </TableCell>
              <TableCell className="hidden whitespace-nowrap text-muted-foreground xl:table-cell">
                {formatDate(service.last_checked_at)}
              </TableCell>
              <TableCell className="text-right">
                <Button
                  size="xs"
                  variant="ghost"
                  onClick={() => onFindSubdomain(service.hostname)}
                  title={`Show ${service.hostname} in subdomains`}
                >
                  <SearchIcon />
                  <span className="hidden sm:inline">Find</span>
                </Button>
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}
