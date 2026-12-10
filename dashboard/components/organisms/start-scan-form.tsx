"use client"

import { useState } from "react"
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
import { Spinner } from "@/components/atoms/spinner"
import { FormMessage } from "@/components/molecules/form-message"
import { ApiError, apiFetch, errorMessage } from "@/lib/api"
import type { Job } from "@/lib/types"

type StartScanFormProps = {
  programId: number
  scope: string[]
  onStarted: () => void | Promise<void>
}

export function StartScanForm({
  programId,
  scope,
  onStarted,
}: StartScanFormProps) {
  const [domain, setDomain] = useState(scope[0] ?? "")
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  // If the selected domain is removed from the scope, fall back to the first
  // remaining one instead of submitting an out-of-scope value.
  const selected = scope.includes(domain) ? domain : (scope[0] ?? "")

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setSuccess(null)
    setSubmitting(true)

    try {
      await apiFetch<Job>("/jobs", {
        method: "POST",
        body: JSON.stringify({
          program_id: programId,
          domain: selected || undefined,
        }),
      })
      setSuccess("Discovery job queued. The worker will pick it up from the queue.")
      await onStarted()
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) {
        setError(
          "A scan for this domain is already pending or running. Wait for it to finish."
        )
      } else {
        setError(errorMessage(cause))
      }
    } finally {
      setSubmitting(false)
    }
  }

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
        <form onSubmit={handleSubmit}>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="scan-domain">Domain</FieldLabel>
              <Select
                id="scan-domain"
                value={selected}
                onChange={(event) => setDomain(event.target.value)}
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
            <FormMessage message={error} />
            <FormMessage message={success} variant="success" />
            <Field>
              <Button
                type="submit"
                disabled={submitting || scope.length === 0}
              >
                {submitting ? <Spinner /> : <PlayIcon />}
                {submitting ? "Queueing…" : "Queue discovery"}
              </Button>
            </Field>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}
