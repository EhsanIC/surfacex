import datasetJson from "@/lib/mock/dataset.json"
import { ApiError } from "@/lib/api-error"
import {
  parseSearchQuery,
  SearchSyntaxError,
  type SearchQuery,
} from "@/lib/mock/search-query"
import type {
  Change,
  ChangeList,
  DataCounts,
  DataRow,
  DataService,
  DnsSummary,
  HttpService,
  HttpSummary,
  Job,
  Program,
  Subdomain,
} from "@/lib/types"

/**
 * Local, read-only stand-in for the FastAPI dashboard endpoints.
 *
 * The mockup branch bundles a frozen snapshot exported from the database and
 * evaluates the same filters in the browser, so the dashboard works on Vercel
 * with no backend. Mutating requests are intentionally no-ops.
 */

type Dataset = {
  exportedAt: string
  programs: Program[]
  jobs: Job[]
  data: DataRow[]
  services: DataService[]
  changes: Record<string, Change[]>
  dnsSummaries: Record<string, DnsSummary>
  httpSummaries: Record<string, HttpSummary>
}

const dataset = datasetJson as unknown as Dataset
const EXPORTED_AT_MS = Date.parse(dataset.exportedAt)
const DAY_MS = 86_400_000
const DEFAULT_PAGE_SIZE = 50
const MAX_PAGE_SIZE = 200

const CHANGE_KINDS = [
  "host_new",
  "host_became_resolved",
  "host_became_unresolved",
  "ips_changed",
  "cname_changed",
  "service_new",
  "service_status_changed",
  "service_title_changed",
  "service_tech_changed",
  "port_new",
  "cert_changed",
]
const CHANGE_KIND_SET = new Set(CHANGE_KINDS)

const hostsByKey = new Map<string, DataRow>()
for (const row of dataset.data) {
  hostsByKey.set(`${row.program_id}:${row.hostname}`, row)
}

function hostFor(programId: number, hostname: string): DataRow | undefined {
  return hostsByKey.get(`${programId}:${hostname}`)
}

function programExists(programId: number): boolean {
  return dataset.programs.some((program) => program.id === programId)
}

function parseUrl(path: string): { pathname: string; params: URLSearchParams } {
  const url = new URL(path, "http://mock.local")
  return { pathname: url.pathname, params: url.searchParams }
}

function intParam(params: URLSearchParams, name: string): number | null {
  const raw = params.get(name)
  if (raw === null || !/^-?\d+$/.test(raw.trim())) {
    return null
  }
  return Number(raw.trim())
}

function boolParam(params: URLSearchParams, name: string): boolean | null {
  const raw = params.get(name)
  if (raw === "true") {
    return true
  }
  if (raw === "false") {
    return false
  }
  return null
}

function paginate<T>(rows: T[], params: URLSearchParams): T[] {
  const limitRaw = intParam(params, "limit") ?? DEFAULT_PAGE_SIZE
  const limit = Math.min(Math.max(limitRaw, 1), MAX_PAGE_SIZE)
  const offsetRaw = intParam(params, "offset") ?? 0
  const offset = Math.max(offsetRaw, 0)
  return rows.slice(offset, offset + limit)
}

function contains(haystack: string | null | undefined, needle: string): boolean {
  return (haystack ?? "").toLowerCase().includes(needle.toLowerCase())
}

function compareStrings(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0
}

function byHostnameThenId(a: DataRow, b: DataRow): number {
  return compareStrings(a.hostname, b.hostname) || a.id - b.id
}

function byHostnameThenPort(a: DataService, b: DataService): number {
  return compareStrings(a.hostname, b.hostname) || a.port - b.port
}

function parseQ(text: string | null): SearchQuery {
  try {
    return parseSearchQuery(text ?? "")
  } catch (error) {
    if (error instanceof SearchSyntaxError) {
      throw new ApiError(400, error.message)
    }
    throw error
  }
}

function changesFor(programId: number): Change[] {
  return dataset.changes[String(programId)] ?? []
}

