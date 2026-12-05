import { ChevronLeftIcon, ChevronRightIcon } from "lucide-react"

import { Button } from "@/components/atoms/button"

type PaginationProps = {
  offset: number
  limit: number
  count: number
  onPrevious: () => void
  onNext: () => void
}

export function Pagination({
  offset,
  limit,
  count,
  onPrevious,
  onNext,
}: PaginationProps) {
  const from = count === 0 ? 0 : offset + 1
  const to = offset + count

  return (
    <div className="flex flex-col gap-2 border-t pt-3 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
      <span>
        Showing {from}–{to}
      </span>
      <div className="flex items-center gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={onPrevious}
          disabled={offset === 0}
        >
          <ChevronLeftIcon data-icon="inline-start" />
          Previous
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={onNext}
          disabled={count < limit}
        >
          Next
          <ChevronRightIcon data-icon="inline-end" />
        </Button>
      </div>
    </div>
  )
}
