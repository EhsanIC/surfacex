"use client"

import Link from "next/link"
import { useRef, useState } from "react"
import {
  ArrowLeftIcon,
  RefreshCwIcon,
  SearchIcon,
  SparklesIcon,
} from "lucide-react"

import { Button, buttonVariants } from "@/components/atoms/button"
import { Input } from "@/components/atoms/input"
import { Skeleton } from "@/components/atoms/skeleton"
import { EmptyState } from "@/components/molecules/empty-state"
import { FormMessage } from "@/components/molecules/form-message"
import { PageHeader } from "@/components/molecules/page-header"
import { Pagination } from "@/components/molecules/pagination"
import { SectionHeader } from "@/components/molecules/section-header"
import { JobsTable } from "@/components/organisms/jobs-table"
import { DnsSummaryCard } from "@/components/organisms/dns-summary-card"
import { HttpServicesSection } from "@/components/organisms/http-services-section"
import { HttpSummaryCard } from "@/components/organisms/http-summary-card"
import { ProgramScopeForm } from "@/components/organisms/program-scope-form"
import { StartScanForm } from "@/components/organisms/start-scan-form"
import { SubdomainsTable } from "@/components/organisms/subdomains-table"
import { useDnsSummary } from "@/hooks/use-dns-summary"
import { useHttpSummary } from "@/hooks/use-http-summary"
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
    reload: reloadPrograms,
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
  const [subdomainSearch, setSubdomainSearch] = useState("")
  const subdomainsRef = useRef<HTMLElement>(null)
  const {
    subdomains,
    loading: subdomainsLoading,
    error: subdomainsError,
    reload: reloadSubdomains,
  } = useSubdomains({
    programId,
    newOnly,
    search: subdomainSearch,
    limit: PAGE_SIZE,
    offset,
    refreshInterval: hasActiveJobs ? 3000 : 15000,
  })
  const {
    summary: dnsSummary,
    loading: dnsLoading,
    error: dnsError,
    reload: reloadDnsSummary,
  } = useDnsSummary(programId, hasActiveJobs ? 3000 : 15000)
  const {
    summary: httpSummary,
    loading: httpLoading,
    error: httpError,
    reload: reloadHttpSummary,
  } = useHttpSummary(programId, hasActiveJobs ? 3000 : 15000)

  const program = programs.find((item) => item.id === programId)

  async function refreshAll() {
    await Promise.all([
      reloadJobs(true),
      reloadSubdomains(true),
      reloadDnsSummary(true),
      reloadHttpSummary(true),
    ])
  }

  function findSubdomain(hostname: string) {
    setSubdomainSearch(hostname)
    setOffset(0)
    window.requestAnimationFrame(() => {
      subdomainsRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      })
    })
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

      <FormMessage message={jobsError ?? subdomainsError ?? dnsError ?? httpError} />

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-8">
          <section className="space-y-3">
            <SectionHeader
              title="Latest jobs"
              description="The worker polls the API queue and posts results back here."
            />
            <JobsTable jobs={jobs} loading={jobsLoading} />
          </section>

          <section ref={subdomainsRef} className="space-y-3">
            <SectionHeader
              title="Subdomains"
              description="Hostnames discovered for this program, newest first."
              actions={
                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative w-44">
                    <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
                    <Input
                      type="search"
                      value={subdomainSearch}
                      onChange={(event) => {
                        setSubdomainSearch(event.target.value)
                        setOffset(0)
                      }}
                      placeholder="Filter hostnames"
                      aria-label="Filter subdomains by hostname"
                      className="pl-8"
                    />
                  </div>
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
                </div>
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

          <HttpServicesSection
            programId={program.id}
            refreshInterval={hasActiveJobs ? 3000 : 15000}
            onFindSubdomain={findSubdomain}
          />
        </div>

        <div className="space-y-6">
          <StartScanForm
            programId={program.id}
            scope={program.scope}
            onStarted={refreshAll}
          />

          <DnsSummaryCard
            summary={dnsSummary}
            loading={dnsLoading}
            error={dnsError}
          />

          <HttpSummaryCard
            summary={httpSummary}
            loading={httpLoading}
            error={httpError}
          />

          <ProgramScopeForm
            programId={program.id}
            scope={program.scope}
            enabledStages={program.enabled_stages}
            onUpdated={reloadPrograms}
          />
        </div>
      </div>
    </div>
  )
}
