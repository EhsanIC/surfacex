"use client"

import { useState } from "react"
import { SaveIcon } from "lucide-react"

import { Button } from "@/components/atoms/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/atoms/card"
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/atoms/field"
import { Select } from "@/components/atoms/select"
import { Separator } from "@/components/atoms/separator"
import { Spinner } from "@/components/atoms/spinner"
import { Textarea } from "@/components/atoms/textarea"
import { FormMessage } from "@/components/molecules/form-message"
import { TagList } from "@/components/molecules/tag-list"
import { apiFetch, errorMessage } from "@/lib/api"
import type { Program } from "@/lib/types"

type ProgramScopeFormProps = {
  programId: number
  scope: string[]
  enabledStages: string[]
  portsAuthorized: boolean
  portProfile: string
  tlsEnabled: boolean
  onUpdated: () => void | Promise<void>
}

function toText(scope: string[]): string {
  return scope.join("\n")
}

export function ProgramScopeForm({
  programId,
  scope,
  enabledStages,
  portsAuthorized,
  portProfile,
  tlsEnabled,
  onUpdated,
}: ProgramScopeFormProps) {
  const [value, setValue] = useState(() => toText(scope))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const [authorized, setAuthorized] = useState(portsAuthorized)
  const [profile, setProfile] = useState(portProfile)
  const [tlsOn, setTlsOn] = useState(tlsEnabled)
  const [savingPorts, setSavingPorts] = useState(false)
  const [portsError, setPortsError] = useState<string | null>(null)
  const [portsSuccess, setPortsSuccess] = useState<string | null>(null)

  const domains = value
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setSuccess(null)
    setSaving(true)

    try {
      const updated = await apiFetch<Program>(`/programs/${programId}/scope`, {
        method: "PUT",
        body: JSON.stringify({ domains }),
      })
      // Show the normalized list the API stored (lowercase, no "*.").
      setValue(toText(updated.scope))
      setSuccess("Scope updated.")
      await onUpdated()
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setSaving(false)
    }
  }

  async function handlePortsSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPortsError(null)
    setPortsSuccess(null)
    setSavingPorts(true)

    try {
      const updated = await apiFetch<Program>(
        `/programs/${programId}/settings`,
        {
          method: "PUT",
          body: JSON.stringify({
            ports_authorized: authorized,
            port_profile: profile,
            tls_enabled: tlsOn,
          }),
        }
      )
      setAuthorized(updated.ports_authorized)
      setProfile(updated.port_profile)
      setTlsOn(updated.tls_enabled)
      setPortsSuccess("Port settings updated.")
      await onUpdated()
    } catch (cause) {
      setPortsError(errorMessage(cause))
    } finally {
      setSavingPorts(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Scope</CardTitle>
        <CardDescription>
          The API only accepts results inside these domains. Removing one stops
          new results for it; hostnames already stored are kept.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <TagList values={scope} />
        <div className="space-y-1">
          <p className="text-xs font-medium text-muted-foreground">
            Enabled stages
          </p>
          <TagList values={enabledStages} />
        </div>
        <form onSubmit={handleSubmit}>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="program-scope">Domains</FieldLabel>
              <Textarea
                id="program-scope"
                value={value}
                onChange={(event) => setValue(event.target.value)}
                rows={Math.min(10, Math.max(4, scope.length + 1))}
                spellCheck={false}
                required
              />
              <FieldDescription>
                One domain per line. Wildcards and trailing dots are normalized
                by the API.
              </FieldDescription>
            </Field>
            <FormMessage message={error} />
            <FormMessage message={success} variant="success" />
            <Field>
              <Button type="submit" disabled={saving || domains.length === 0}>
                {saving ? <Spinner /> : <SaveIcon />}
                {saving ? "Saving…" : "Save scope"}
              </Button>
            </Field>
          </FieldGroup>
        </form>

        <Separator />

        <form onSubmit={handlePortsSubmit} className="space-y-4">
          <div className="space-y-1">
            <p className="text-xs font-medium">Ports stage</p>
            <p className="text-xs text-muted-foreground">
              Active scanning of resolved IPs. Authorizing also enables the
              Ports stage for this program; the worker must additionally run
              with PORTS_ENABLED=true.
            </p>
          </div>
          <FieldGroup>
            <Field>
              <label
                htmlFor="program-ports-authorized"
                className="flex items-center gap-2 text-xs font-medium"
              >
                <input
                  id="program-ports-authorized"
                  type="checkbox"
                  checked={authorized}
                  onChange={(event) => setAuthorized(event.target.checked)}
                  className="size-3.5 accent-primary"
                />
                Port scanning is authorized by this program
              </label>
              <FieldDescription>
                Only enable after confirming the program allows port
                scanning. Turning this off disables the Ports stage.
              </FieldDescription>
            </Field>
            <Field>
              <label
                htmlFor="program-tls-enabled"
                className="flex items-center gap-2 text-xs font-medium"
              >
                <input
                  id="program-tls-enabled"
                  type="checkbox"
                  checked={tlsOn}
                  onChange={(event) => setTlsOn(event.target.checked)}
                  className="size-3.5 accent-primary"
                />
                Grab TLS certificates during HTTP probes
              </label>
              <FieldDescription>
                Stores the leaf certificate (issuer, SANs, expiry) from the
                handshake httpx already makes. In-scope SANs become new
                hosts tagged with source “tls”.
              </FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="program-port-profile">
                Port profile
              </FieldLabel>
              <Select
                id="program-port-profile"
                value={profile}
                onChange={(event) => setProfile(event.target.value)}
                className="h-8"
              >
                <option value="top100">Top 100 most common ports</option>
                <option value="top1000">Top 1000 most common ports</option>
                <option value="full">Full range (all 65535 ports)</option>
              </Select>
              <FieldDescription>
                Changing the profile re-scans IPs at the next ports run.
              </FieldDescription>
            </Field>
            <FormMessage message={portsError} />
            <FormMessage message={portsSuccess} variant="success" />
            <Field>
              <Button type="submit" disabled={savingPorts}>
                {savingPorts ? <Spinner /> : <SaveIcon />}
                {savingPorts ? "Saving…" : "Save port settings"}
              </Button>
            </Field>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}