function hasUnackedChange(
  programId: number,
  hostname: string,
  newDays: number | null = null
): boolean {
  const cutoff =
    newDays === null ? null : EXPORTED_AT_MS - newDays * DAY_MS
  const host = hostname.toLowerCase()
  return changesFor(programId).some(
    (change) =>
      change.hostname.toLowerCase() === host &&
      change.acknowledged_at === null &&
      (cutoff === null || Date.parse(change.detected_at) >= cutoff)
  )
}

function hostHasCdnPort(row: DataRow): boolean {
  return row.ports.some((port) => port.is_cdn)
}

function hostInDomain(hostname: string, domain: string): boolean {
  const host = hostname.toLowerCase()
  return host === domain || host.endsWith(`.${domain}`)
}

// --- host (inventory) filters ---------------------------------------------

function matchesHostQuery(row: DataRow, query: SearchQuery): boolean {
  for (const term of query.freeText) {
    const matched =
      contains(row.hostname, term) ||
      contains(row.cname, term) ||
      contains(row.program_name, term) ||
      row.http.some((service) => contains(service.title, term))
    if (!matched) {
      return false
    }
  }

  for (const tech of query.tech) {
    if (
      !row.http.some((service) =>
        service.tech.some((item) => contains(item, tech))
      )
    ) {
      return false
    }
  }

  for (const title of query.titles) {
    if (!row.http.some((service) => contains(service.title, title))) {
      return false
    }
  }

  for (const status of query.statuses) {
    if (!row.http.some((service) => service.status_code === status)) {
      return false
    }
  }

  for (const port of query.ports) {
    const matched =
      row.http.some((service) => service.port === port) ||
      row.ports.some((item) => item.port === port)
    if (!matched) {
      return false
    }
  }

  for (const domain of query.domains) {
    if (!hostInDomain(row.hostname, domain)) {
      return false
    }
  }

  if (query.new && !hasUnackedChange(row.program_id, row.hostname, query.newDays)) {
    return false
  }

  if (query.cdn === true && !hostHasCdnPort(row)) {
    return false
  }
  if (query.cdn === false && hostHasCdnPort(row)) {
    return false
  }

  return true
}

/** Host filters shared by /data and /data/counts (everything except view/id). */
function baseHostRows(params: URLSearchParams): DataRow[] {
  const programId = intParam(params, "program_id")
  const port = intParam(params, "port")
  const newOnly = params.get("new") === "true"
  const search = (params.get("search") ?? "").trim()
  const query = parseQ(params.get("q"))

  return dataset.data.filter((row) => {
    if (programId !== null && row.program_id !== programId) {
      return false
    }
    if (port !== null && !row.ports.some((item) => item.port === port)) {
      return false
    }
    if (newOnly && !row.has_unacked_changes) {
      return false
    }
    if (
      search &&
      !(
        contains(row.hostname, search) ||
        contains(row.cname, search) ||
        contains(row.program_name, search)
      )
    ) {
      return false
    }
    return matchesHostQuery(row, query)
  })
}

function applyHostView(
  rows: DataRow[],
  view: string | null,
  resolved: boolean | null,
  hasHttp: boolean | null
): DataRow[] {
  if (view === "pending") {
    return rows.filter((row) => row.dns_checked_at === null)
  }
  if (view === "live") {
    return rows.filter((row) =>
      row.http.some((service) => !service.stale)
    )
  }
  if (view === null) {
    return rows.filter((row) => {
      if (resolved !== null && row.resolved !== resolved) {
        return false
      }
      if (hasHttp !== null && (row.http.length > 0) !== hasHttp) {
        return false
      }
      return true
    })
  }
  return rows
}

function listData(params: URLSearchParams): DataRow[] {
  const id = intParam(params, "id")
  let rows = baseHostRows(params)
  if (id !== null) {
    rows = rows.filter((row) => row.id === id)
  }
  rows = applyHostView(
    rows,
    params.get("view"),
    boolParam(params, "resolved"),
    boolParam(params, "has_http")
  )
  return rows.sort(byHostnameThenId)
}

