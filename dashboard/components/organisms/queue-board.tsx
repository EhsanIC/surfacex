"use client"

import Link from "next/link"
import { useEffect, useMemo, useRef, useState } from "react"
import { SearchIcon, XIcon } from "lucide-react"
import { cn } from "cn"

import { Badge } from "@/components/atoms/badge"
import { Button, buttonVariants } from "@/components/atoms/button"
import { Input } from "@/components/atoms/input"
import { Skeleton } from "@/components/atoms/skeleton"
import { EmptyState } from "@/components/molecules/empty-state"
import { formatDate, formatRelativeTime } from "@/lib/format"
import type { Job, JobStage, JobStatus, Program } from "@/lib/types"

type QueueRow = {
  key: string
  program: Program
  domain: string
}

const STAGE_ORDER: JobStage[] = ["subdomains", "dns", "ports", "http"]

const STAGE_LABELS: Record<JobStage, string> = {
  subdomains: "Discovery",
  dns: "DNS",
  ports: "Ports",
  http: "HTTP",
}

// Short labels keep the per-row action strip on one line as stages are added.
const STAGE_SHORT_LABELS: Record<JobStage, string> = {
  subdomains: "Disc",
  dns: "DNS",
  ports: "Ports",
  http: "HTTP",
}

type QueueBoardProps = {
  programs: Program[]
  jobs: Job[]
  loading: boolean
}

function rowKey(programId: number, domain: string): string {
  return `${programId}:${domain}`
}

function uniqueScope(program: Program): string[] {
  return Array.from(new Set(program.scope))
}

function enabledStagesFor(program: Program): JobStage[] {
  const enabled = new Set(program.enabled_stages)
  // Ports needs explicit per-program authorization on top of being enabled;
  // unauthorized programs neither show nor queue it (the API rejects it too).
  return STAGE_ORDER.filter(
    (stage) =>
      enabled.has(stage) && (stage !== "ports" || program.ports_authorized)
  )
}

function activeJobFor(
  jobs: Job[],
  programId: number,
  domain: string,
  stage: JobStage
): Job | undefined {
  return jobs.find(
    (job) =>
      job.program_id === programId &&
      job.domain === domain &&
      job.stages.includes(stage) &&
      (job.status === "pending" || job.status === "running")
  )
}

function readyStagesFor(
  program: Program,
  jobs: Job[],
  domain: string
): JobStage[] {
  return enabledStagesFor(program).filter(
    (stage) => !activeJobFor(jobs, program.id, domain, stage)
  )
}

function pendingStagesFor(
  program: Program,
  jobs: Job[],
  domain: string
): JobStage[] {
  return enabledStagesFor(program).filter(
    (stage) =>
      activeJobFor(jobs, program.id, domain, stage)?.status === "pending"
  )
}

// A row stays selectable while it has stages queued, so queued jobs can still
// be picked and cancelled from the sidebar.
function isSelectableRow(
  program: Program,
  jobs: Job[],
  domain: string
): boolean {
  return (
    readyStagesFor(program, jobs, domain).length > 0 ||
    pendingStagesFor(program, jobs, domain).length > 0
  )
}

function lastDoneJobFor(
  jobs: Job[],
  programId: number,
  domain: string,
  stage: JobStage
): Job | undefined {
  return jobs.find(
    (job) =>
      job.program_id === programId &&
      job.domain === domain &&
      job.stages.includes(stage) &&
      job.status === "done"
  )
}

function lastJobFor(
  jobs: Job[],
  programId: number,
  domain: string,
  stage: JobStage
): Job | undefined {
  // Job lists arrive newest first, so the first match is the latest attempt.
  return jobs.find(
    (job) =>
      job.program_id === programId &&
      job.domain === domain &&
      job.stages.includes(stage)
  )
}

type StageState = JobStatus | "never"

type StageSummary = {
  stage: JobStage
  state: StageState
  at: string | null
}

const STAGE_STATUS_LABELS: Record<StageState, string> = {
  pending: "Queued",
  running: "Running",
  done: "Done",
  failed: "Failed",
  never: "Never run",
}

const STAGE_STATUS_DOT: Record<StageState, string> = {
  pending: "bg-muted-foreground/40",
  running: "bg-amber-500",
  done: "bg-emerald-500",
  failed: "bg-destructive",
  never: "border border-muted-foreground/50 bg-transparent",
}

