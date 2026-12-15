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
import { formatDate, formatIps } from "@/lib/format"
import type { Subdomain } from "@/lib/types"

type SubdomainsTableProps = {
  subdomains: Subdomain[]
  loading: boolean
  newOnly: boolean
}

function DnsBadge({ subdomain }: { subdomain: Subdomain }) {
  if (!subdomain.dns_checked_at) {
    return <Badge variant="muted">Not checked</Badge>
  }
  if (subdomain.resolved) {
    return <Badge variant="success">Resolves</Badge>
  }
  return <Badge variant="warning">No DNS record</Badge>
}

export function SubdomainsTable({
  subdomains,
  loading,
  newOnly,
}: SubdomainsTableProps) {
  if (loading && subdomains.length === 0) {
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
            : "Queue a discovery job and wait for the worker to post results."
        }
      />
    )
  }

  return (
    <Table aria-busy={loading} className={loading ? "opacity-60 transition-opacity" : "transition-opacity"}>
      <TableHeader>
        <TableRow>
          <TableHead>Hostname</TableHead>
          <TableHead className="hidden lg:table-cell">Sources</TableHead>
          <TableHead>DNS</TableHead>
          <TableHead className="hidden md:table-cell">IPs</TableHead>
          <TableHead className="hidden lg:table-cell">CNAME</TableHead>
          <TableHead className="hidden xl:table-cell">First seen</TableHead>
          <TableHead className="hidden xl:table-cell">Last seen</TableHead>
          <TableHead className="hidden md:table-cell">Last resolved</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {subdomains.map((subdomain) => (
          <TableRow key={subdomain.id}>
            <TableCell className="font-mono text-xs">
              {subdomain.hostname}
              {subdomain.is_new ? (
                <Badge variant="success" className="ml-2">
                  New
                </Badge>
              ) : null}
            </TableCell>
            <TableCell className="hidden lg:table-cell">
              <SourceBadges sources={subdomain.sources} />
            </TableCell>
            <TableCell>
              <DnsBadge subdomain={subdomain} />
              <div className="mt-1 font-mono text-[0.625rem] text-muted-foreground md:hidden">
                {formatIps(subdomain.ips)}
              </div>
            </TableCell>
            <TableCell className="hidden font-mono text-xs text-muted-foreground md:table-cell">
              {formatIps(subdomain.ips)}
            </TableCell>
            <TableCell className="hidden font-mono text-xs text-muted-foreground lg:table-cell">
              {subdomain.cname ?? "—"}
            </TableCell>
            <TableCell className="hidden whitespace-nowrap text-muted-foreground xl:table-cell">
              {formatDate(subdomain.first_seen)}
            </TableCell>
            <TableCell className="hidden whitespace-nowrap text-muted-foreground xl:table-cell">
              {formatDate(subdomain.last_seen)}
            </TableCell>
            <TableCell className="hidden whitespace-nowrap text-muted-foreground md:table-cell">
              {formatDate(subdomain.last_resolved_at)}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
