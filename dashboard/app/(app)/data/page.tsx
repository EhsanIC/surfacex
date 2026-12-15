"use client"

import { useEffect, useState, useSyncExternalStore } from "react"
import { DownloadIcon, RefreshCwIcon, SearchIcon } from "lucide-react"

import { Button } from "@/components/atoms/button"
import { Input } from "@/components/atoms/input"
import { Select } from "@/components/atoms/select"
import { FormMessage } from "@/components/molecules/form-message"
import { PageHeader } from "@/components/molecules/page-header"
import { Pagination } from "@/components/molecules/pagination"
import { ViewChips } from "@/components/molecules/view-chips"
import { DataServicesTable } from "@/components/organisms/data-services-table"
import { DataTable } from "@/components/organisms/data-table"
import { HostDetailDialog } from "@/components/organisms/host-detail-dialog"
import { useDataCounts } from "@/hooks/use-data-counts"
import { useDataRows } from "@/hooks/use-data-rows"
import { useDataServices } from "@/hooks/use-data-services"
import { useHostSelection } from "@/hooks/use-host-selection"
import { usePrograms } from "@/hooks/use-programs"
import { apiFetchBlob, errorMessage } from "@/lib/api"
import type { DataView } from "@/lib/types"

const PAGE_SIZE = 50
const VIEW_STORAGE_KEY = "surfacex-data-view"

function isDataView(value: string | null): value is DataView {
  return value === "live" || value === "pending" || value === "all"
}

function subscribeView(onStoreChange: () => void) {
  window.addEventListener("popstate", onStoreChange)
  window.addEventListener("storage", onStoreChange)
  return () => {
    window.removeEventListener("popstate", onStoreChange)
    window.removeEventListener("storage", onStoreChange)
  }
}

function readStoredView(): DataView {
  const fromUrl = new URLSearchParams(window.location.search).get("view")
  if (isDataView(fromUrl)) {
    return fromUrl
  }
  const stored = window.localStorage.getItem(VIEW_STORAGE_KEY)
  return isDataView(stored) ? stored : "live"
}

function serverView(): DataView {
  return "live"
}

function writeViewToUrl(view: DataView) {
  const params = new URLSearchParams(window.location.search)
  params.set("view", view)
  window.history.replaceState(
    null,
    "",
    `${window.location.pathname}?${params.toString()}`
  )
}

function readStoredNew(): boolean {
  return new URLSearchParams(window.location.search).get("new") === "true"
}

function serverNew(): boolean {
  return false
}

function writeNewToUrl(newOnly: boolean) {
  const params = new URLSearchParams(window.location.search)
  if (newOnly) {
    params.set("new", "true")
  } else {
    params.delete("new")
  }
  window.history.replaceState(
    null,
    "",
    `${window.location.pathname}?${params.toString()}`
  )
}

function readStoredQuery(): string {
  return new URLSearchParams(window.location.search).get("q") ?? ""
}

function serverQuery(): string {
  return ""
}

function writeQueryToUrl(query: string) {
  const params = new URLSearchParams(window.location.search)
  if (query.trim()) {
    params.set("q", query.trim())
  } else {
    params.delete("q")
  }
  window.history.replaceState(
    null,
    "",
    `${window.location.pathname}?${params.toString()}`
  )
}

