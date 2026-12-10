"use client"

import Link from "next/link"
import { useEffect, useMemo, useRef, useState } from "react"
import { SearchIcon } from "lucide-react"
import { cn } from "cn"

import { Badge } from "@/components/atoms/badge"
import { Button, buttonVariants } from "@/components/atoms/button"
import { Input } from "@/components/atoms/input"
import { Skeleton } from "@/components/atoms/skeleton"
import { Spinner } from "@/components/atoms/spinner"
import { EmptyState } from "@/components/molecules/empty-state"
import { FormMessage } from "@/components/molecules/form-message"
import { ApiError, apiFetch, errorMessage } from "@/lib/api"
import { formatRelativeTime } from "@/lib/format"
import type { Job, JobStage, Program } from "@/lib/types"

type QueueMode = "discovery" | "dns" | "both"

type QueueRow = {
  key: string
  program: Program
  domain: string
}

type ModeConfig = {
  label: string
  stages: JobStage[]
  description: string
  summary: string
}

const MODE_CONFIG: Record<QueueMode, ModeConfig> = {
  discovery: {
    label: "Subdomain discovery",
    stages: ["subdomains"],
    description:
      "Passive sources only. Each selected domain becomes its own discovery job.",
    summary:
      "Subdomain discovery, one job per domain. Domains with an active discovery job are skipped.",
  },
  dns: {
    label: "DNS resolution",
    stages: ["dns"],
    description:
      "Resolves stored hostnames with dnsx. Run discovery first for a new domain.",
    summary:
      "DNS resolution, one job per domain. Domains with an active DNS job are skipped.",
  },
  both: {
    label: "Discovery + DNS",
    stages: ["subdomains", "dns"],
    description:
      "Queues discovery first, then DNS for each domain. Two jobs per domain.",
    summary:
      "Discovery and DNS, two jobs per domain. Discovery is queued first so DNS can resolve the new hosts.",
  },
}

const MODE_ORDER: QueueMode[] = ["discovery", "dns", "both"]

const STAGE_LABELS: Record<JobStage, string> = {
  subdomains: "Discovery",
  dns: "DNS",
}

type QueueBoardProps = {
  programs: Program[]
  jobs: Job[]
  loading: boolean
  onChanged: () => void | Promise<void>
}

type Notice = {
  message: string
  variant: "success" | "destructive"
}

function rowKey(programId: number, domain: string): string {
  return `${programId}:${domain}`
}

function uniqueScope(program: Program): string[] {
  return Array.from(new Set(program.scope))
}

function stagesForMode(program: Program, mode: QueueMode): JobStage[] {
  const enabled = new Set(program.enabled_stages)
  return MODE_CONFIG[mode].stages.filter((stage) => enabled.has(stage))
}

