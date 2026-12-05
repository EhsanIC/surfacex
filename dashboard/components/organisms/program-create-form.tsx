"use client"

import { useState } from "react"
import { PlusIcon } from "lucide-react"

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
import { Input } from "@/components/atoms/input"
import { Spinner } from "@/components/atoms/spinner"
import { Textarea } from "@/components/atoms/textarea"
import { FormMessage } from "@/components/molecules/form-message"
import { apiFetch, errorMessage } from "@/lib/api"
import type { Program } from "@/lib/types"

type ProgramCreateFormProps = {
  onCreated: () => void | Promise<void>
}

type Message = {
  text: string
  variant: "destructive" | "success"
}

export function ProgramCreateForm({ onCreated }: ProgramCreateFormProps) {
  const [name, setName] = useState("")
  const [scope, setScope] = useState("")
  const [submitting, setSubmitting] = useState(false)
  const [message, setMessage] = useState<Message | null>(null)

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage(null)

    const domains = scope
      .split(/\r?\n/)
      .map((value) => value.trim())
      .filter(Boolean)

    if (domains.length === 0) {
      setMessage({
        text: "Add at least one in-scope domain.",
        variant: "destructive",
      })
      return
    }

    setSubmitting(true)
    try {
      await apiFetch<Program>("/programs", {
        method: "POST",
        body: JSON.stringify({ name, scope: domains }),
      })
      setName("")
      setScope("")
      setMessage({ text: "Program added.", variant: "success" })
      await onCreated()
    } catch (cause) {
      setMessage({ text: errorMessage(cause), variant: "destructive" })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>New program</CardTitle>
        <CardDescription>
          Domains define exactly what the worker is allowed to scan.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit}>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="program-name">Name</FieldLabel>
              <Input
                id="program-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="Acme bug bounty"
                required
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="program-scope">Scope</FieldLabel>
              <Textarea
                id="program-scope"
                value={scope}
                onChange={(event) => setScope(event.target.value)}
                placeholder={"example.com\nexample.org"}
                required
              />
              <FieldDescription>
                One domain per line. Wildcards are normalized by the API.
              </FieldDescription>
            </Field>
            <FormMessage
              message={message?.text ?? null}
              variant={message?.variant}
            />
            <Field>
              <Button type="submit" disabled={submitting}>
                {submitting ? <Spinner /> : <PlusIcon />}
                {submitting ? "Creating…" : "Create program"}
              </Button>
            </Field>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}