function dataCounts(params: URLSearchParams): DataCounts {
  const rows = baseHostRows(params)
  return {
    all: rows.length,
    live: rows.filter((row) => row.http.some((service) => !service.stale))
      .length,
    pending: rows.filter((row) => row.dns_checked_at === null).length,
  }
}

// --- service filters -------------------------------------------------------

function matchesServiceQuery(
  service: DataService,
  host: DataRow | undefined,
  query: SearchQuery,
  { programId, freeTextContext }: { programId: number; freeTextContext: boolean }
): boolean {
  for (const term of query.freeText) {
    const matched =
      contains(service.hostname, term) ||
      contains(service.title, term) ||
      (freeTextContext &&
        (contains(host?.cname, term) || contains(host?.program_name, term)))
    if (!matched) {
      return false
    }
  }

  for (const tech of query.tech) {
    if (!service.tech.some((item) => contains(item, tech))) {
      return false
    }
  }

  for (const title of query.titles) {
    if (!contains(service.title, title)) {
      return false
    }
  }

  for (const status of query.statuses) {
    if (service.status_code !== status) {
      return false
    }
  }

  for (const port of query.ports) {
    const matched =
      service.port === port ||
      Boolean(host?.ports.some((item) => item.port === port))
    if (!matched) {
      return false
    }
  }

  for (const domain of query.domains) {
    if (!hostInDomain(service.hostname, domain)) {
      return false
    }
  }

  if (query.new && !hasUnackedChange(programId, service.hostname, query.newDays)) {
    return false
  }

  if (query.cdn === true && !(host && hostHasCdnPort(host))) {
    return false
  }
  if (query.cdn === false && host && hostHasCdnPort(host)) {
    return false
  }

  return true
}

function listDataServices(params: URLSearchParams): DataService[] {
  const programId = intParam(params, "program_id")
  const view = params.get("view")
  const search = (params.get("search") ?? "").trim()
  const newOnly = params.get("new") === "true"
  const port = intParam(params, "port")
  const query = parseQ(params.get("q"))

  return dataset.services
    .filter((service) => {
      if (programId !== null && service.program_id !== programId) {
        return false
      }
      const host = hostFor(service.program_id, service.hostname)
      if (view === "live" && service.stale) {
        return false
      }
      if (view === "pending" && (!host || host.dns_checked_at !== null)) {
        return false
      }
      if (
        search &&
        !(
          contains(service.hostname, search) ||
          contains(service.title, search) ||
          contains(service.program_name, search)
        )
      ) {
        return false
      }
      if (
        newOnly &&
        !hasUnackedChange(service.program_id, service.hostname)
      ) {
        return false
      }
      if (
        port !== null &&
        !(
          service.port === port ||
          host?.ports.some((item) => item.port === port)
        )
      ) {
        return false
      }
      return matchesServiceQuery(service, host, query, {
        programId: service.program_id,
        freeTextContext: true,
      })
    })
    .sort(byHostnameThenPort)
}

function compareNullable(
  a: string | number | null | undefined,
  b: string | number | null | undefined,
  order: "asc" | "desc"
): number {
  const aNull = a === null || a === undefined
  const bNull = b === null || b === undefined
  if (aNull && bNull) {
    return 0
  }
  if (aNull) {
    return 1
  }
  if (bNull) {
    return -1
  }
  const diff =
    typeof a === "number" && typeof b === "number"
      ? a - b
      : compareStrings(String(a), String(b))
  return order === "desc" ? -diff : diff
}

const HTTP_SORT_KEYS: Record<
  string,
  (service: DataService) => string | number | null
> = {
  hostname: (service) => service.hostname,
  port: (service) => service.port,
  status: (service) => service.status_code,
  title: (service) => service.title,
  tech: (service) => service.tech.join(", "),
  final_url: (service) => service.final_url,
}

