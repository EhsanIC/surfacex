"use client"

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
import { Textarea } from "@/components/atoms/textarea"
import { TagList } from "@/components/molecules/tag-list"

const DEMO_DISABLED = "Disabled in the mockup demo"

type ProgramScopeFormProps = {
  scope: string[]
  enabledStages: string[]
  portsAuthorized: boolean
  portProfile: string
  tlsEnabled: boolean
}

function toText(scope: string[]): string {
  return scope.join("\n")
}

export function ProgramScopeForm({
  scope,
  enabledStages,
  portsAuthorized,
  portProfile,
  tlsEnabled,
}: ProgramScopeFormProps) {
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
        <form onSubmit={(event) => event.preventDefault()}>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="program-scope">Domains</FieldLabel>
              <Textarea
                id="program-scope"
                defaultValue={toText(scope)}
                rows={Math.min(10, Math.max(4, scope.length + 1))}
                spellCheck={false}
                disabled
              />
              <FieldDescription>
                One domain per line. Wildcards and trailing dots are normalized
                by the API.
              </FieldDescription>
            </Field>
            <Field>
              <p className="text-xs text-muted-foreground">
                This is a read-only mockup. Saving scope changes is disabled.
              </p>
            </Field>
            <Field>
              <Button type="submit" disabled title={DEMO_DISABLED}>
                <SaveIcon />
                Save scope
              </Button>
            </Field>
          </FieldGroup>
        </form>

        <Separator />

        <form onSubmit={(event) => event.preventDefault()} className="space-y-4">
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
                  defaultChecked={portsAuthorized}
                  disabled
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
                  defaultChecked={tlsEnabled}
                  disabled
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
                defaultValue={portProfile}
                className="h-8"
                disabled
              >
                <option value="top100">Top 100 most common ports</option>
                <option value="top1000">Top 1000 most common ports</option>
                <option value="full">Full range (all 65535 ports)</option>
              </Select>
              <FieldDescription>
                Changing the profile re-scans IPs at the next ports run.
              </FieldDescription>
            </Field>
            <Field>
              <p className="text-xs text-muted-foreground">
                This is a read-only mockup. Saving port settings is disabled.
              </p>
            </Field>
            <Field>
              <Button type="submit" disabled title={DEMO_DISABLED}>
                <SaveIcon />
                Save port settings
              </Button>
            </Field>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}
