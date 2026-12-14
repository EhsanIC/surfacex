"use client"

import { useEffect, useState } from "react"
import Link from "next/link"
import { ChevronDownIcon, ChevronUpIcon } from "lucide-react"

import { Badge } from "@/components/atoms/badge"
import { Button, buttonVariants } from "@/components/atoms/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/atoms/dialog"
import { ChangeTimeline } from "@/components/molecules/change-timeline"
import { HostStatus } from "@/components/molecules/host-status"
import { SourceBadges } from "@/components/molecules/source-badges"
import { TagList } from "@/components/molecules/tag-list"
import { useHostChanges } from "@/hooks/use-host-changes"
import { apiFetch, errorMessage } from "@/lib/api"
import { formatDate } from "@/lib/format"
import { clearQueryCache } from "@/lib/query-cache"
import type { DataHttpService, DataRow } from "@/lib/types"

type HostDetailDialogProps = {
  row: DataRow | null
  onOpenChange: (open: boolean) => void
  canPrevious: boolean
  canNext: boolean
  onPrevious: () => void
  onNext: () => void
  onChangesAcknowledged?: () => void
}

function serviceVariant(
  code: number | null
): "success" | "warning" | "destructive" | "muted" {
  if (code === null) {
    return "muted"
  }
  if (code >= 200 && code < 300) {
    return "success"
  }
  if (code >= 300 && code < 400) {
    return "warning"
  }
  if (code >= 400) {
    return "destructive"
  }
  return "muted"
}

