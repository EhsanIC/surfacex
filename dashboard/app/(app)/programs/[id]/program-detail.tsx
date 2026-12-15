"use client"

import Link from "next/link"
import { useRef, useState } from "react"
import {
  ArrowLeftIcon,
  RefreshCwIcon,
  SearchIcon,
  SlidersHorizontalIcon,
} from "lucide-react"

import { Button, buttonVariants } from "@/components/atoms/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/atoms/dialog"
import { Input } from "@/components/atoms/input"
import { Skeleton } from "@/components/atoms/skeleton"
import { EmptyState } from "@/components/molecules/empty-state"
import { FormMessage } from "@/components/molecules/form-message"
import { PageHeader } from "@/components/molecules/page-header"
import { Pagination } from "@/components/molecules/pagination"
import { ViewChips } from "@/components/molecules/view-chips"
import { DataTable } from "@/components/organisms/data-table"
import { HostDetailDialog } from "@/components/organisms/host-detail-dialog"
import { HttpServicesSection } from "@/components/organisms/http-services-section"
import { JobsTable } from "@/components/organisms/jobs-table"
import { ProgramScopeForm } from "@/components/organisms/program-scope-form"
import { useDataCounts } from "@/hooks/use-data-counts"
import { useDataRows } from "@/hooks/use-data-rows"
import { useDnsSummary } from "@/hooks/use-dns-summary"
import { useHostSelection } from "@/hooks/use-host-selection"
import { useHttpSummary } from "@/hooks/use-http-summary"
import { useJobs } from "@/hooks/use-jobs"
import { usePrograms } from "@/hooks/use-programs"
import { formatDate } from "@/lib/format"
import type { DataView } from "@/lib/types"

const PAGE_SIZE = 50

type TabId = "hosts" | "services" | "jobs"

