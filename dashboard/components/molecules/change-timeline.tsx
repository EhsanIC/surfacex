"use client"

import { Badge } from "@/components/atoms/badge"
import { Button } from "@/components/atoms/button"
import { Skeleton } from "@/components/atoms/skeleton"
import { formatDate } from "@/lib/format"
import type { Change, ChangeKind } from "@/lib/types"

const KIND_LABELS: Record<ChangeKind, string> = {
  host_new: "New host",
  host_became_resolved: "Became resolved",
  host_became_unresolved: "Became unresolved",
  ips_changed: "IPs changed",
  cname_changed: "CNAME changed",
  service_new: "New service",
  service_status_changed: "Status changed",
  service_title_changed: "Title changed",
  service_tech_changed: "Technologies changed",
  port_new: "New port",
  cert_changed: "Certificate changed",
}

function kindVariant(
  kind: ChangeKind
): "success" | "warning" | "destructive" | "muted" {
  switch (kind) {
    case "host_new":
    case "service_new":
    case "port_new":
    case "host_became_resolved":
      return "success"
    case "host_became_unresolved":
      return "destructive"
    case "ips_changed":
    case "cname_changed":
    case "service_status_changed":
    case "service_title_changed":
    case "service_tech_changed":
    case "cert_changed":
      return "warning"
    default:
      return "muted"
  }
}

type ChangeValue = Change["new_value"]

function asRecord(value: ChangeValue): Record<string, unknown> | null {
  return value !== null &&
    typeof value === "object" &&
    !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null
}

function asStringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : []
}

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "—"
  }
  return String(value)
}

function formatChange(change: Change): string {
  const oldRecord = asRecord(change.old_value)
  const newRecord = asRecord(change.new_value)

  switch (change.kind) {
    case "cert_changed": {
      const oldSans = oldRecord ? asStringList(oldRecord.sans) : []
      const newSans = newRecord ? asStringList(newRecord.sans) : []
      const subject = displayValue(newRecord?.subject_dn)
      return `${subject !== "—" ? `${subject} · ` : ""}SANs ${oldSans.join(", ") || "—"} → ${newSans.join(", ") || "—"}`
    }
    case "port_new": {
      const ip = displayValue(newRecord?.ip)
      const port = displayValue(newRecord?.port)
      const protocol = displayValue(newRecord?.protocol)
      return `${ip}:${port}${protocol !== "—" ? `/${protocol}` : ""} opened`
    }
    case "host_new": {
      const sources = newRecord ? asStringList(newRecord.sources) : []
      return sources.length > 0
        ? `First seen via ${sources.join(", ")}`
        : "First seen"
    }
    case "host_became_resolved": {
      const ips = newRecord ? asStringList(newRecord.ips) : []
      const cname = newRecord ? displayValue(newRecord.cname) : "—"
      return `Now resolves to ${ips.join(", ") || "—"}${cname !== "—" ? ` (CNAME ${cname})` : ""}`
    }
    case "host_became_unresolved": {
      const ips = oldRecord ? asStringList(oldRecord.ips) : []
      return ips.length > 0
        ? `No longer resolves (was ${ips.join(", ")})`
        : "No longer resolves"
    }
    case "ips_changed": {
      const oldIps = oldRecord ? asStringList(oldRecord.ips) : []
      const newIps = newRecord ? asStringList(newRecord.ips) : []
      return `${oldIps.join(", ") || "—"} → ${newIps.join(", ") || "—"}`
    }
    case "cname_changed":
      return `${displayValue(oldRecord?.cname)} → ${displayValue(newRecord?.cname)}`
    case "service_new": {
      const port = displayValue(newRecord?.port)
      const status = displayValue(newRecord?.status_code)
      const title = displayValue(newRecord?.title)
      return `:${port} · ${status}${title !== "—" ? ` · ${title}` : ""}`
    }
    case "service_status_changed":
      return `${displayValue(oldRecord?.status_code)} → ${displayValue(newRecord?.status_code)}`
    case "service_title_changed":
      return `“${displayValue(oldRecord?.title)}” → “${displayValue(newRecord?.title)}”`
    case "service_tech_changed": {
      const oldTech = oldRecord ? asStringList(oldRecord.tech) : []
      const newTech = newRecord ? asStringList(newRecord.tech) : []
      return `${oldTech.join(", ") || "—"} → ${newTech.join(", ") || "—"}`
    }
    default:
      return ""
  }
}

type ChangeTimelineProps = {
  items: Change[]
  loading: boolean
  error: string | null
  /** Unacknowledged loaded changes the user can mark read, if provided. */
  unackedCount: number
  onAcknowledge?: () => void
  acknowledging?: boolean
  acknowledgeDisabled?: boolean
}

export function ChangeTimeline({
  items,
  loading,
  error,
  unackedCount,
  onAcknowledge,
  acknowledging = false,
  acknowledgeDisabled = false,
}: ChangeTimelineProps) {
  if (loading && items.length === 0) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-8 w-full" />
      </div>
    )
  }

  if (error) {
    return (
      <p className="text-xs text-muted-foreground">
        Could not load changes: {error}
      </p>
    )
  }

  if (items.length === 0) {
    return (
      <p className="text-xs text-muted-foreground">
        No changes recorded for this host yet. Changes appear here after a
        later scan sees something new or different.
      </p>
    )
  }

  return (
    <div className="space-y-2">
      <ol className="space-y-2">
        {items.map((change) => (
          <li key={change.id} className="border p-2.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge variant={kindVariant(change.kind)}>
                {KIND_LABELS[change.kind] ?? change.kind}
              </Badge>
              {change.acknowledged_at === null ? (
                <Badge variant="outline">Unread</Badge>
              ) : null}
              <span className="text-[0.625rem] text-muted-foreground">
                {formatDate(change.detected_at)}
              </span>
            </div>
            <p className="mt-1.5 text-xs break-all">
              {formatChange(change)}
            </p>
          </li>
        ))}
      </ol>
      {onAcknowledge && unackedCount > 0 ? (
        <Button
          variant="outline"
          size="sm"
          onClick={acknowledgeDisabled ? undefined : onAcknowledge}
          disabled={acknowledging || acknowledgeDisabled}
          title={
            acknowledgeDisabled ? "Disabled in the mockup demo" : undefined
          }
        >
          Mark {unackedCount} shown change{unackedCount === 1 ? "" : "s"} read
        </Button>
      ) : null}
    </div>
  )
}
