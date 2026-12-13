"use client"

import { useEffect, useState } from "react"
import { RefreshCwIcon, SearchIcon } from "lucide-react"

import { Button } from "@/components/atoms/button"
import { Input } from "@/components/atoms/input"
import { Select } from "@/components/atoms/select"
import { FormMessage } from "@/components/molecules/form-message"
import { Pagination } from "@/components/molecules/pagination"
import { SectionHeader } from "@/components/molecules/section-header"
import { useHttpServices } from "@/hooks/use-http-services"
import type { HttpSort } from "@/lib/types"
import { HttpServicesTable } from "./http-services-table"

const PAGE_SIZE = 50

const STATUS_OPTIONS = [200, 204, 301, 302, 307, 308, 401, 403, 404, 500, 502, 503]

type StateFilter = "all" | "live" | "stale" | "wildcard"

type HttpServicesSectionProps = {
  programId: number
  refreshInterval?: number
  onFindSubdomain: (hostname: string) => void
}

export function HttpServicesSection({
  programId,
  refreshInterval,
  onFindSubdomain,
}: HttpServicesSectionProps) {
  const [searchInput, setSearchInput] = useState("")
  const [search, setSearch] = useState("")
  const [port, setPort] = useState<number | null>(null)
  const [statusCode, setStatusCode] = useState<number | null>(null)
  const [tech, setTech] = useState("")
  const [stateFilter, setStateFilter] = useState<StateFilter>("all")
  const [sort, setSort] = useState<HttpSort>("hostname")
  const [order, setOrder] = useState<"asc" | "desc">("asc")
  const [offset, setOffset] = useState(0)

  // Typing should not fire one request per keystroke.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(searchInput)
      setOffset(0)
    }, 300)

    return () => window.clearTimeout(timer)
  }, [searchInput])

  const { services, loading, error, reload } = useHttpServices({
    programId,
    port,
    statusCode,
    tech,
    stale: stateFilter === "live" ? false : stateFilter === "stale" ? true : null,
    wildcard: stateFilter === "wildcard" ? true : null,
    search,
    sort,
    order,
    limit: PAGE_SIZE,
    offset,
    refreshInterval,
  })

  const filtered =
    search !== "" ||
    port !== null ||
    statusCode !== null ||
    tech !== "" ||
    stateFilter !== "all"

  function sortBy(column: HttpSort) {
    if (sort === column) {
      setOrder((value) => (value === "asc" ? "desc" : "asc"))
    } else {
      setSort(column)
      setOrder("asc")
    }
    setOffset(0)
  }

  return (
    <section className="space-y-3">
      <SectionHeader
        title="Web services"
        description="Host + port results from the HTTP stage, newest state only."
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

      <div className="flex flex-wrap items-end gap-2">
        <div className="relative min-w-[180px] flex-1">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input
            type="search"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="Filter host"
            aria-label="Filter services by host"
            className="pl-8"
          />
        </div>
        <div className="w-28">
          <Select
            value={port === null ? "" : String(port)}
            onChange={(event) =>
              setPort(event.target.value ? Number(event.target.value) : null)
            }
            aria-label="Filter by port"
          >
            <option value="">Any port</option>
            <option value="80">:80</option>
            <option value="443">:443</option>
          </Select>
        </div>
        <div className="w-32">
          <Select
            value={statusCode === null ? "" : String(statusCode)}
            onChange={(event) =>
              setStatusCode(
                event.target.value ? Number(event.target.value) : null
              )
            }
            aria-label="Filter by status code"
          >
            <option value="">Any status</option>
            {STATUS_OPTIONS.map((code) => (
              <option key={code} value={code}>
                {code}
              </option>
            ))}
          </Select>
        </div>
        <div className="w-36">
          <Input
            value={tech}
            onChange={(event) => {
              setTech(event.target.value)
              setOffset(0)
            }}
            placeholder="Technology"
            aria-label="Filter by technology"
          />
        </div>
        <div className="w-40">
          <Select
            value={stateFilter}
            onChange={(event) => {
              setStateFilter(event.target.value as StateFilter)
              setOffset(0)
            }}
            aria-label="Filter by service state"
          >
            <option value="all">All services</option>
            <option value="live">Live only</option>
            <option value="stale">Stale only</option>
            <option value="wildcard">Wildcard/parked</option>
          </Select>
        </div>
      </div>

      <HttpServicesTable
        services={services}
        loading={loading}
        filtered={filtered}
        sort={sort}
        order={order}
        onSort={sortBy}
        onFindSubdomain={onFindSubdomain}
      />
      <Pagination
        offset={offset}
        limit={PAGE_SIZE}
        count={services.length}
        onPrevious={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
        onNext={() => setOffset(offset + PAGE_SIZE)}
      />
    </section>
  )
}
