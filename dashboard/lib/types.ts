export type Program = {
  id: number
  name: string
  scope: string[]
  enabled_stages: string[]
  created_at: string
}

export type JobStatus = "pending" | "running" | "done" | "failed"

export type JobStage = "subdomains" | "dns" | "http"

export type Job = {
  id: number
  program_id: number
  program_name: string
  domain: string
  stages: string[]
  status: JobStatus
  found: number | null
  new: number | null
  updated: number | null
  dropped: number | null
  newly_resolved: number | null
  no_longer_resolving: number | null
  error: string | null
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

export type Me = {
  ok: boolean
  username: string
}
