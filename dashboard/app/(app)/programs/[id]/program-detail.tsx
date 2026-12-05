"use client"

import Link from "next/link"
import { useState } from "react"
import { ArrowLeftIcon, RefreshCwIcon, SparklesIcon } from "lucide-react"

import { Button, buttonVariants } from "@/components/atoms/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/atoms/card"
import { Skeleton } from "@/components/atoms/skeleton"
import { EmptyState } from "@/components/molecules/empty-state"
import { FormMessage } from "@/components/molecules/form-message"
import { PageHeader } from "@/components/molecules/page-header"
import { Pagination } from "@/components/molecules/pagination"
import { SectionHeader } from "@/components/molecules/section-header"
import { TagList } from "@/components/molecules/tag-list"
import { JobsTable } from "@/components/organisms/jobs-table"
import { StartScanForm } from "@/components/organisms/start-scan-form"
import { SubdomainsTable } from "@/components/organisms/subdomains-table"
import { useJobs } from "@/hooks/use-jobs"
import { usePrograms } from "@/hooks/use-programs"
import { useSubdomains } from "@/hooks/use-subdomains"
import { formatDate } from "@/lib/format"

const PAGE_SIZE = 50

export function ProgramDetail({ programId }: { programId: number }) {
  const {
    programs,
    loading: programsLoading,
    error: programsError,
  } = usePrograms()
  const {
    jobs,
    hasActiveJobs,
    loading: jobsLoading,
    error: jobsError,
    reload: reloadJobs,
  } = useJobs({ programId, limit: 8 })
  const [newOnly, setNewOnly] = useState(false)
  const [offset, setOffset] = useState(0)
  const {
    subdomains,
    loading: subdomainsLoading,
    error: subdomainsError,
    reload: reloadSubdomains,
  } = useSubdomains({
    programId,
    newOnly,
    limit: PAGE_SIZE,
    offset,
    refreshInterval: hasActiveJobs ? 3000 : 15000,
  })

  const program = programs.find((item) => item.id === programId)

  async function refreshAll() {
    await Promise.all([reloadJobs(true), reloadSubdomains(true)])
  }

  if (programsLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-16 w-full" />
        <Skeleton className="h-48 w-full" />
      </div>
    )
  }

  if (programsError) {
    return <FormMessage message={programsError} />
  }

  if (!program) {
    return (
      <EmptyState
        title="Program not found"
        description="This program may have been deleted."
        action={
          <Link href="/programs" className={buttonVariants({ size: "sm" })}>
            Back to programs
          </Link>
        }
      />
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={program.name}
        description={`Program #${program.id} · created ${formatDate(program.created_at)}`}
        actions={
          <>
            <Link
              href="/programs"
              className={buttonVariants({ variant: "outline", size: "sm" })}
            >
              <ArrowLeftIcon />
              Programs
            </Link>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void refreshAll()}
            >
              <RefreshCwIcon />
              Refresh
            </Button>
          </>
        }
      />

      <FormMessage message={jobsError ?? subdomainsError} />

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-8">
          <section className="space-y-3">
            <SectionHeader
              title="Latest jobs"
              description="The worker polls the API queue and posts results back here."
            />
            <JobsTable
              jobs={jobs}
              programNames={{ [program.id]: program.name }}
              loading={jobsLoading}
            />
          </section>

          <section className="space-y-3">
            <SectionHeader
              title="Subdomains"
              description="Hostnames discovered for this program, newest first."
              actions={
                <>
                  <Button
                    variant={newOnly ? "default" : "outline"}
                    size="sm"
                    onClick={() => {
                      setNewOnly((value) => !value)
                      setOffset(0)
                    }}
                  >
                    <SparklesIcon />
                    New only
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => void reloadSubdomains()}
                    disabled={subdomainsLoading}
                  >
                    <RefreshCwIcon />
                    Refresh
                  </Button>
                </>
              }
            />
            <SubdomainsTable
              subdomains={subdomains}
              loading={subdomainsLoading}
              newOnly={newOnly}
            />
            <Pagination
              offset={offset}
              limit={PAGE_SIZE}
              count={subdomains.length}
              onPrevious={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              onNext={() => setOffset(offset + PAGE_SIZE)}
            />
          </section>
        </div>

        <div className="space-y-6">
          <StartScanForm
            programId={program.id}
            scope={program.scope}
            onStarted={refreshAll}
          />

          <Card>
            <CardHeader>
              <CardTitle>Scope</CardTitle>
              <CardDescription>
                The API rejects results outside these domains.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <TagList values={program.scope} />
              <div className="space-y-1">
                <p className="text-xs font-medium text-muted-foreground">
                  Enabled stages
                </p>
                <TagList values={program.enabled_stages} />
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}
