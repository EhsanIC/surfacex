import { Badge } from "@/components/atoms/badge"
import type { JobStatus } from "@/lib/types"

const statusConfig: Record<
  JobStatus,
  {
    label: string
    variant: React.ComponentProps<typeof Badge>["variant"]
  }
> = {
  pending: { label: "Pending", variant: "muted" },
  running: { label: "Running", variant: "warning" },
  done: { label: "Done", variant: "success" },
  failed: { label: "Failed", variant: "destructive" },
}

export function StatusBadge({ status }: { status: JobStatus }) {
  const config = statusConfig[status] ?? {
    label: status,
    variant: "outline" as const,
  }

  return <Badge variant={config.variant}>{config.label}</Badge>
}
