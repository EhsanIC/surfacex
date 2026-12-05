"use client"

import { useRouter } from "next/navigation"
import { useState } from "react"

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
import { FormMessage } from "@/components/molecules/form-message"
import { ApiError, apiFetch } from "@/lib/api"

export function LoginForm() {
  const router = useRouter()
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setSubmitting(true)

    try {
      await apiFetch<{ ok: boolean }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      })
      router.replace("/programs")
      router.refresh()
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) {
        setError("Invalid username or password.")
      } else if (cause instanceof ApiError && cause.status === 429) {
        setError("Too many attempts. Wait a minute and try again.")
      } else if (cause instanceof ApiError) {
        setError(cause.message)
      } else {
        setError("Login failed. Check that the API is running.")
      }
      setSubmitting(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Sign in</CardTitle>
        <CardDescription>
          Use the admin account configured on the API.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit}>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="username">Username</FieldLabel>
              <Input
                id="username"
                name="username"
                autoComplete="username"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                required
                autoFocus
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="password">Password</FieldLabel>
              <Input
                id="password"
                name="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
              />
            </Field>
            <FormMessage message={error} />
            <Field>
              <Button type="submit" disabled={submitting}>
                {submitting ? <Spinner /> : null}
                {submitting ? "Signing in…" : "Sign in"}
              </Button>
              <FieldDescription className="text-center">
                Single-admin MVP. The worker uses a separate token.
              </FieldDescription>
            </Field>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}
