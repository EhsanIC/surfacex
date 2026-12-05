"use client"

import { RefreshCwIcon } from "lucide-react"

import { Button } from "@/components/atoms/button"
import { FormMessage } from "@/components/molecules/form-message"
import { PageHeader } from "@/components/molecules/page-header"
import { StatCard } from "@/components/molecules/stat-card"
import { JobsTable } from "@/components/organisms/jobs-table"
import { useJobs } from "@/hooks/use-jobs"
import { usePrograms } from "@/hooks/use-programs"

export default function JobsPage() {
  const { jobs, loading, error, reload } = useJobs({ limit: 100 })
  const { programs, loading: programsLoading } = usePrograms()

  const programNames = Object.fromEntries(
    programs.map((program) => [program.id, program.name])
  )

  const count = (status: string) =>
    jobs.filter((job) => job.status === status).length

  return (
    <div className="space-y-6">
      <PageHeader
        title="Jobs"
        description="Queue state, result counts, and errors reported by the worker."
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => void reload()}
            disabled={loading}
          >
            <RefreshCwIcon />
            Refresh
          </Button>
        }
      />

      <FormMessage message={error} />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Pending" value={count("pending")} />
        <StatCard label="Running" value={count("running")} />
        <StatCard label="Done" value={count("done")} />
        <StatCard label="Failed" value={count("failed")} />
      </div>

      <JobsTable
        jobs={jobs}
        programNames={programNames}
        loading={loading || programsLoading}
      />
    </div>
  )
}
