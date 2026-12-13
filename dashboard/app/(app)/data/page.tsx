"use client"

import { useEffect, useState } from "react"
import { RefreshCwIcon, SearchIcon } from "lucide-react"

import { Button } from "@/components/atoms/button"
import { Input } from "@/components/atoms/input"
import { Select } from "@/components/atoms/select"
import { FormMessage } from "@/components/molecules/form-message"
import { PageHeader } from "@/components/molecules/page-header"
import { Pagination } from "@/components/molecules/pagination"
import { DataTable } from "@/components/organisms/data-table"
import { useDataRows } from "@/hooks/use-data-rows"
import { usePrograms } from "@/hooks/use-programs"

const PAGE_SIZE = 50

type DnsFilter = "all" | "resolved" | "unresolved"
type HttpFilter = "all" | "with" | "without"

export default function DataPage() {
  const {
    programs,
    error: programsError,
  } = usePrograms()
  const [programId, setProgramId] = useState<number | null>(null)
  const [searchInput, setSearchInput] = useState("")
  const [search, setSearch] = useState("")
  const [dnsFilter, setDnsFilter] = useState<DnsFilter>("all")
  const [httpFilter, setHttpFilter] = useState<HttpFilter>("all")
  const [offset, setOffset] = useState(0)

  // Typing should not fire one request per keystroke.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(searchInput)
      setOffset(0)
    }, 300)

    return () => window.clearTimeout(timer)
  }, [searchInput])

  const { rows, loading, error, reload } = useDataRows({
    programId,
    resolved: dnsFilter === "all" ? null : dnsFilter === "resolved",
    hasHttp: httpFilter === "all" ? null : httpFilter === "with",
    search,
    limit: PAGE_SIZE,
    offset,
    refreshInterval: 15000,
  })

  const filtered =
    programId !== null ||
    search !== "" ||
    dnsFilter !== "all" ||
    httpFilter !== "all"

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data"
        description="Every discovered hostname across programs, one row per subdomain with DNS and web data."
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

      <FormMessage message={programsError ?? error} />

      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-[220px] flex-1">
            <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
            <Input
              type="search"
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="Filter host, CNAME or program"
              aria-label="Filter data by hostname, CNAME or program"
              className="pl-8"
            />
          </div>
          <div className="w-48">
            <Select
              value={programId === null ? "" : String(programId)}
              onChange={(event) => {
                setProgramId(
                  event.target.value ? Number(event.target.value) : null
                )
                setOffset(0)
              }}
              aria-label="Filter by program"
              className="h-8"
            >
              <option value="">All programs</option>
              {programs.map((program) => (
                <option key={program.id} value={program.id}>
                  {program.name}
                </option>
              ))}
            </Select>
          </div>
          <div className="w-36">
            <Select
              value={dnsFilter}
              onChange={(event) => {
                setDnsFilter(event.target.value as DnsFilter)
                setOffset(0)
              }}
              aria-label="Filter by DNS state"
              className="h-8"
            >
              <option value="all">All DNS</option>
              <option value="resolved">Resolved</option>
              <option value="unresolved">Unresolved</option>
            </Select>
          </div>
          <div className="w-40">
            <Select
              value={httpFilter}
              onChange={(event) => {
                setHttpFilter(event.target.value as HttpFilter)
                setOffset(0)
              }}
              aria-label="Filter by web service state"
              className="h-8"
            >
              <option value="all">All web data</option>
              <option value="with">Has web service</option>
              <option value="without">No web service</option>
            </Select>
          </div>
        </div>

        <DataTable rows={rows} loading={loading} filtered={filtered} />
        <Pagination
          offset={offset}
          limit={PAGE_SIZE}
          count={rows.length}
          onPrevious={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          onNext={() => setOffset(offset + PAGE_SIZE)}
        />
      </div>
    </div>
  )
}
