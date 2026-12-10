"use client"

import Link from "next/link"
import { useState } from "react"
import { PlayIcon } from "lucide-react"

import { Button, buttonVariants } from "@/components/atoms/button"
import { Select } from "@/components/atoms/select"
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
import { StatusBadge } from "@/components/molecules/status-badge"
import { TagList } from "@/components/molecules/tag-list"
import { ApiError, apiFetch, errorMessage } from "@/lib/api"
import type { Job, JobStage, Program } from "@/lib/types"

type QueueTableProps = {
  programs: Program[]
  jobs: Job[]
  loading: boolean
  onQueued: () => void | Promise<void>
}

type RowMessage = {
  text: string
  variant: "destructive" | "success"
}

const STAGE_LABELS: Record<JobStage, string> = {
  subdomains: "Subdomain discovery",
  dns: "DNS resolution",
}

function enabledStages(program: Program): JobStage[] {
  const stages = program.enabled_stages.filter(
    (stage): stage is JobStage => stage === "subdomains" || stage === "dns"
  )
  return stages.length > 0 ? stages : ["subdomains"]
}

function activeJob(jobs: Job[], programId: number, domain: string) {
  return jobs.find(
    (job) =>
      job.program_id === programId &&
      job.domain === domain &&
      (job.status === "pending" || job.status === "running")
  )
}

export function QueueTable({
  programs,
  jobs,
  loading,
  onQueued,
}: QueueTableProps) {
  const [selected, setSelected] = useState<Record<number, string>>({})
  const [selectedStage, setSelectedStage] = useState<Record<number, JobStage>>({})
  const [submitting, setSubmitting] = useState<number | null>(null)
  const [messages, setMessages] = useState<Record<number, RowMessage>>({})

  if (loading) {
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
        description="Create a program with at least one in-scope domain, then queue a scan here."
        action={
          <Link href="/programs" className={buttonVariants({ size: "sm" })}>
            Add a program
          </Link>
        }
      />
    )
  }

  function domainFor(program: Program) {
    return selected[program.id] ?? program.scope[0] ?? ""
  }

  function stageFor(program: Program): JobStage {
    const enabled = enabledStages(program)
    const chosen = selectedStage[program.id]
    return chosen && enabled.includes(chosen) ? chosen : enabled[0]
  }

  async function queue(program: Program) {
    const domain = domainFor(program)
    if (!domain) {
      return
    }
    const stage = stageFor(program)

    setSubmitting(program.id)
    setMessages((current) => {
      const next = { ...current }
      delete next[program.id]
      return next
    })

    try {
      await apiFetch<Job>("/jobs", {
        method: "POST",
        body: JSON.stringify({ program_id: program.id, domain, stage }),
      })
      setMessages((current) => ({
        ...current,
        [program.id]: {
          text:
            stage === "dns" ? "DNS job queued." : "Discovery job queued.",
          variant: "success",
        },
      }))
      await onQueued()
    } catch (cause) {
      const text =
        cause instanceof ApiError && cause.status === 409
          ? "A scan for this domain is already pending or running."
          : errorMessage(cause)
      setMessages((current) => ({
        ...current,
        [program.id]: { text, variant: "destructive" },
      }))
    } finally {
      setSubmitting(null)
    }
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Program</TableHead>
          <TableHead>Scope</TableHead>
          <TableHead>Status</TableHead>
          <TableHead className="text-right">Queue</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {programs.map((program) => {
          const domain = domainFor(program)
          const stage = stageFor(program)
          const enabled = enabledStages(program)
          const active = activeJob(jobs, program.id, domain)
          const message = messages[program.id]
          const busy = submitting === program.id
          const disabled = busy || !domain || Boolean(active)

          return (
            <TableRow key={program.id}>
              <TableCell>
                <Link
                  href={`/programs/${program.id}`}
                  className="font-medium hover:underline"
                >
                  {program.name}
                </Link>
                <div className="text-xs text-muted-foreground">
                  #{program.id}
                </div>
              </TableCell>
              <TableCell>
                <TagList values={program.scope} limit={3} />
              </TableCell>
              <TableCell>
                {active ? (
                  <StatusBadge status={active.status} />
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </TableCell>
              <TableCell>
                <div className="flex flex-col items-end gap-1.5">
                  <div className="flex flex-wrap items-center justify-end gap-1.5">
                    <Select
                      value={stage}
                      onChange={(event) =>
                        setSelectedStage((current) => ({
                          ...current,
                          [program.id]: event.target.value as JobStage,
                        }))
                      }
                      disabled={enabled.length < 2}
                      aria-label={`Stage for ${program.name}`}
                      className="w-40"
                    >
                      {enabled.map((value) => (
                        <option key={value} value={value}>
                          {STAGE_LABELS[value]}
                        </option>
                      ))}
                    </Select>
                    <Select
                      value={domain}
                      onChange={(event) =>
                        setSelected((current) => ({
                          ...current,
                          [program.id]: event.target.value,
                        }))
                      }
                      disabled={program.scope.length === 0}
                      aria-label={`Domain for ${program.name}`}
                      className="w-40"
                    >
                      {program.scope.length === 0 ? (
                        <option value="">No scope domains</option>
                      ) : (
                        program.scope.map((value) => (
                          <option key={value} value={value}>
                            {value}
                          </option>
                        ))
                      )}
                    </Select>
                    <Button
                      size="sm"
                      onClick={() => void queue(program)}
                      disabled={disabled}
                    >
                      <PlayIcon />
                      {busy ? "Queueing…" : active ? "Queued" : "Queue"}
                    </Button>
                  </div>
                  {message ? (
                    <p
                      className={
                        message.variant === "success"
                          ? "text-[0.625rem] text-emerald-600 dark:text-emerald-400"
                          : "text-[0.625rem] text-destructive"
                      }
                    >
                      {message.text}
                    </p>
                  ) : null}
                </div>
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}