function listProgramHttp(
  programId: number,
  params: URLSearchParams
): HttpService[] {
  if (!programExists(programId)) {
    throw new ApiError(404, "program not found")
  }

  const port = intParam(params, "port")
  const statusCode = intParam(params, "status_code")
  const tech = (params.get("tech") ?? "").trim()
  const stale = boolParam(params, "stale")
  const wildcard = boolParam(params, "wildcard")
  const search = (params.get("search") ?? "").trim()
  const query = parseQ(params.get("q"))
  const order = params.get("order") === "desc" ? "desc" : "asc"
  const sortKey =
    HTTP_SORT_KEYS[params.get("sort") ?? "hostname"] ??
    HTTP_SORT_KEYS.hostname

  const rows = dataset.services
    .filter((service) => {
      if (service.program_id !== programId) {
        return false
      }
      if (port !== null && service.port !== port) {
        return false
      }
      if (statusCode !== null && service.status_code !== statusCode) {
        return false
      }
      if (tech && !service.tech.some((item) => contains(item, tech))) {
        return false
      }
      if (stale !== null && service.stale !== stale) {
        return false
      }
      if (wildcard !== null && service.wildcard !== wildcard) {
        return false
      }
      if (search && !contains(service.hostname, search)) {
        return false
      }
      const host = hostFor(programId, service.hostname)
      return matchesServiceQuery(service, host, query, {
        programId,
        freeTextContext: false,
      })
    })
    .sort(
      (a, b) =>
        compareNullable(sortKey(a), sortKey(b), order) ||
        compareStrings(a.hostname, b.hostname) ||
        a.port - b.port
    )

  return paginate(rows, params)
}

// --- changes / subdomains --------------------------------------------------

function filterChanges(
  programId: number,
  params: URLSearchParams
): Change[] {
  const domain = (params.get("domain") ?? "").trim()
  const kinds = params.getAll("kind")
  const acknowledged = params.get("acknowledged") ?? "all"
  const since = params.get("since")
  const hostname = (params.get("hostname") ?? "").trim().toLowerCase()
  const cursor = params.get("cursor")

  if (
    acknowledged !== "all" &&
    acknowledged !== "true" &&
    acknowledged !== "false"
  ) {
    throw new ApiError(400, "invalid acknowledged filter")
  }

  let cursorMs: number | null = null
  let cursorId: number | null = null
  if (cursor) {
    const separator = cursor.lastIndexOf(",")
    const parsedMs = Date.parse(cursor.slice(0, separator))
    const parsedId = Number(cursor.slice(separator + 1))
    if (
      separator <= 0 ||
      Number.isNaN(parsedMs) ||
      !Number.isInteger(parsedId)
    ) {
      throw new ApiError(400, "invalid cursor")
    }
    cursorMs = parsedMs
    cursorId = parsedId
  }

  let items = changesFor(programId).filter((change) => {
    if (domain && change.domain !== domain) {
      return false
    }
    if (kinds.length > 0 && !kinds.includes(change.kind)) {
      return false
    }
    if (acknowledged === "true" && change.acknowledged_at === null) {
      return false
    }
    if (acknowledged === "false" && change.acknowledged_at !== null) {
      return false
    }
    if (since) {
      const sinceMs = Date.parse(since)
      if (!Number.isNaN(sinceMs) && Date.parse(change.detected_at) < sinceMs) {
        return false
      }
    }
    if (hostname && change.hostname.toLowerCase() !== hostname) {
      return false
    }
    if (cursorMs !== null && cursorId !== null) {
      const detectedMs = Date.parse(change.detected_at)
      if (
        !(
          detectedMs < cursorMs ||
          (detectedMs === cursorMs && change.id < cursorId)
        )
      ) {
        return false
      }
    }
    return true
  })

  items = items.sort(
    (a, b) =>
      Date.parse(b.detected_at) - Date.parse(a.detected_at) || b.id - a.id
  )
  return items
}

function listChanges(programId: number, params: URLSearchParams): ChangeList {
  if (!programExists(programId)) {
    throw new ApiError(404, "program not found")
  }
  const unknownKinds = params
    .getAll("kind")
    .filter((kind) => !CHANGE_KIND_SET.has(kind))
  if (unknownKinds.length > 0) {
    throw new ApiError(
      400,
      `unknown change kind(s): ${unknownKinds.join(", ")}`
    )
  }
  const limitRaw = intParam(params, "limit") ?? DEFAULT_PAGE_SIZE
  const limit = Math.min(Math.max(limitRaw, 1), 100)
  const items = filterChanges(programId, params)
  const page = items.slice(0, limit)
  const nextCursor =
    items.length > limit && page.length > 0
      ? `${page[page.length - 1].detected_at},${page[page.length - 1].id}`
      : null
  return { items: page, next_cursor: nextCursor }
}

