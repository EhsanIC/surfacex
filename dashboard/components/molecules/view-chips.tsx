"use client"

import { Button } from "@/components/atoms/button"
import type { DataCounts, DataView } from "@/lib/types"

const VIEWS: Array<{ value: DataView; label: string }> = [
  { value: "live", label: "Live web" },
  { value: "pending", label: "Pending" },
  { value: "all", label: "All hosts" },
]

type ViewChipsProps = {
  value: DataView
  onChange: (view: DataView) => void
  counts?: DataCounts | null
}

export function ViewChips({ value, onChange, counts }: ViewChipsProps) {
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Host view">
      {VIEWS.map((view) => {
        const count = counts ? counts[view.value] : null
        return (
          <Button
            key={view.value}
            size="sm"
            variant={value === view.value ? "default" : "outline"}
            aria-pressed={value === view.value}
            onClick={() => onChange(view.value)}
          >
            {view.label}
            {count !== null ? (
              <span className="text-[0.625rem] opacity-70">{count}</span>
            ) : null}
          </Button>
        )
      })}
    </div>
  )
}
