export type Program = {
  id: number
  name: string
  scope: string[]
  enabled_stages: string[]
  created_at: string
}

export type JobStatus = "pending" | "running" | "done" | "failed"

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
  error: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
}

export type Subdomain = {
  id: number
  hostname: string
  sources: string[]
  first_seen: string
  last_seen: string
  is_new: boolean
}

export type Me = {
  ok: boolean
  username: string
}