function PortsByIp({ row }: { row: DataRow }) {
  const ports = row.ports ?? []
  if (ports.length === 0) {
    return (
      <p className="text-xs text-muted-foreground">
        {row.dns_checked_at
          ? "No open ports recorded for this host yet. Run a Ports job for its "
          + "IPs (authorized programs only) to scan them."
          : "Run DNS first, then a Ports job, to scan this host's IPs."}
      </p>
    )
  }

  const byIp = new Map<string, typeof ports>()
  for (const port of ports) {
    const group = byIp.get(port.ip) ?? []
    group.push(port)
    byIp.set(port.ip, group)
  }

  return (
    <div className="space-y-2">
      {[...byIp.entries()].map(([ip, group]) => (
        <div key={ip} className="border p-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-mono text-xs">{ip}</span>
            {group.some((port) => port.is_cdn) ? (
              <Badge variant="muted">CDN — web ports only</Badge>
            ) : null}
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {group.map((port) => (
              <Badge
                key={`${port.ip}:${port.port}:${port.protocol}`}
                variant="outline"
                title={`First seen ${formatDate(port.first_seen)} · last seen ${formatDate(port.last_seen)}`}
              >
                {port.port}/{port.protocol}
              </Badge>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}

function tlsExpiryDays(service: DataHttpService): number | null {
  if (!service.tls_not_after) {
    return null
  }
  const expires = new Date(service.tls_not_after)
  if (Number.isNaN(expires.getTime())) {
    return null
  }
  return Math.ceil((expires.getTime() - Date.now()) / 86_400_000)
}

function hasTls(service: DataHttpService): boolean {
  return Boolean(
    service.tls_subject_dn ||
      service.tls_fingerprint_sha256 ||
      service.tls_sans.length > 0
  )
}

function DetailRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-[0.625rem] tracking-wide text-muted-foreground uppercase">
        {label}
      </dt>
      <dd className="text-xs">{children}</dd>
    </div>
  )
}

function ServiceDetail({ service }: { service: DataHttpService }) {
  const headers = Object.entries(service.headers ?? {})
  const expiryDays = tlsExpiryDays(service)
  return (
    <details className="group border p-3">
      <summary className="flex cursor-pointer flex-wrap items-center gap-2 marker:content-none">
        <Badge variant={serviceVariant(service.status_code)}>
          {service.port} · {service.status_code ?? "—"}
        </Badge>
        <span className="text-xs">{service.title ?? service.scheme}</span>
        {service.is_new ? <Badge variant="success">New</Badge> : null}
        {service.changed ? <Badge variant="warning">Changed</Badge> : null}
        {service.stale ? <Badge variant="muted">Stale</Badge> : null}
        {service.wildcard ? <Badge variant="muted">Wildcard</Badge> : null}
        {service.redirects_to_sibling ? (
          <Badge variant="outline">Redirects to sibling</Badge>
        ) : null}
        {service.tls_self_signed ? (
          <Badge variant="warning">Self-signed cert</Badge>
        ) : null}
        {service.tls_mismatched ? (
          <Badge variant="destructive">Cert name mismatch</Badge>
        ) : null}
        {expiryDays !== null && expiryDays < 0 ? (
          <Badge variant="destructive">Cert expired</Badge>
        ) : expiryDays !== null && expiryDays < 14 ? (
          <Badge variant="destructive">Expires in {expiryDays}d</Badge>
        ) : expiryDays !== null && expiryDays < 30 ? (
          <Badge variant="warning">Expires in {expiryDays}d</Badge>
        ) : null}
      </summary>
      <div className="mt-3 space-y-3">
        <dl className="grid grid-cols-2 gap-3">
          <DetailRow label="URL">
            <span className="font-mono break-all">{service.url}</span>
          </DetailRow>
          <DetailRow label="Final URL">
            <span className="font-mono break-all">
              {service.final_url ?? "—"}
            </span>
          </DetailRow>
          <DetailRow label="Technologies">
            <TagList values={service.tech} />
          </DetailRow>
          <DetailRow label="Last checked">
            {formatDate(service.last_checked_at)}
          </DetailRow>
          <DetailRow label="Content length">
            {service.content_length ?? "—"}
          </DetailRow>
          <DetailRow label="Favicon">
            <span className="font-mono break-all">{service.favicon ?? "—"}</span>
          </DetailRow>
        </dl>
        {hasTls(service) ? (
          <div>
            <p className="mb-1 text-[0.625rem] tracking-wide text-muted-foreground uppercase">
              TLS certificate
            </p>
            <dl className="grid grid-cols-2 gap-3">
              <DetailRow label="Subject">
                <span className="break-all">{service.tls_subject_dn ?? "—"}</span>
              </DetailRow>
              <DetailRow label="Issuer">
                <span className="break-all">{service.tls_issuer_dn ?? "—"}</span>
              </DetailRow>
              <DetailRow label="SANs">
                <span className="font-mono break-all">
                  {service.tls_sans.length > 0
                    ? service.tls_sans.join(", ")
                    : "—"}
                </span>
              </DetailRow>
              <DetailRow label="Valid">
                {formatDate(service.tls_not_before)} →{" "}
                {formatDate(service.tls_not_after)}
                {expiryDays !== null
                  ? ` (${expiryDays < 0 ? "expired" : `expires in ${expiryDays}d`})`
                  : ""}
              </DetailRow>
              <DetailRow label="SHA-256 fingerprint">
                <span
                  className="font-mono break-all"
                  title={service.tls_fingerprint_sha256 ?? undefined}
                >
                  {service.tls_fingerprint_sha256 ?? "—"}
                </span>
              </DetailRow>
            </dl>
          </div>
        ) : null}
        {headers.length > 0 ? (
          <div>
            <p className="mb-1 text-[0.625rem] tracking-wide text-muted-foreground uppercase">
              Headers
            </p>
            <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-2">
              {headers.map(([name, value]) => (
                <div key={name} className="flex gap-2 text-[0.625rem]">
                  <dt className="shrink-0 font-mono text-muted-foreground">
                    {name}:
                  </dt>
                  <dd className="font-mono break-all">{value}</dd>
                </div>
              ))}
            </dl>
          </div>
        ) : null}
        {service.stale && service.status_code !== null ? (
          <p className="text-xs text-muted-foreground">
            Last check failed repeatedly; this service may be gone.
          </p>
        ) : null}
      </div>
    </details>
  )
}

export function HostDetailDialog({
  row,
  onOpenChange,
  canPrevious,
  canNext,
  onPrevious,
  onNext,
  onChangesAcknowledged,
}: HostDetailDialogProps) {
  const {
    items: changes,
    loading: changesLoading,
    error: changesError,
    reload: reloadChanges,
  } = useHostChanges(row?.program_id ?? null, row?.hostname ?? null)
  const [acknowledging, setAcknowledging] = useState(false)
  const [ackError, setAckError] = useState<string | null>(null)

  const unackedChanges = changes.filter((change) => change.acknowledged_at === null)

  async function acknowledgeShown() {
    if (!row || unackedChanges.length === 0) {
      return
    }
    setAcknowledging(true)
    setAckError(null)
    try {
      await apiFetch(`/programs/${row.program_id}/changes/acknowledge`, {
        method: "POST",
        body: JSON.stringify({ ids: unackedChanges.map((change) => change.id) }),
      })
      clearQueryCache(`/programs/${row.program_id}/changes`)
      await reloadChanges()
      onChangesAcknowledged?.()
    } catch (cause) {
      setAckError(errorMessage(cause))
    } finally {
      setAcknowledging(false)
    }
  }

  useEffect(() => {
    if (!row) {
      return
    }
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return
      }
      if (event.metaKey || event.ctrlKey || event.altKey) {
        return
      }
      if (event.key === "ArrowDown" || event.key === "j") {
        if (canNext) {
          event.preventDefault()
          onNext()
        }
      } else if (event.key === "ArrowUp" || event.key === "k") {
        if (canPrevious) {
          event.preventDefault()
          onPrevious()
        }
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [row, canNext, canPrevious, onNext, onPrevious])

  return (
    <Dialog open={row !== null} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90vh] flex-col sm:max-w-3xl">
        {row ? (
          <>
            <DialogHeader className="shrink-0 flex-row items-start justify-between gap-3 border-b pb-3">
              <div className="min-w-0">
                <DialogTitle className="font-mono break-all">
                  {row.hostname}
                </DialogTitle>
                <DialogDescription>
                  {row.program_name}
                  {row.is_new ? " · new in the latest scan" : ""}
                </DialogDescription>
              </div>
              <div className="flex shrink-0 gap-1">
                <Button
                  variant="outline"
                  size="icon-sm"
                  disabled={!canPrevious}
                  onClick={onPrevious}
                  title="Previous host (K / ↑)"
                  aria-label="Previous host"
                >
                  <ChevronUpIcon />
                </Button>
                <Button
                  variant="outline"
                  size="icon-sm"
                  disabled={!canNext}
                  onClick={onNext}
                  title="Next host (J / ↓)"
                  aria-label="Next host"
                >
                  <ChevronDownIcon />
                </Button>
              </div>
            </DialogHeader>

            <div className="min-h-0 overflow-y-auto">
              <div className="grid gap-6 md:grid-cols-[260px_minmax(0,1fr)]">
                <div className="space-y-6">
                  <section className="space-y-3">
                    <h3 className="text-xs font-medium">Status</h3>
                    <HostStatus row={row} />
                    <dl className="grid grid-cols-2 gap-3">
                      <DetailRow label="First seen">
                        {formatDate(row.first_seen)}
                      </DetailRow>
                      <DetailRow label="Last seen">
                        {formatDate(row.last_seen)}
                      </DetailRow>
                    </dl>
                  </section>

                  <section className="space-y-3">
                    <h3 className="text-xs font-medium">DNS</h3>
                    <dl className="grid grid-cols-2 gap-3">
                      <DetailRow label="Addresses">
                        <span className="font-mono break-all">
                          {row.ips.length > 0 ? row.ips.join(", ") : "—"}
                        </span>
                      </DetailRow>
                      <DetailRow label="CNAME">
                        <span className="font-mono break-all">
                          {row.cname ?? "—"}
                        </span>
                      </DetailRow>
                      <DetailRow label="Last DNS check">
                        {row.dns_checked_at
                          ? formatDate(row.dns_checked_at)
                          : "Not checked yet"}
                      </DetailRow>
                      <DetailRow label="Last resolved">
                        {formatDate(row.last_resolved_at)}
                      </DetailRow>
                    </dl>
                  </section>

                  <section className="space-y-3">
                    <h3 className="text-xs font-medium">Sources</h3>
                    <SourceBadges sources={row.sources} />
                  </section>

                  <section className="space-y-3">
                    <h3 className="text-xs font-medium">Recent changes</h3>
                    <ChangeTimeline
                      items={changes}
                      loading={changesLoading}
                      error={changesError}
                      unackedCount={unackedChanges.length}
                      onAcknowledge={() => void acknowledgeShown()}
                      acknowledging={acknowledging}
                    />
                    {ackError ? (
                      <p className="text-xs text-destructive">{ackError}</p>
                    ) : null}
                  </section>
                </div>

                <section className="space-y-3">
                  <h3 className="text-xs font-medium">
                    Services ({row.http.length})
                  </h3>
                  {row.http.length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      {row.dns_checked_at
                        ? "No web service has answered on this host yet."
                        : "Run DNS, then an HTTP job, to probe this host."}
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {row.http.map((service) => (
                        <ServiceDetail key={service.port} service={service} />
                      ))}
                    </div>
                  )}

                  <div className="space-y-3 pt-4">
                    <h3 className="text-xs font-medium">
                      Open ports ({(row.ports ?? []).length})
                    </h3>
                    <PortsByIp row={row} />
                  </div>
                </section>
              </div>

              <div className="pt-4">
                <Link
                  href={`/programs/${row.program_id}`}
                  className={buttonVariants({ variant: "outline", size: "sm" })}
                >
                  Open {row.program_name}
                </Link>
              </div>
            </div>
          </>
        ) : null}
      </DialogContent>
    </Dialog>
  )
}
