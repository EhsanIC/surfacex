"use client"

import { PlayIcon } from "lucide-react"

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

const DEMO_DISABLED = "Disabled in the mockup demo"

type StartScanFormProps = {
  scope: string[]
}

export function StartScanForm({ scope }: StartScanFormProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Start subdomain discovery</CardTitle>
        <CardDescription>
          Queue subdomain discovery for one in-scope domain. DNS resolution is
          a separate job, queued from the Queue page.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={(event) => event.preventDefault()}>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="scan-domain">Domain</FieldLabel>
              <Select
                id="scan-domain"
                defaultValue={scope[0] ?? ""}
                disabled={scope.length === 0}
              >
                {scope.length === 0 ? (
                  <option value="">No scope domains</option>
                ) : (
                  scope.map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))
                )}
              </Select>
              <FieldDescription>
                The worker runs keyless passive sources by default.
              </FieldDescription>
            </Field>
            <Field>
              <p className="text-xs text-muted-foreground">
                This is a read-only mockup. Queueing discovery jobs is disabled.
              </p>
            </Field>
            <Field>
              <Button type="submit" disabled title={DEMO_DISABLED}>
                <PlayIcon />
                Queue discovery
              </Button>
            </Field>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}