function changeCounts(programId: number) {
  if (!programExists(programId)) {
    throw new ApiError(404, "program not found")
  }
  const byKind: Record<string, number> = {}
  for (const kind of CHANGE_KINDS) {
    byKind[kind] = 0
  }
  const cutoff = EXPORTED_AT_MS - 7 * DAY_MS
  for (const change of changesFor(programId)) {
    if (
      change.acknowledged_at === null &&
      Date.parse(change.detected_at) >= cutoff &&
      change.kind in byKind
    ) {
      byKind[change.kind] += 1
    }
  }
  return {
    total: Object.values(byKind).reduce((sum, count) => sum + count, 0),
    by_kind: byKind,
  }
}

function listSubdomains(programId: number, params: URLSearchParams): Subdomain[] {
  if (!programExists(programId)) {
    throw new ApiError(404, "program not found")
  }
  const newOnly = params.get("new") === "true"
  const search = (params.get("search") ?? "").trim()
  const rows = dataset.data
    .filter((row) => {
      if (row.program_id !== programId) {
        return false
      }
      if (newOnly && !row.is_new) {
        return false
      }
      if (search && !contains(row.hostname, search)) {
        return false
      }
      return true
    })
    .sort(
      (a, b) => Date.parse(b.first_seen) - Date.parse(a.first_seen) || b.id - a.id
    )

  return paginate(rows, params).map((row) => ({
    id: row.id,
    hostname: row.hostname,
    sources: row.sources,
    ips: row.ips,
    cname: row.cname,
    resolved: row.resolved,
    first_seen: row.first_seen,
    last_seen: row.last_seen,
    last_resolved_at: row.last_resolved_at,
    dns_checked_at: row.dns_checked_at,
    is_new: row.is_new,
  }))
}

// --- CSV export ------------------------------------------------------------

function csvSafe(value: unknown): string {
  if (value === null || value === undefined) {
    return ""
  }
  let text: string
  if (Array.isArray(value)) {
    text = value.map(String).join("; ")
  } else if (typeof value === "boolean") {
    text = value ? "True" : "False"
  } else {
    text = String(value)
  }
  if (/^[ \t\r\n]*[=+\-@]/.test(text)) {
    text = `'${text}`
  }
  return text
}

