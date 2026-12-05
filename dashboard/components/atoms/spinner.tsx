import { Loader2Icon } from "lucide-react"

import { cn } from "cn"

function Spinner({ className }: { className?: string }) {
  return (
    <Loader2Icon
      data-slot="spinner"
      className={cn("size-4 animate-spin", className)}
      aria-hidden="true"
    />
  )
}

export { Spinner }