export default function DataPage() {
  const {
    programs,
    error: programsError,
  } = usePrograms()
  const [programId, setProgramId] = useState<number | null>(null)
  const [portInput, setPortInput] = useState("")
  const portFilter = (() => {
    const parsed = Number(portInput)
    return Number.isInteger(parsed) && parsed >= 1 && parsed <= 65535
      ? parsed
      : null
  })()
  // The search box holds a q-syntax string (free text + tech:/port:/…
  // terms), shareable via ?q=. Chips compose into the same string below.
  const urlQuery = useSyncExternalStore(
    subscribeView,
    readStoredQuery,
    serverQuery
  )
  const [searchInputOverride, setSearchInputOverride] = useState<
    string | null
  >(null)
  const searchInput = searchInputOverride ?? urlQuery
  const [search, setSearch] = useState("")
  // First-visit default is "live"; a ?view= param wins, then the remembered
  // choice from local storage. User clicks set an override on top of that.
  const storedView = useSyncExternalStore(
    subscribeView,
    readStoredView,
    serverView
  )
  const [viewOverride, setViewOverride] = useState<DataView | null>(null)
  const view = viewOverride ?? storedView
  const [offset, setOffset] = useState(0)

  // "New changes" is an independent filter on top of the view chips, kept
  // shareable in the URL (?new=true) like the view itself.
  const urlNewOnly = useSyncExternalStore(
    subscribeView,
    readStoredNew,
    serverNew
  )
  const [newOverride, setNewOverride] = useState<boolean | null>(null)
  const newOnly = newOverride ?? urlNewOnly
  const [mode, setMode] = useState<"hosts" | "services">("hosts")

  // Typing should not fire one request per keystroke.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(searchInput)
      setOffset(0)
      writeQueryToUrl(searchInput)
    }, 300)

    return () => window.clearTimeout(timer)
  }, [searchInput])

  function handleViewChange(next: DataView) {
    setViewOverride(next)
    setOffset(0)
    window.localStorage.setItem(VIEW_STORAGE_KEY, next)
    writeViewToUrl(next)
  }

  function handleNewOnlyChange(next: boolean) {
    setNewOverride(next)
    setOffset(0)
    writeNewToUrl(next)
  }

  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)

  async function handleExport(currentQuery: string) {
    setExporting(true)
    setExportError(null)
    try {
      const params = new URLSearchParams({ format: mode, view })
      if (programId !== null) {
        params.set("program_id", String(programId))
      }
      if (currentQuery.trim()) {
        params.set("q", currentQuery.trim())
      }
      const blob = await apiFetchBlob(`/data/export.csv?${params.toString()}`)
      const url = URL.createObjectURL(blob)
      const link = document.createElement("a")
      link.href = url
      link.download = `surfacex-${mode}.csv`
      link.click()
      URL.revokeObjectURL(url)
    } catch (cause) {
      setExportError(errorMessage(cause))
    } finally {
      setExporting(false)
    }
  }

  // One filtering path: the typed query plus chip-generated terms
  // (New changes -> new:, port input -> port:N) compose a single q string
  // sent to both views. Program/view remain structural params.
  const queryString = [
    search.trim(),
    portFilter !== null ? `port:${portFilter}` : "",
    newOnly ? "new:" : "",
  ]
    .filter(Boolean)
    .join(" ")
  const newCountQuery = [
    search.trim(),
    portFilter !== null ? `port:${portFilter}` : "",
    "new:",
  ]
    .filter(Boolean)
    .join(" ")

  const { rows, loading, error, reload } = useDataRows({
    programId,
    view,
    query: queryString,
    limit: PAGE_SIZE,
    offset,
    refreshInterval: 60000,
    enabled: mode === "hosts",
  })
  const {
    rows: serviceRows,
    loading: servicesLoading,
    error: servicesError,
    reload: reloadServices,
  } = useDataServices({
    programId,
    view,
    query: queryString,
    limit: PAGE_SIZE,
    offset,
    refreshInterval: 60000,
    enabled: mode === "services",
  })
  const { counts, reload: reloadCounts } = useDataCounts({
    programId,
    query: queryString,
  })
  // Hosts with unacknowledged changes under the same other filters; its
  // "all" count is the New-changes chip total.
  const { counts: newCounts, reload: reloadNewCounts } = useDataCounts({
    programId,
    query: newCountQuery,
  })
  const {
    selectedRow,
    selectHost,
    closeHost,
    canPrevious,
    canNext,
    selectPrevious,
    selectNext,
  } = useHostSelection(rows)

  const filtered =
    programId !== null || search !== "" || view !== "all" || newOnly ||
    portFilter !== null

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data"
        description="Every discovered hostname across programs, one row per subdomain with DNS and web data."
        actions={
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => void handleExport(queryString)}
              disabled={exporting}
            >
              <DownloadIcon />
              {exporting ? "Exporting…" : `Export ${mode}`}
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                if (mode === "hosts") {
                  void reload()
                } else {
                  void reloadServices()
                }
                void reloadCounts()
                void reloadNewCounts()
              }}
              disabled={mode === "hosts" ? loading : servicesLoading}
            >
              <RefreshCwIcon />
              Refresh
            </Button>
          </div>
        }
      />

      <FormMessage
        message={
          programsError ??
          (mode === "hosts" ? error : servicesError) ??
          exportError
        }
      />

      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-[220px] flex-1">
            <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
            <Input
              type="search"
              value={searchInput}
              onChange={(event) =>
                setSearchInputOverride(event.target.value)
              }
              placeholder="Search hosts or titles… e.g. tech:wordpress port:443"
              aria-label="Search hosts and titles (keys: tech:, port:, status:, title:, domain:, new:, cdn:)"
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
          <div className="w-40">
            <Input
              type="number"
              min={1}
              max={65535}
              value={portInput}
              onChange={(event) => {
                setPortInput(event.target.value)
                setOffset(0)
              }}
              placeholder="Open port (e.g. 443)"
              aria-label="Filter by open port"
              className="h-8"
            />
          </div>
        </div>

        <p className="text-[0.625rem] text-muted-foreground">
          Keys: tech: port: status: title: domain: new:7d cdn:false — terms
          combine with AND, quotes supported (e.g. title:&quot;login page&quot;).
        </p>

        <div className="flex flex-wrap items-center gap-2">
          <ViewChips
            value={view}
            onChange={handleViewChange}
            counts={counts}
            newOnly={newOnly}
            onNewOnlyChange={handleNewOnlyChange}
            newCount={newCounts ? newCounts.all : null}
          />
          <div
            className="ml-auto flex items-center gap-2"
            role="group"
            aria-label="Result type"
          >
            <Button
              size="sm"
              variant={mode === "hosts" ? "default" : "outline"}
              aria-pressed={mode === "hosts"}
              onClick={() => {
                setMode("hosts")
                setOffset(0)
              }}
            >
              Hosts
            </Button>
            <Button
              size="sm"
              variant={mode === "services" ? "default" : "outline"}
              aria-pressed={mode === "services"}
              onClick={() => {
                setMode("services")
                setOffset(0)
              }}
            >
              Services
            </Button>
          </div>
        </div>

        {mode === "hosts" ? (
          <DataTable
            rows={rows}
            loading={loading}
            filtered={filtered}
            onSelectHost={selectHost}
          />
        ) : (
          <DataServicesTable
            rows={serviceRows}
            loading={servicesLoading}
            filtered={filtered}
          />
        )}
        <Pagination
          offset={offset}
          limit={PAGE_SIZE}
          count={mode === "hosts" ? rows.length : serviceRows.length}
          onPrevious={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          onNext={() => setOffset(offset + PAGE_SIZE)}
        />
      </div>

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
        onChangesAcknowledged={() => {
          void reload(true)
          void reloadServices(true)
          void reloadCounts()
          void reloadNewCounts()
        }}
      />
    </div>
  )
}
