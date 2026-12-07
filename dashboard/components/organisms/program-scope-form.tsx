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
  onUpdated: () => void | Promise<void>
}

function toText(scope: string[]): string {
  return scope.join("\n")
}

export function ProgramScopeForm({
  programId,
  scope,
  enabledStages,
  onUpdated,
}: ProgramScopeFormProps) {
  const [value, setValue] = useState(() => toText(scope))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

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
      </CardContent>
    </Card>
  )
}
