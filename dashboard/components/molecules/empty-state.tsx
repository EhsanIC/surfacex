import { InboxIcon } from "lucide-react"

import { cn } from "cn"

type EmptyStateProps = {
  title: string
  description?: string
  action?: React.ReactNode
  className?: string
}

export function EmptyState({
  title,
  description,
  action,
  className,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-3 border border-dashed px-6 py-12 text-center",
        className
      )}
    >
      <div className="flex size-9 items-center justify-center border bg-muted/40">
        <InboxIcon className="size-4 text-muted-foreground" />
      </div>
      <div className="space-y-1">
        <p className="text-xs font-medium">{title}</p>
        {description ? (
          <p className="max-w-sm text-xs text-muted-foreground">
            {description}
          </p>
        ) : null}
      </div>
      {action}
    </div>
  )
}
