export type Program = {
  id: number
  name: string
  scope: string[]
  enabled_stages: string[]
  created_at: string
  hosts_count?: number
  live_count?: number
  ports_authorized: boolean
  port_profile: string
  tls_enabled: boolean
}

export type JobStatus = "pending" | "running" | "done" | "failed"

export type JobStage = "subdomains" | "dns" | "ports" | "http"

export type Job = {
  id: number
  program_id: number
  program_name: string
  domain: string
  stages: string[]
  remaining_stages: string[]
  status: JobStatus
  found: number | null
  new: number | null
  updated: number | null
  dropped: number | null
  newly_resolved: number | null
  no_longer_resolving: number | null
  checked: number | null
  responded: number | null
  error: string | null
  warning: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
}

export type Subdomain = {
  id: number
  hostname: string
  sources: string[]
  ips: string[]
  cname: string | null
  resolved: boolean
  first_seen: string
  last_seen: string
  last_resolved_at: string | null
  dns_checked_at: string | null
  is_new: boolean
}

export type TlsFields = {
  tls_subject_dn: string | null
  tls_issuer_dn: string | null
  tls_sans: string[]
  tls_not_before: string | null
  tls_not_after: string | null
  tls_fingerprint_sha256: string | null
  tls_self_signed: boolean
  tls_mismatched: boolean
}

export type DataHttpService = TlsFields & {
  port: number
  scheme: string
  url: string
  final_url: string | null
  status_code: number | null
  title: string | null
  tech: string[]
  wildcard: boolean
  stale: boolean
  headers: Record<string, string>
  favicon: string | null
  content_length: number | null
  redirects_to_sibling: boolean
  changed: boolean
  is_new: boolean
  last_checked_at: string | null
}

export type ChangeKind =
  | "host_new"
  | "host_became_resolved"
  | "host_became_unresolved"
  | "ips_changed"
  | "cname_changed"
  | "service_new"
  | "service_status_changed"
  | "service_title_changed"
  | "service_tech_changed"
  | "port_new"
  | "cert_changed"

export type Change = {
  id: number
  program_id: number
  domain: string
  hostname: string
  entity_type: string
  entity_id: number | null
  kind: ChangeKind
  old_value: Record<string, unknown> | unknown[] | string | number | null
  new_value: Record<string, unknown> | unknown[] | string | number | null
  job_id: number | null
  detected_at: string
  acknowledged_at: string | null
}

export type ChangeList = {
  items: Change[]
  next_cursor: string | null
}

export type ChangeCounts = {
  total: number
  by_kind: Record<string, number>
}

export type DataView = "live" | "pending" | "all"

export type DataCounts = {
  all: number
  live: number
  pending: number
}

export type DataPort = {
  ip: string
  port: number
  protocol: string
  is_cdn: boolean
  first_seen: string
  last_seen: string
  last_checked_at: string
}

export type DataRow = {
  id: number
  program_id: number
  program_name: string
  hostname: string
  sources: string[]
  ips: string[]
  cname: string | null
  resolved: boolean
  dns_checked_at: string | null
  last_resolved_at: string | null
  first_seen: string
  last_seen: string
  is_new: boolean
  has_unacked_changes: boolean
  http: DataHttpService[]
  ports: DataPort[]
}

export type DnsSummary = {
  total: number
  resolved: number
  unresolved: number
  unchecked: number
  newly_resolved: number | null
  no_longer_resolving: number | null
  last_scan_at: string | null
  last_resolved_at: string | null
  last_error: string | null
}

export type HttpService = TlsFields & {
  id: number
  hostname: string
  port: number
  scheme: string
  url: string
  final_url: string | null
  status_code: number | null
  title: string | null
  tech: string[]
  headers: Record<string, string>
  favicon: string | null
  body_hash: string | null
  content_length: number | null
  signature: string | null
  wildcard: boolean
  stale: boolean
  redirects_to_sibling: boolean
  last_failure_reason: string | null
  changed: boolean
  is_new: boolean
  first_seen: string
  last_seen: string
  last_checked_at: string
}

export type HttpSummary = {
  total: number
  live: number
  stale: number
  wildcard: number
  new: number
  changed: number
  last_job_id: number | null
  last_checked: number | null
  last_responded: number | null
  last_error: string | null
  last_scan_at: string | null
}

export type DataService = HttpService & {
  program_id: number
  program_name: string
}

export type HttpSort = "hostname" | "status" | "title" | "tech" | "final_url"

export type Me = {
  ok: boolean
  username: string
}
