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
import { formatDate } from "@/lib/format"
import type { Subdomain } from "@/lib/types"

type SubdomainsTableProps = {
  subdomains: Subdomain[]
  loading: boolean
  newOnly: boolean
}

export function SubdomainsTable({
  subdomains,
  loading,
  newOnly,
}: SubdomainsTableProps) {
  if (loading) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    )
  }

  if (subdomains.length === 0) {
    return (
      <EmptyState
        title={newOnly ? "No new subdomains" : "No subdomains yet"}
        description={
          newOnly
            ? "The latest completed scan did not discover any new hostnames."
            : "Queue a scan and wait for the worker to post results."
        }
      />
    )
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Hostname</TableHead>
          <TableHead>Sources</TableHead>
          <TableHead>First seen</TableHead>
          <TableHead>Last seen</TableHead>
          <TableHead>Status</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {subdomains.map((subdomain) => (
          <TableRow key={subdomain.id}>
            <TableCell className="font-mono text-xs">
              {subdomain.hostname}
            </TableCell>
            <TableCell>
              <SourceBadges sources={subdomain.sources} />
            </TableCell>
            <TableCell className="whitespace-nowrap text-muted-foreground">
              {formatDate(subdomain.first_seen)}
            </TableCell>
            <TableCell className="whitespace-nowrap text-muted-foreground">
              {formatDate(subdomain.last_seen)}
            </TableCell>
            <TableCell>
              {subdomain.is_new ? (
                <Badge variant="success">New</Badge>
              ) : (
                <Badge variant="muted">Seen</Badge>
              )}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
