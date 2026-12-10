"use client"

import { RefreshCwIcon } from "lucide-react"

import { Button } from "@/components/atoms/button"
import { FormMessage } from "@/components/molecules/form-message"
import { PageHeader } from "@/components/molecules/page-header"
import { QueueBoard } from "@/components/organisms/queue-board"
import { useJobs } from "@/hooks/use-jobs"
import { usePrograms } from "@/hooks/use-programs"

export default function QueuePage() {
  const {
    programs,
    loading: programsLoading,
    error: programsError,
    reload: reloadPrograms,
  } = usePrograms()
  const {
    jobs,
    loading: jobsLoading,
    error: jobsError,
    reload: reloadJobs,
  } = useJobs({ limit: 100 })

  async function refresh() {
    await Promise.all([reloadPrograms(true), reloadJobs(true)])
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Queue a scan"
        description="Pick a stage, tick the domains, then queue. Discovery + DNS queues both stages."
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => void refresh()}
            disabled={programsLoading || jobsLoading}
          >
            <RefreshCwIcon />
            Refresh
          </Button>
        }
      />

      <FormMessage message={programsError ?? jobsError} />

      <QueueBoard
        programs={programs}
        jobs={jobs}
        loading={programsLoading || jobsLoading}
        onChanged={refresh}
      />
    </div>
  )
}