function csvLine(values: unknown[]): string {
  return (
    values
      .map((value) => {
        const text = csvSafe(value)
        return /[",\r\n]/.test(text)
          ? `"${text.replace(/"/g, '""')}"`
          : text
      })
      .join(",") + "\n"
  )
}

function exportHostsCsv(params: URLSearchParams): string {
  let rows = baseHostRows(params)
  rows = applyHostView(
    rows,
    params.get("view"),
    boolParam(params, "resolved"),
    boolParam(params, "has_http")
  )
  rows = rows.sort(byHostnameThenId)

  let csv = csvLine([
    "hostname",
    "program_name",
    "sources",
    "ips",
    "cname",
    "resolved",
    "dns_checked_at",
    "last_resolved_at",
    "first_seen",
    "last_seen",
    "http_services",
    "open_ports",
  ])
  for (const row of rows) {
    const services = (row.http ?? [])
      .map((service) =>
        `${service.port} ${service.scheme} ${service.status_code ?? ""} ${
          service.title ?? ""
        } [${(service.tech ?? []).join(", ")}]`.trim()
      )
      .join("; ")
    const openPorts = (row.ports ?? [])
      .map(
        (port) =>
          `${port.ip}:${port.port}/${port.protocol}${port.is_cdn ? " (cdn)" : ""}`
      )
      .join("; ")
    csv += csvLine([
      row.hostname,
      row.program_name,
      row.sources.join("; "),
      row.ips.join("; "),
      row.cname,
      row.resolved,
      row.dns_checked_at,
      row.last_resolved_at,
      row.first_seen,
      row.last_seen,
      services,
      openPorts,
    ])
  }
  return csv
}

function exportServicesCsv(params: URLSearchParams): string {
  const rows = listDataServices(params)
  let csv = csvLine([
    "hostname",
    "program_name",
    "port",
    "scheme",
    "status_code",
    "title",
    "tech",
    "url",
    "final_url",
    "wildcard",
    "stale",
    "last_checked_at",
    "tls_subject_dn",
    "tls_issuer_dn",
    "tls_sans",
    "tls_not_after",
    "tls_fingerprint_sha256",
  ])
  for (const row of rows) {
    csv += csvLine([
      row.hostname,
      row.program_name,
      row.port,
      row.scheme,
      row.status_code,
      row.title,
      row.tech.join("; "),
      row.url,
      row.final_url,
      row.wildcard,
      row.stale,
      row.last_checked_at,
      row.tls_subject_dn,
      row.tls_issuer_dn,
      row.tls_sans.join("; "),
      row.tls_not_after,
      row.tls_fingerprint_sha256,
    ])
  }
  return csv
}

// --- public mock fetch -----------------------------------------------------

function routeGet<T>(path: string): T {
  const { pathname, params } = parseUrl(path)

  if (pathname === "/programs") {
    return dataset.programs as T
  }

  if (pathname === "/jobs") {
    const programId = intParam(params, "program_id")
    const rows = dataset.jobs
      .filter((job) => programId === null || job.program_id === programId)
      .sort((a, b) => b.id - a.id)
    return paginate(rows, params) as T
  }

  const jobMatch = /^\/jobs\/(\d+)$/.exec(pathname)
  if (jobMatch) {
    const jobId = Number(jobMatch[1])
    const job = dataset.jobs.find((item) => item.id === jobId)
    if (!job) {
      throw new ApiError(404, "job not found")
    }
    return job as T
  }

  if (pathname === "/data/counts") {
    return dataCounts(params) as T
  }

  if (pathname === "/data/services") {
    return paginate(listDataServices(params), params) as T
  }

  if (pathname === "/data") {
    return paginate(listData(params), params) as T
  }

  const programMatch = /^\/programs\/(\d+)\/([a-z-]+)$/.exec(pathname)
  if (programMatch) {
    const programId = Number(programMatch[1])
    const resource = programMatch[2]

    if (resource === "http") {
      return listProgramHttp(programId, params) as T
    }
    if (resource === "http-summary") {
      if (!programExists(programId)) {
        throw new ApiError(404, "program not found")
      }
      return dataset.httpSummaries[String(programId)] as T
    }
    if (resource === "dns-summary") {
      if (!programExists(programId)) {
        throw new ApiError(404, "program not found")
      }
      return dataset.dnsSummaries[String(programId)] as T
    }
    if (resource === "changes") {
      return listChanges(programId, params) as T
    }
    if (resource === "subdomains") {
      return listSubdomains(programId, params) as T
    }
  }

  const changeCountsMatch = /^\/programs\/(\d+)\/changes\/counts$/.exec(
    pathname
  )
  if (changeCountsMatch) {
    return changeCounts(Number(changeCountsMatch[1])) as T
  }

  throw new ApiError(404, "Not found")
}

export async function mockFetch<T>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase()
  if (method !== "GET") {
    // Mockup demo: backend mutations are disabled.
    throw new ApiError(405, "This action is disabled in the mockup demo.")
  }
  return routeGet<T>(path)
}

export async function mockFetchBlob(path: string): Promise<Blob> {
  const { pathname, params } = parseUrl(path)
  if (pathname !== "/data/export.csv") {
    throw new ApiError(404, "Not found")
  }
  const format = params.get("format") === "services" ? "services" : "hosts"
  const csv =
    format === "services" ? exportServicesCsv(params) : exportHostsCsv(params)
  return new Blob([csv], { type: "text/csv;charset=utf-8" })
}
