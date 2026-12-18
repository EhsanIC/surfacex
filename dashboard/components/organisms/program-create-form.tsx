"use client"

import { PlusIcon } from "lucide-react"

import { Button } from "@/components/atoms/button"
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/atoms/field"
import { Input } from "@/components/atoms/input"
import { Textarea } from "@/components/atoms/textarea"

const DEMO_DISABLED = "Disabled in the mockup demo"

export function ProgramCreateForm() {
  return (
    <form onSubmit={(event) => event.preventDefault()}>
      <FieldGroup>
        <Field>
          <FieldLabel htmlFor="program-name">Name</FieldLabel>
          <Input
            id="program-name"
            placeholder="Acme bug bounty"
            disabled
          />
        </Field>
        <Field>
          <FieldLabel htmlFor="program-scope">Scope</FieldLabel>
          <Textarea
            id="program-scope"
            placeholder={"example.com\nexample.org"}
            disabled
          />
          <FieldDescription>
            One domain per line. Wildcards are normalized by the API.
          </FieldDescription>
        </Field>
        <Field>
          <p className="text-xs text-muted-foreground">
            This is a read-only mockup. Creating programs is disabled.
          </p>
        </Field>
        <Field>
          <Button type="submit" disabled title={DEMO_DISABLED}>
            <PlusIcon />
            Create program
          </Button>
        </Field>
      </FieldGroup>
    </form>
  )
}
