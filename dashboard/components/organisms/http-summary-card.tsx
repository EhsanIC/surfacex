import { AlertTriangleIcon } from "lucide-react"

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/atoms/card"
import { Skeleton } from "@/components/atoms/skeleton"
import { formatDate, formatNumber } from "@/lib/format"
import type { HttpSummary } from "@/lib/types"

type HttpSummaryCardProps = {
  summary: HttpSummary | null
  loading: boolean
  error: string | null
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="space-y-0.5">
      <div className="text-[0.625rem] text-muted-foreground uppercase">
        {label}
      </div>
      <div className="font-heading text-sm font-semibold">{value}</div>
    </div>
  )
}

export function HttpSummaryCard({
  summary,
  loading,
  error,
}: HttpSummaryCardProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Web services</CardTitle>
        <CardDescription>
          Display only. Queue an HTTP job from the Queue page.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {loading ? (
          <Skeleton className="h-20 w-full" />
        ) : error ? (
          <p className="text-xs text-destructive">{error}</p>
        ) : summary ? (
          <>
            <div className="grid grid-cols-2 gap-3">
              <Stat label="Services" value={formatNumber(summary.total)} />
              <Stat label="Live" value={formatNumber(summary.live)} />
              <Stat label="Stale" value={formatNumber(summary.stale)} />
              <Stat
                label="Wildcard/parked"
                value={formatNumber(summary.wildcard)}
              />
            </div>
            <div className="space-y-1 text-xs text-muted-foreground">
              <div>
                Last HTTP job: {formatDate(summary.last_scan_at)}
                {summary.last_scan_at ? (
                  <span>
                    {" "}
                    ·{" "}
                    {summary.last_error
                      ? "Completed with warning"
                      : "Completed"}
                  </span>
                ) : null}
              </div>
              <div>
                Checked: {formatNumber(summary.last_checked)} · Responded:{" "}
                {formatNumber(summary.last_responded)}
              </div>
              <div>
                New: {formatNumber(summary.new)} · Changed:{" "}
                {formatNumber(summary.changed)}
              </div>
            </div>
            {summary.last_error ? (
              <div className="flex items-start gap-2 border border-amber-500/30 bg-amber-500/5 px-2.5 py-2 text-xs text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
                <AlertTriangleIcon className="mt-0.5 size-3.5 shrink-0" />
                <span>
                  Last HTTP run reported an issue: {summary.last_error}
                </span>
              </div>
            ) : null}
          </>
        ) : (
          <p className="text-xs text-muted-foreground">
            No HTTP activity yet.
          </p>
        )}
      </CardContent>
    </Card>
  )
}
