import type { VariantProps } from "class-variance-authority"

import { Badge, badgeVariants } from "@/components/atoms/badge"
import type { DataHttpService, DataRow } from "@/lib/types"

type BadgeVariant = VariantProps<typeof badgeVariants>["variant"]

export function primaryService(row: DataRow): DataHttpService | null {
  return (
    row.http.find((service) => service.port === 443 && !service.stale) ??
    row.http.find((service) => service.port === 443) ??
    row.http.find((service) => !service.stale) ??
    row.http[0] ??
    null
  )
}

export function uniqueTech(services: DataHttpService[]): string[] {
  const seen = new Set<string>()
  const tech: string[] = []
  for (const service of services) {
    for (const value of service.tech) {
      if (!seen.has(value)) {
        seen.add(value)
        tech.push(value)
      }
    }
  }
  return tech
}

type HostStatusInfo = {
  label: string
  variant: BadgeVariant
  detail: string
}

/**
 * One combined DNS+HTTP status for a host row, so the list needs a single
 * Status column instead of separate DNS and HTTP columns.
 */
export function getHostStatus(row: DataRow): HostStatusInfo {
  const primary = primaryService(row)

  if (primary) {
    const ports = row.http
      .map((service) => `${service.port} · ${service.status_code ?? "—"}`)
      .join(", ")
    if (primary.wildcard) {
      return { label: "Wildcard / parked", variant: "muted", detail: ports }
    }
    if (primary.stale) {
      return {
        label: `Stale · ${primary.status_code ?? "—"}`,
        variant: "muted",
        detail: ports,
      }
    }
    const code = primary.status_code
    if (code === null) {
      return { label: "No answer", variant: "muted", detail: ports }
    }
    if (code >= 200 && code < 300) {
      return { label: `Live · ${code}`, variant: "success", detail: ports }
    }
    if (code >= 300 && code < 400) {
      return { label: `Redirect · ${code}`, variant: "warning", detail: ports }
    }
    return { label: `Error · ${code}`, variant: "destructive", detail: ports }
  }

  if (!row.dns_checked_at) {
    return { label: "Pending", variant: "muted", detail: "—" }
  }
  if (row.resolved) {
    return {
      label: "Resolves, no web",
      variant: "secondary",
      detail: row.ips.join(", ") || "—",
    }
  }
  return { label: "No DNS record", variant: "warning", detail: "—" }
}

export function HostStatus({ row }: { row: DataRow }) {
  const status = getHostStatus(row)
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Badge variant={status.variant}>{status.label}</Badge>
      <span className="font-mono text-[0.625rem] break-all text-muted-foreground">
        {status.detail}
      </span>
    </div>
  )
}
