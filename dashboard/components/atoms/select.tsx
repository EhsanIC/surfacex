import { ChevronDownIcon } from "lucide-react"

import { cn } from "cn"

function Select({ className, ...props }: React.ComponentProps<"select">) {
  return (
    <div className="relative">
      <select
        data-slot="select"
        className={cn(
          "peer h-9 w-full cursor-pointer appearance-none rounded-none border border-input bg-background px-3 py-1 pr-8 text-xs shadow-xs transition-[color,box-shadow,border-color] outline-none hover:border-foreground/25 focus-visible:border-ring focus-visible:ring-1 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-input/30 dark:hover:border-foreground/30",
          className
        )}
        {...props}
      />
      <ChevronDownIcon className="pointer-events-none absolute top-1/2 right-2.5 size-3.5 -translate-y-1/2 text-muted-foreground transition-colors peer-focus-visible:text-foreground" />
    </div>
  )
}

export { Select }