function StatItem({
  label,
  value,
  sub,
  onClick,
}: {
  label: string
  value: string | number
  sub: string
  onClick?: () => void
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="border p-3 text-left transition-colors hover:bg-muted"
      title={onClick ? `Open ${label}` : undefined}
    >
      <div className="text-[0.625rem] tracking-wide text-muted-foreground uppercase">
        {label}
      </div>
      <div className="font-heading text-xl font-semibold">{value}</div>
      <div className="text-[0.625rem] text-muted-foreground">{sub}</div>
    </button>
  )
}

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
  const pollInterval = hasActiveJobs ? 3000 : 15000

  const [tab, setTab] = useState<TabId>("hosts")
  const [scopeOpen, setScopeOpen] = useState(false)
  const [hostSearch, setHostSearch] = useState("")
  const [hostView, setHostView] = useState<DataView>("live")
  const [hostsOffset, setHostsOffset] = useState(0)
  const hostsRef = useRef<HTMLElement>(null)

  const {
    rows: hostRows,
    loading: hostsLoading,
    error: hostsError,
    reload: reloadHosts,
  } = useDataRows({
    programId,
    view: hostView,
    search: hostSearch,
    limit: PAGE_SIZE,
    offset: hostsOffset,
    refreshInterval: pollInterval,
  })
  const { counts, reload: reloadCounts } = useDataCounts({
    programId,
    search: hostSearch,
  })
  const {
    selectedRow,
    selectHost,
    closeHost,
    canPrevious,
    canNext,
    selectPrevious,
    selectNext,
  } = useHostSelection(hostRows)

  const {
    summary: dnsSummary,
    loading: dnsLoading,
    error: dnsError,
    reload: reloadDnsSummary,
  } = useDnsSummary(programId, pollInterval)
  const {
    summary: httpSummary,
    loading: httpLoading,
    error: httpError,
    reload: reloadHttpSummary,
  } = useHttpSummary(programId, pollInterval)

  const program = programs.find((item) => item.id === programId)

  async function refreshAll() {
    await Promise.all([
      reloadJobs(true),
      reloadHosts(true),
      reloadCounts(),
      reloadDnsSummary(true),
      reloadHttpSummary(true),
    ])
  }

  async function handleScopeUpdated() {
    await reloadPrograms()
    setScopeOpen(false)
  }

  function showHosts(view: DataView) {
    setTab("hosts")
    setHostView(view)
    setHostsOffset(0)
  }

  function findSubdomain(hostname: string) {
    setTab("hosts")
    setHostSearch(hostname)
    setHostsOffset(0)
    window.requestAnimationFrame(() => {
      hostsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })
    })
  }

  if (programsLoading && programs.length === 0) {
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

  const tabs: Array<{ id: TabId; label: string; count?: number | null }> = [
    { id: "hosts", label: "Hosts", count: counts?.all ?? null },
    { id: "services", label: "Services", count: httpSummary?.total ?? null },
    { id: "jobs", label: "Jobs" },
  ]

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
              onClick={() => setScopeOpen(true)}
            >
              <SlidersHorizontalIcon />
              Scope &amp; stages
            </Button>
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

      <FormMessage message={jobsError ?? hostsError ?? dnsError ?? httpError} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatItem
          label="Hosts"
          value={dnsLoading || !dnsSummary ? "—" : dnsSummary.total}
          sub={dnsSummary ? `${dnsSummary.resolved} resolved` : " "}
          onClick={() => showHosts("all")}
        />
        <StatItem
          label="Live web"
          value={httpLoading || !httpSummary ? "—" : httpSummary.live}
          sub={httpSummary ? `${httpSummary.total} services` : " "}
          onClick={() => showHosts("live")}
        />
        <StatItem
          label="New services"
          value={httpLoading || !httpSummary ? "—" : httpSummary.new}
          sub={httpSummary ? `${httpSummary.changed} changed` : " "}
          onClick={() => setTab("services")}
        />
        <StatItem
          label="Pending"
          value={dnsLoading || !dnsSummary ? "—" : dnsSummary.unchecked}
          sub={dnsSummary ? `${dnsSummary.unresolved} no DNS record` : " "}
          onClick={() => showHosts("pending")}
        />
      </div>

      <div
        className="flex flex-wrap items-center gap-2"
        role="tablist"
        aria-label="Program sections"
      >
        {tabs.map((item) => (
          <Button
            key={item.id}
            size="sm"
            variant={tab === item.id ? "default" : "outline"}
            role="tab"
            aria-selected={tab === item.id}
            onClick={() => setTab(item.id)}
          >
            {item.label}
            {item.count !== null && item.count !== undefined ? (
              <span className="text-[0.625rem] opacity-70">{item.count}</span>
            ) : null}
          </Button>
        ))}
      </div>

      {tab === "hosts" ? (
        <section ref={hostsRef} className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-56">
              <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
              <Input
                type="search"
                value={hostSearch}
                onChange={(event) => {
                  setHostSearch(event.target.value)
                  setHostsOffset(0)
                }}
                placeholder="Filter hostnames"
                aria-label="Filter hostnames"
                className="h-8 pl-8"
              />
            </div>
            <ViewChips
              value={hostView}
              counts={counts}
              onChange={(next) => {
                setHostView(next)
                setHostsOffset(0)
              }}
            />
          </div>
          <DataTable
            rows={hostRows}
            loading={hostsLoading}
            filtered={hostSearch !== "" || hostView !== "all"}
            showProgram={false}
            onSelectHost={selectHost}
          />
          <Pagination
            offset={hostsOffset}
            limit={PAGE_SIZE}
            count={hostRows.length}
            onPrevious={() =>
              setHostsOffset(Math.max(0, hostsOffset - PAGE_SIZE))
            }
            onNext={() => setHostsOffset(hostsOffset + PAGE_SIZE)}
          />
        </section>
      ) : null}

      {tab === "services" ? (
        <HttpServicesSection
          programId={program.id}
          refreshInterval={pollInterval}
          onFindSubdomain={findSubdomain}
        />
      ) : null}

      {tab === "jobs" ? <JobsTable jobs={jobs} loading={jobsLoading} /> : null}

      <Dialog open={scopeOpen} onOpenChange={setScopeOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Scope &amp; stages</DialogTitle>
            <DialogDescription>
              Domains define exactly what the worker is allowed to scan.
              Enabled stages decide which queued jobs this program accepts.
            </DialogDescription>
          </DialogHeader>
          <ProgramScopeForm
            programId={program.id}
            scope={program.scope}
            enabledStages={program.enabled_stages}
            portsAuthorized={program.ports_authorized}
            portProfile={program.port_profile}
            tlsEnabled={program.tls_enabled}
            onUpdated={handleScopeUpdated}
          />
        </DialogContent>
      </Dialog>

      <HostDetailDialog
        row={selectedRow}
        onOpenChange={(open) => {
          if (!open) {
            closeHost()
          }
        }}
        canPrevious={canPrevious}
        canNext={canNext}
        onPrevious={selectPrevious}
        onNext={selectNext}
      />
    </div>
  )
}