function stageSummaries(
  program: Program,
  jobs: Job[],
  domain: string
): StageSummary[] {
  return enabledStagesFor(program).map((stage) => {
    const active = activeJobFor(jobs, program.id, domain, stage)
    const latest = lastJobFor(jobs, program.id, domain, stage)
    const state = active?.status ?? latest?.status ?? "never"

    // An active job has no meaningful finish time yet, so its chip shows the
    // state word instead of a timestamp.
    const at =
      state === "pending" || state === "running"
        ? null
        : (latest?.finished_at ?? latest?.created_at ?? null)

    return { stage, state, at }
  })
}

function StageStatusChip({ summary }: { summary: StageSummary }) {
  const { stage, state, at } = summary
  const time =
    state === "pending"
      ? "queued"
      : state === "running"
        ? "running"
        : state === "failed"
          ? "failed"
          : state === "never"
            ? "never"
            : formatRelativeTime(at)
  const detail =
    state === "pending" || state === "running" || state === "never"
      ? `${STAGE_STATUS_LABELS[state]}`
      : `${STAGE_STATUS_LABELS[state]} ${formatRelativeTime(at)}`

  return (
    <span
      title={`${STAGE_LABELS[stage]}: ${detail}${
        at ? ` (${formatDate(at)})` : ""
      }`}
      suppressHydrationWarning
      className="inline-flex max-w-full items-center gap-1.5 border bg-muted/30 px-2 py-0.5 text-[0.625rem] leading-4 whitespace-nowrap"
    >
      <span
        aria-hidden
        className={cn(
          "size-1.5 shrink-0 rounded-full",
          STAGE_STATUS_DOT[state],
          state === "running" && "animate-pulse"
        )}
      />
      <span className="font-medium">{STAGE_LABELS[stage]}</span>
      <span
        className={cn(
          "truncate text-muted-foreground",
          state === "failed" && "text-destructive"
        )}
      >
        {time}
      </span>
    </span>
  )
}

function SelectionCheckbox({
  checked,
  indeterminate = false,
  onChange,
  disabled,
  label,
  className,
}: {
  checked: boolean
  indeterminate?: boolean
  onChange: (event: React.ChangeEvent<HTMLInputElement>) => void
  disabled?: boolean
  label: string
  className?: string
}) {
  const ref = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (ref.current) {
      ref.current.indeterminate = indeterminate
    }
  }, [indeterminate])

  return (
    <input
      ref={ref}
      type="checkbox"
      checked={checked}
      onChange={onChange}
      disabled={disabled}
      aria-label={label}
      onClick={(event) => event.stopPropagation()}
      className={cn(
        "size-4 shrink-0 cursor-pointer accent-primary disabled:cursor-not-allowed disabled:opacity-40",
        className
      )}
    />
  )
}

