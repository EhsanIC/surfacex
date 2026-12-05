"use client"

import { RefreshCwIcon } from "lucide-react"

import { Button } from "@/components/atoms/button"
import { FormMessage } from "@/components/molecules/form-message"
import { PageHeader } from "@/components/molecules/page-header"
import { ProgramCreateForm } from "@/components/organisms/program-create-form"
import { ProgramsTable } from "@/components/organisms/programs-table"
import { usePrograms } from "@/hooks/use-programs"

export default function ProgramsPage() {
  const { programs, loading, error, reload } = usePrograms()

  return (
    <div className="space-y-6">
      <PageHeader
        title="Programs"
        description="Define scopes, queue scans, and review the subdomains the worker finds."
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => void reload()}
            disabled={loading}
          >
            <RefreshCwIcon />
            Refresh
          </Button>
        }
      />

      <FormMessage message={error} />

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-3">
          <p className="text-xs text-muted-foreground">
            {programs.length} program{programs.length === 1 ? "" : "s"}
          </p>
          <ProgramsTable programs={programs} loading={loading} />
        </div>
        <ProgramCreateForm onCreated={reload} />
      </div>
    </div>
  )
}
