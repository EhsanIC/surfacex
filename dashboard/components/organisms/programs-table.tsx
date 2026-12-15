import Link from "next/link"

import { buttonVariants } from "@/components/atoms/button"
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
import type { Program } from "@/lib/types"

type ProgramsTableProps = {
  programs: Program[]
  loading: boolean
}

export function ProgramsTable({ programs, loading }: ProgramsTableProps) {
  if (loading && programs.length === 0) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-12 w-full" />
      </div>
    )
  }

  if (programs.length === 0) {
    return (
      <EmptyState
        title="No programs yet"
        description="Create a program with at least one in-scope domain, then queue a subdomain scan."
      />
    )
  }

  return (
    <Table aria-busy={loading} className={loading ? "opacity-60 transition-opacity" : "transition-opacity"}>
      <TableHeader>
        <TableRow>
          <TableHead>Program</TableHead>
          <TableHead className="hidden md:table-cell">Scope</TableHead>
          <TableHead className="hidden lg:table-cell">Stages</TableHead>
          <TableHead>Hosts</TableHead>
          <TableHead className="hidden sm:table-cell">Created</TableHead>
          <TableHead className="text-right">Results</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {programs.map((program) => (
          <TableRow key={program.id}>
            <TableCell>
              <Link
                href={`/programs/${program.id}`}
                className="font-medium hover:underline"
              >
                {program.name}
              </Link>
              <div className="text-xs text-muted-foreground md:hidden">
                {program.scope.slice(0, 2).join(", ")}
                {program.scope.length > 2 ? ` +${program.scope.length - 2}` : ""}
              </div>
              <div className="text-xs text-muted-foreground">
                #{program.id}
              </div>
            </TableCell>
            <TableCell className="hidden md:table-cell">
              <TagList values={program.scope} limit={3} />
            </TableCell>
            <TableCell className="hidden lg:table-cell">
              <TagList values={program.enabled_stages} limit={2} />
            </TableCell>
            <TableCell>
              <div className="text-xs font-medium">
                {program.hosts_count ?? 0}
              </div>
              <div className="text-[0.625rem] text-muted-foreground">
                {program.live_count ?? 0} live
              </div>
            </TableCell>
            <TableCell className="hidden whitespace-nowrap text-muted-foreground sm:table-cell">
              {formatDate(program.created_at)}
            </TableCell>
            <TableCell className="text-right">
              <Link
                href={`/programs/${program.id}`}
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                Open
              </Link>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