function readyStagesFor(
  program: Program,
  mode: QueueMode,
  jobs: Job[],
  domain: string
): JobStage[] {
  return stagesForMode(program, mode).filter(
    (stage) => !activeJobFor(jobs, program.id, domain, stage)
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

function hintFor(
  stages: JobStage[],
  lastDiscovery: Job | undefined,
  lastDns: Job | undefined
): string {
  const parts: string[] = []
  if (stages.includes("subdomains")) {
    parts.push(
      lastDiscovery
        ? `Last discovery ${formatRelativeTime(
            lastDiscovery.finished_at ?? lastDiscovery.created_at
          )}`
        : "Discovery not run yet"
    )
  }
  if (stages.includes("dns")) {
    parts.push(
      lastDns
        ? `Last DNS ${formatRelativeTime(
            lastDns.finished_at ?? lastDns.created_at
          )}`
        : "DNS not checked yet"
    )
  }
  return parts.length > 0
    ? parts.join(" · ")
    : "No stage enabled for this program"
}

function queueButtonLabel(
  mode: QueueMode,
  readyStages: JobStage[]
): string {
  if (readyStages.length === 0) {
    return "Queued"
  }
  if (readyStages.length > 1) {
    return "Queue both"
  }
  if (mode === "both") {
    return readyStages[0] === "dns" ? "Queue DNS" : "Queue discovery"
  }
  return "Queue only"
}

async function mapWithConcurrency<T>(
  items: T[],
  limit: number,
  worker: (item: T) => Promise<void>
): Promise<void> {
  let next = 0
  const runners = Array.from(
    { length: Math.min(limit, items.length) },
    async () => {
      while (next < items.length) {
        const index = next
        next += 1
        await worker(items[index])
      }
    }
  )
  await Promise.all(runners)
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
  onChanged,
}: QueueBoardProps) {
  const [mode, setMode] = useState<QueueMode>("discovery")
  const [selected, setSelected] = useState<Set<string>>(() => new Set())
  const [filter, setFilter] = useState("")
  const [busy, setBusy] = useState(false)
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [removingJobId, setRemovingJobId] = useState<number | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const inFlight = useRef(false)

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
    () =>
      allRows.filter(
        (row) =>
          selected.has(row.key) &&
          stagesForMode(row.program, mode).length > 0
      ),
    [allRows, mode, selected]
  )

  const selectableVisible = visibleRows.filter(
    (row) => readyStagesFor(row.program, mode, jobs, row.domain).length > 0
  )

  const neverScannedVisible = selectableVisible.filter((row) =>
    stagesForMode(row.program, mode).every(
      (stage) => !lastDoneJobFor(jobs, row.program.id, row.domain, stage)
    )
  )

  const readyJobs = selectedRows.reduce(
    (count, row) =>
      count + readyStagesFor(row.program, mode, jobs, row.domain).length,
    0
  )

  if (loading) {
    return (
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-3">
          <Skeleton className="h-10 w-80" />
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
        } else if (
          readyStagesFor(program, mode, jobs, domain).length > 0
        ) {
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

  async function removeJob(job: Job, stage: JobStage) {
    if (removingJobId !== null || busy) {
      return
    }

    setRemovingJobId(job.id)
    setNotice(null)
    try {
      await apiFetch<void>(`/jobs/${job.id}`, { method: "DELETE" })
      setNotice({
        message: `Removed pending ${STAGE_LABELS[stage]} job for ${job.domain}.`,
        variant: "success",
      })
      await onChanged()
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) {
        setNotice({
          message: `${job.domain}: the worker already started this job. Refreshing…`,
          variant: "destructive",
        })
        await onChanged()
      } else {
        setNotice({
          message: `${job.domain}: ${errorMessage(cause)}`,
          variant: "destructive",
        })
      }
    } finally {
      setRemovingJobId(null)
    }
  }

  async function queueRows(rows: QueueRow[], clearAfter: boolean) {
    if (inFlight.current || rows.length === 0) {
      return
    }

    inFlight.current = true
    setBusy(true)
    setBusyKey(rows.length === 1 ? rows[0].key : null)
    setNotice(null)

    let queued = 0
    let skipped = 0
    let failed = 0
    const errors: string[] = []
    const completedKeys: string[] = []

    await mapWithConcurrency(rows, 5, async (row) => {
      const stages = stagesForMode(row.program, mode)
      let rowQueued = 0
      let rowSkipped = 0
      let rowFailed = 0

      // Discovery must be inserted before DNS so the worker claims it
      // first and DNS sees the hosts discovered by this pair.
      for (const stage of stages) {
        if (activeJobFor(jobs, row.program.id, row.domain, stage)) {
          skipped += 1
          rowSkipped += 1
          continue
        }

        try {
          await apiFetch<Job>("/jobs", {
            method: "POST",
            body: JSON.stringify({
              program_id: row.program.id,
              domain: row.domain,
              stage,
            }),
          })
          queued += 1
          rowQueued += 1
        } catch (cause) {
          if (cause instanceof ApiError && cause.status === 409) {
            skipped += 1
            rowSkipped += 1
            continue
          }
          failed += 1
          rowFailed += 1
          errors.push(
            `${row.domain} (${STAGE_LABELS[stage]}): ${errorMessage(cause)}`
          )
          break
        }
      }

      if (rowFailed === 0 && (rowQueued > 0 || rowSkipped > 0)) {
        completedKeys.push(row.key)
      }
    })

    if (clearAfter) {
      setSelected((current) => {
        const next = new Set(current)
        for (const key of completedKeys) {
          next.delete(key)
        }
        return next
      })
    }

    const parts: string[] = []
    if (queued > 0) {
      parts.push(`Queued ${queued} job${queued === 1 ? "" : "s"}.`)
    }
    if (skipped > 0) {
      parts.push(`${skipped} already queued, skipped.`)
    }
    if (failed > 0) {
      parts.push(`${failed} failed.`)
    }
    if (errors.length > 0) {
      parts.push(errors.slice(0, 2).join(" "))
    }
    setNotice({
      message:
        parts.length > 0 ? parts.join(" ") : "No jobs were queued.",
      variant: failed > 0 ? "destructive" : "success",
    })

    try {
      await onChanged()
    } finally {
      inFlight.current = false
      setBusy(false)
      setBusyKey(null)
    }
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
      <div className="space-y-4">
        <div className="space-y-3">
          <div
            className="inline-flex flex-wrap items-center gap-1 border bg-card p-1"
            role="group"
            aria-label="Stage"
          >
            {MODE_ORDER.map((value) => {
              const config = MODE_CONFIG[value]
              const active = mode === value
              return (
                <button
                  key={value}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setMode(value)}
                  disabled={busy}
                  className={cn(
                    "inline-flex h-8 items-center px-3 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
                    active
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground"
                  )}
                >
                  {config.label}
                </button>
              )
            })}
          </div>
          <p className="max-w-2xl text-xs text-muted-foreground">
            {MODE_CONFIG[mode].description}
          </p>
        </div>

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
            disabled={selectableVisible.length === 0 || busy}
          >
            Select all scope ({selectableVisible.length})
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={selectNeverScanned}
            disabled={neverScannedVisible.length === 0 || busy}
          >
            Select never scanned ({neverScannedVisible.length})
          </Button>
        </div>

        <FormMessage
          message={notice?.message ?? null}
          variant={notice?.variant}
        />

        {groups.length === 0 ? (
          <EmptyState
            title="No matching domains"
            description="Clear the filter or add a domain to a program scope."
          />
        ) : (
          <div className="space-y-3">
            {groups.map(({ program, domains }) => {
              const readyDomains = domains.filter(
                (domain) =>
                  readyStagesFor(program, mode, jobs, domain).length > 0
              )
              const selectedInProgram = domains.filter((domain) =>
                selected.has(rowKey(program.id, domain))
              ).length
              const allSelected =
                readyDomains.length > 0 &&
                readyDomains.every((domain) =>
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
                      disabled={readyDomains.length === 0 || busy}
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
                    const stages = stagesForMode(program, mode)
                    const active = stages
                      .map((stage) => ({
                        stage,
                        job: activeJobFor(
                          jobs,
                          program.id,
                          domain,
                          stage
                        ),
                      }))
                      .filter(
                        (
                          item
                        ): item is { stage: JobStage; job: Job } =>
                          Boolean(item.job)
                      )
                    const readyStages = stages.filter(
                      (stage) =>
                        !activeJobFor(
                          jobs,
                          program.id,
                          domain,
                          stage
                        )
                    )
                    const pending = active.filter(
                      ({ job }) => job.status === "pending"
                    )
                    const lastDiscovery = lastDoneJobFor(
                      jobs,
                      program.id,
                      domain,
                      "subdomains"
                    )
                    const lastDns = lastDoneJobFor(
                      jobs,
                      program.id,
                      domain,
                      "dns"
                    )
                    const rowBusy = busyKey === key
                    const canSelect = readyStages.length > 0
                    const buttonLabel = queueButtonLabel(
                      mode,
                      readyStages
                    )

                    return (
                      <div
                        key={key}
                        className={cn(
                          "grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5 border-t px-4 py-2.5 transition-colors hover:bg-muted/20 md:min-h-[52px] md:grid-cols-[auto_minmax(0,1.25fr)_minmax(0,1fr)_96px_minmax(104px,auto)] md:gap-4 md:py-0",
                          isSelected &&
                            "bg-primary/5 hover:bg-primary/10"
                        )}
                      >
                        <SelectionCheckbox
                          checked={isSelected}
                          onChange={(event) =>
                            toggleRow(key, event.target.checked)
                          }
                          disabled={!canSelect || busy}
                          label={`Select ${domain}`}
                          className="row-span-2 md:row-span-1"
                        />

                        <div className="min-w-0">
                          <span className="block text-sm font-semibold break-words">
                            {domain}
                          </span>
                        </div>

                        <p
                          suppressHydrationWarning
                          className="col-start-2 row-start-2 min-w-0 truncate text-xs text-muted-foreground md:col-auto md:row-auto"
                        >
                          {hintFor(stages, lastDiscovery, lastDns)}
                        </p>

                        <div className="col-start-3 row-start-1 flex flex-col items-end gap-0.5 text-right md:col-auto md:row-auto md:items-start md:text-left">
                          {active.length === 0 ? (
                            <span className="text-xs text-muted-foreground">
                              {stages.length === 0
                                ? "No stage"
                                : "Not queued"}
                            </span>
                          ) : (
                            active.map(({ stage, job }) => (
                              <span
                                key={stage}
                                className="inline-flex items-center gap-1.5"
                              >
                                <span className="text-xs font-medium text-amber-400">
                                  {job.status === "running"
                                    ? "Running"
                                    : "Pending"}
                                </span>
                                <span className="text-[0.625rem] text-muted-foreground">
                                  {STAGE_LABELS[stage]}
                                </span>
                              </span>
                            ))
                          )}
                        </div>

                        <div className="col-start-3 row-start-2 flex flex-col items-end gap-1 md:col-auto md:row-auto">
                          {readyStages.length > 0 ? (
                            <Button
                              size="sm"
                              variant="outline"
                              className="w-full justify-center"
                              onClick={() =>
                                void queueRows(
                                  [{ key, program, domain }],
                                  true
                                )
                              }
                              disabled={busy}
                            >
                              {rowBusy ? (
                                <Spinner className="size-3" />
                              ) : null}
                              {rowBusy ? "Queueing…" : buttonLabel}
                            </Button>
                          ) : null}
                          {pending.map(({ stage, job }) => (
                            <Button
                              key={stage}
                              size="sm"
                              variant="outline"
                              className="w-full justify-center text-muted-foreground hover:text-destructive"
                              onClick={() => void removeJob(job, stage)}
                              disabled={removingJobId !== null || busy}
                              title={`Cancel pending ${STAGE_LABELS[stage]} job`}
                              aria-label={`Cancel pending ${STAGE_LABELS[stage]} job for ${domain}`}
                            >
                              {removingJobId === job.id ? (
                                <Spinner className="size-3" />
                              ) : null}
                              {removingJobId === job.id
                                ? "Cancelling…"
                                : "Cancel"}
                            </Button>
                          ))}
                          {readyStages.length === 0 &&
                          pending.length === 0 ? (
                            <span className="text-xs text-muted-foreground">
                              —
                            </span>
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
        aria-label="Queue summary"
      >
        <div className="space-y-1">
          <h2 className="font-heading text-sm font-semibold">
            {selectedRows.length} selected, {readyJobs} job
            {readyJobs === 1 ? "" : "s"} ready
          </h2>
          <p className="text-xs text-muted-foreground">
            {MODE_CONFIG[mode].summary}
          </p>
        </div>

        <div className="space-y-2">
          {selectedRows.length === 0 ? (
            <p className="border border-dashed px-3 py-6 text-center text-xs text-muted-foreground">
              Tick a domain to build the queue.
            </p>
          ) : (
            selectedRows.slice(0, 8).map((row) => {
              const stages = stagesForMode(row.program, mode)
              const ready = stages.filter(
                (stage) =>
                  !activeJobFor(
                    jobs,
                    row.program.id,
                    row.domain,
                    stage
                  )
              )
              return (
                <div
                  key={row.key}
                  className="flex items-center justify-between gap-3 border-t pt-2 first:border-t-0 first:pt-0"
                >
                  <div className="min-w-0">
                    <div className="truncate text-xs font-medium">
                      {row.domain}
                    </div>
                    <div className="truncate text-[0.625rem] text-muted-foreground">
                      {row.program.name}
                    </div>
                  </div>
                  <div className="flex shrink-0 flex-wrap justify-end gap-1">
                    {ready.length > 0 ? (
                      ready.map((stage) => (
                        <Badge key={stage} variant="outline">
                          {STAGE_LABELS[stage]}
                        </Badge>
                      ))
                    ) : (
                      <span className="text-[0.625rem] text-amber-600 dark:text-amber-400">
                        Already queued
                      </span>
                    )}
                  </div>
                </div>
              )
            })
          )}
          {selectedRows.length > 8 ? (
            <p className="text-[0.625rem] text-muted-foreground">
              and {selectedRows.length - 8} more
            </p>
          ) : null}
        </div>

        <div className="space-y-2">
          <Button
            className="w-full"
            size="lg"
            onClick={() => void queueRows(selectedRows, true)}
            disabled={busy || readyJobs === 0}
          >
            {busy && busyKey === null ? <Spinner /> : null}
            {busy && busyKey === null
              ? "Queueing…"
              : `Queue ${readyJobs} job${readyJobs === 1 ? "" : "s"}`}
          </Button>
          <Button
            className="w-full"
            variant="outline"
            onClick={clearSelection}
            disabled={selected.size === 0 || busy}
          >
            Clear selection
          </Button>
        </div>
      </aside>
    </div>
  )
}
