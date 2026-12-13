"use client"

import { useState } from "react"
import { PlusIcon, RefreshCwIcon } from "lucide-react"

import { Button } from "@/components/atoms/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/atoms/dialog"
import { FormMessage } from "@/components/molecules/form-message"
import { PageHeader } from "@/components/molecules/page-header"
import { ProgramCreateForm } from "@/components/organisms/program-create-form"
import { ProgramsTable } from "@/components/organisms/programs-table"
import { usePrograms } from "@/hooks/use-programs"

export default function ProgramsPage() {
  const { programs, loading, error, reload } = usePrograms()
  const [createOpen, setCreateOpen] = useState(false)

  async function handleCreated() {
    await reload()
    setCreateOpen(false)
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Programs"
        description="Define scopes, queue scans, and review the subdomains the worker finds."
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void reload()}
              disabled={loading}
            >
              <RefreshCwIcon />
              Refresh
            </Button>
            <Button size="sm" onClick={() => setCreateOpen(true)}>
              <PlusIcon />
              New program
            </Button>
          </>
        }
      />

      <FormMessage message={error} />

      <div className="space-y-3">
        <p className="text-xs text-muted-foreground">
          {programs.length} program{programs.length === 1 ? "" : "s"}
        </p>
        <ProgramsTable programs={programs} loading={loading} />
      </div>

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>New program</DialogTitle>
            <DialogDescription>
              Domains define exactly what the worker is allowed to scan.
            </DialogDescription>
          </DialogHeader>
          <ProgramCreateForm onCreated={handleCreated} />
        </DialogContent>
      </Dialog>
    </div>
  )
}