export function QueueBoard({
  programs,
  jobs,
  loading,
}: QueueBoardProps) {
  const [selected, setSelected] = useState<Set<string>>(() => new Set())
  const [filter, setFilter] = useState("")

  const allRows = useMemo<QueueRow[]>(() => {
    return programs.flatMap((program) =>
      uniqueScope(program).map((domain) => ({
        key: rowKey(program.id, domain),
        program,
        domain,
      }))
    )
  }, [programs])

  const groups = useMemo(() => {
    const text = filter.trim().toLowerCase()
    return programs
      .map((program) => {
        const domains = uniqueScope(program)
        if (!text) {
          return { program, domains }
        }
        const programMatches = program.name.toLowerCase().includes(text)
        return {
          program,
          domains: programMatches
            ? domains
            : domains.filter((domain) => domain.toLowerCase().includes(text)),
        }
      })
      .filter((group) => group.domains.length > 0)
  }, [programs, filter])

  const visibleRows = useMemo<QueueRow[]>(
    () =>
      groups.flatMap(({ program, domains }) =>
        domains.map((domain) => ({
          key: rowKey(program.id, domain),
          program,
          domain,
        }))
      ),
    [groups]
  )

  const selectedRows = useMemo(
    () => allRows.filter((row) => selected.has(row.key)),
    [allRows, selected]
  )

  const selectableVisible = visibleRows.filter(
    (row) => isSelectableRow(row.program, jobs, row.domain)
  )

  const neverScannedVisible = selectableVisible.filter((row) =>
    enabledStagesFor(row.program).every(
      (stage) => !lastDoneJobFor(jobs, row.program.id, row.domain, stage)
    )
  )

  const hasActiveJobForDomain = (programId: number, domain: string) =>
    jobs.some(
      (job) =>
        job.program_id === programId &&
        job.domain === domain &&
        (job.status === "pending" || job.status === "running")
    )

  // Domains an "All" run can start on: at least one enabled stage and no
  // active job yet (the API rejects chained runs on busy domains).
  const chainReadyCount = selectedRows.filter(
    (row) =>
      enabledStagesFor(row.program).length > 0 &&
      !hasActiveJobForDomain(row.program.id, row.domain)
  ).length

  const runningSelected = selectedRows.some((row) =>
    jobs.some(
      (job) =>
        job.program_id === row.program.id &&
        job.domain === row.domain &&
        job.status === "running"
    )
  )

  // Stages that at least one program can actually queue (enabled, and for
  // ports also authorized), so the per-stage buttons grow with new stages
  // instead of being hardcoded to discovery/DNS/HTTP.
  const knownStages = STAGE_ORDER.filter((stage) =>
    programs.some((program) => enabledStagesFor(program).includes(stage))
  )

  const readyByStage = new Map<JobStage, number>()
  for (const row of selectedRows) {
    for (const stage of readyStagesFor(row.program, jobs, row.domain)) {
      readyByStage.set(stage, (readyByStage.get(stage) ?? 0) + 1)
    }
  }

  const pendingSelected = selectedRows.reduce(
    (count, row) =>
      count +
      enabledStagesFor(row.program).filter(
        (stage) =>
          activeJobFor(jobs, row.program.id, row.domain, stage)?.status ===
          "pending"
      ).length,
    0
  )

  if (loading && programs.length === 0) {
    return (
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-3">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }

  if (programs.length === 0) {
    return (
      <EmptyState
        title="No programs yet"
        description="Create a program with at least one in-scope domain, then queue a scan here."
        action={
          <Link href="/programs" className={buttonVariants({ size: "sm" })}>
            Add a program
          </Link>
        }
      />
    )
  }

  function toggleRow(key: string, checked: boolean) {
    setSelected((current) => {
      const next = new Set(current)
      if (checked) {
        next.add(key)
      } else {
        next.delete(key)
      }
      return next
    })
  }

  function toggleProgram(
    program: Program,
    domains: string[],
    checked: boolean
  ) {
    setSelected((current) => {
      const next = new Set(current)
      for (const domain of domains) {
        const key = rowKey(program.id, domain)
        if (!checked) {
          next.delete(key)
        } else if (isSelectableRow(program, jobs, domain)) {
          next.add(key)
        }
      }
      return next
    })
  }

  function selectAllVisible() {
    setSelected((current) => {
      const next = new Set(current)
      for (const row of selectableVisible) {
        next.add(row.key)
      }
      return next
    })
  }

  function selectNeverScanned() {
    setSelected((current) => {
      const next = new Set(current)
      for (const row of neverScannedVisible) {
        next.add(row.key)
      }
      return next
    })
  }

  function clearSelection() {
    setSelected(new Set())
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-[220px] flex-1">
            <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
            <Input
              type="search"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              placeholder="Filter domains or programs"
              aria-label="Filter domains or programs"
              className="pl-8"
            />
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={selectAllVisible}
            disabled={selectableVisible.length === 0}
          >
            Select all scope ({selectableVisible.length})
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={selectNeverScanned}
            disabled={neverScannedVisible.length === 0}
          >
            Select never scanned ({neverScannedVisible.length})
          </Button>
        </div>

        {groups.length === 0 ? (
          <EmptyState
            title="No matching domains"
            description="Clear the filter or add a domain to a program scope."
          />
        ) : (
          <div className="space-y-3">
            {groups.map(({ program, domains }) => {
              const selectableDomains = domains.filter(
                (domain) => isSelectableRow(program, jobs, domain)
              )
              const selectedInProgram = domains.filter((domain) =>
                selected.has(rowKey(program.id, domain))
              ).length
              const allSelected =
                selectableDomains.length > 0 &&
                selectableDomains.every((domain) =>
                  selected.has(rowKey(program.id, domain))
                )
              const someSelected = selectedInProgram > 0 && !allSelected

              return (
                <div
                  key={program.id}
                  className="overflow-hidden border bg-card"
                >
                  <div className="flex min-h-10 items-center gap-3 bg-muted/40 px-4 py-2.5">
                    <SelectionCheckbox
                      checked={allSelected}
                      indeterminate={someSelected}
                      onChange={(event) =>
                        toggleProgram(
                          program,
                          domains,
                          event.target.checked
                        )
                      }
                      disabled={selectableDomains.length === 0}
                      label={`Select all ${program.name} domains`}
                    />
                    <Link
                      href={`/programs/${program.id}`}
                      className="text-xs font-semibold hover:underline"
                    >
                      {program.name}
                    </Link>
                    <span className="ml-auto text-[0.6875rem] text-muted-foreground">
                      {selectedInProgram} of {domains.length} selected
                    </span>
                  </div>

                  {domains.map((domain) => {
                    const key = rowKey(program.id, domain)
                    const isSelected = selected.has(key)
                    const summary = stageSummaries(program, jobs, domain)
                    const running = summary.filter(
                      (item) => item.state === "running"
                    )
                    const queued = summary.filter(
                      (item) => item.state === "pending"
                    )
                    const canSelect =
                      isSelectableRow(program, jobs, domain)

                    return (
                      <div
                        key={key}
                        onClick={() => {
                          if (!canSelect) return
                          toggleRow(key, !isSelected)
                        }}
                        className={cn(
                          "grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-x-3 gap-y-2 border-t px-4 py-2.5 transition-colors hover:bg-muted/20 md:min-h-[56px] md:grid-cols-[auto_minmax(0,1fr)_minmax(0,1.4fr)_7rem] md:items-center md:gap-4 md:py-2",
                          canSelect ? "cursor-pointer" : "cursor-default",
                          isSelected &&
                            "bg-primary/5 hover:bg-primary/10"
                        )}
                      >
                        <SelectionCheckbox
                          checked={isSelected}
                          onChange={(event) =>
                            toggleRow(key, event.target.checked)
                          }
                          disabled={!canSelect}
                          label={`Select ${domain}`}
                          className="row-span-2 mt-0.5 md:row-span-1 md:mt-0"
                        />

                        <span
                          className="min-w-0 truncate text-sm font-semibold"
                          title={domain}
                        >
                          {domain}
                        </span>

                        {/* Per-stage state and last run live in their own row
                            so more detail can be added without crowding the
                            domain name or wrapping into the status column. */}
                        <div className="col-start-2 row-start-2 flex min-w-0 flex-wrap items-center gap-1 md:col-auto md:row-auto">
                          {summary.length === 0 ? (
                            <Badge variant="muted">No stage enabled</Badge>
                          ) : (
                            summary.map((item) => (
                              <StageStatusChip
                                key={item.stage}
                                summary={item}
                              />
                            ))
                          )}
                        </div>

                        <div className="col-start-3 row-start-1 flex items-center justify-end md:col-auto md:row-auto md:justify-start">
                          {running.length > 0 ? (
                            <Badge
                              variant="warning"
                              title={`Running: ${running
                                .map((item) => STAGE_LABELS[item.stage])
                                .join(", ")}`}
                            >
                              Running
                              {running.length > 1 ? ` ${running.length}` : ""}
                            </Badge>
                          ) : queued.length > 0 ? (
                            <Badge
                              variant="muted"
                              title={`Queued: ${queued
                                .map((item) => STAGE_LABELS[item.stage])
                                .join(", ")}`}
                            >
                              Queued
                              {queued.length > 1 ? ` ${queued.length}` : ""}
                            </Badge>
                          ) : summary.length > 0 ? (
                            <Badge variant="outline">Idle</Badge>
                          ) : null}
                        </div>
                      </div>
                    )
                  })}
                </div>
              )
            })}
          </div>
        )}
      </div>

      <aside
        className="space-y-4 self-start border bg-card p-4 xl:sticky xl:top-6"
        aria-label="Queue actions"
      >
        <div className="space-y-1">
          <h2 className="font-heading text-sm font-semibold">
            {selectedRows.length} selected, {chainReadyCount} chain
            {chainReadyCount === 1 ? "" : "s"} ready
          </h2>
          <p className="text-xs text-muted-foreground">
            All runs a domain’s enabled stages in order as one chain: each
            next stage is queued only when the previous one completes
            successfully. Domains with a job already running or queued are
            skipped.
          </p>
          <p className="text-xs text-muted-foreground">
            This is a read-only mockup. Queueing and cancelling jobs is
            disabled.
          </p>
        </div>

        <div className="space-y-2">
          {selectedRows.length === 0 ? (
            <p className="border border-dashed px-3 py-6 text-center text-xs text-muted-foreground">
              Tick a domain to build the queue.
            </p>
          ) : (
            selectedRows.map((row) => {
              return (
                <div
                  key={row.key}
                  className="flex items-center justify-between gap-3 border-t py-2 first:border-t-0 first:pt-0"
                >
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-xs font-medium">
                      {row.domain}
                    </div>
                    <div className="truncate text-[0.625rem] text-muted-foreground">
                      {row.program.name}
                    </div>
                  </div>
                  {/* One chip per enabled stage: click an idle stage to queue
                      it, or click a queued stage to cancel it. New stages add
                      a chip instead of another row of buttons. */}
                  <div
                    className="flex max-w-full shrink-0 items-center gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
                    role="group"
                    aria-label={`Stages for ${row.domain}`}
                  >
                    {enabledStagesFor(row.program).length === 0 ? (
                      <span className="text-[0.625rem] text-muted-foreground">
                        No stage
                      </span>
                    ) : (
                      enabledStagesFor(row.program).map((stage) => {
                        const job = activeJobFor(
                          jobs,
                          row.program.id,
                          row.domain,
                          stage
                        )

                        if (job?.status === "running") {
                          return (
                            <Badge
                              key={stage}
                              variant="warning"
                              title={`${STAGE_LABELS[stage]} is running`}
                            >
                              <span
                                aria-hidden
                                className="size-1.5 animate-pulse rounded-full bg-amber-500"
                              />
                              {STAGE_SHORT_LABELS[stage]}
                            </Badge>
                          )
                        }

                        if (job?.status === "pending") {
                          return (
                            <Button
                              key={stage}
                              size="xs"
                              variant="outline"
                              className="border-dashed text-muted-foreground hover:border-destructive hover:text-destructive"
                              disabled
                              title="Cancelling queued jobs is disabled in the mockup demo"
                              aria-label={`Cancel queued ${STAGE_LABELS[stage]} job for ${row.domain}`}
                            >
                              <XIcon className="size-3" />
                              {STAGE_SHORT_LABELS[stage]}
                            </Button>
                          )
                        }

                        return (
                          <Button
                            key={stage}
                            size="xs"
                            variant="outline"
                            disabled
                            title={`Queueing jobs is disabled in the mockup demo`}
                            aria-label={`Queue ${STAGE_LABELS[stage]} job for ${row.domain}`}
                          >
                            {STAGE_SHORT_LABELS[stage]}
                          </Button>
                        )
                      })
                    )}
                  </div>
                </div>
              )
            })
          )}
        </div>

        <div className="space-y-2">
          <Button
            className="w-full"
            size="lg"
            disabled
            title="Queueing jobs is disabled in the mockup demo"
          >
            All stages (chained)
            {chainReadyCount > 0 ? ` (${chainReadyCount})` : ""}
          </Button>
          <div className="grid grid-cols-3 gap-2">
            {knownStages.map((stage) => {
              const count = readyByStage.get(stage) ?? 0
              return (
                <Button
                  key={stage}
                  variant="outline"
                  size="lg"
                  className="px-2 text-xs"
                  disabled
                  title={`Queueing jobs is disabled in the mockup demo`}
                >
                  {STAGE_LABELS[stage]} ({count})
                </Button>
              )
            })}
          </div>
          {runningSelected ? (
            <p className="text-[0.625rem] text-muted-foreground">
              Running jobs can’t be cancelled — cancel the next pending stage
              instead.
            </p>
          ) : null}
          <Button
            className="w-full"
            size="lg"
            variant="destructive"
            disabled
            title="Cancelling jobs is disabled in the mockup demo"
          >
            Cancel selected
            {pendingSelected > 0 ? ` (${pendingSelected})` : ""}
          </Button>
          <Button
            className="w-full"
            variant="ghost"
            onClick={clearSelection}
            disabled={selected.size === 0}
          >
            Clear selection
          </Button>
        </div>
      </aside>
    </div>
  )
}
