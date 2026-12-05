import { ShieldCheckIcon } from "lucide-react"

export function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-svh flex-col bg-muted/30">
      <div className="flex flex-1 items-center justify-center p-6 md:p-10">
        <div className="flex w-full max-w-sm flex-col gap-6">
          <div className="flex items-center justify-center gap-2 font-heading text-lg font-semibold">
            <span className="flex size-7 items-center justify-center bg-primary text-primary-foreground">
              <ShieldCheckIcon className="size-4" />
            </span>
            SurfaceX
          </div>
          {children}
          <p className="text-center text-xs text-muted-foreground">
            Subdomain discovery dashboard
          </p>
        </div>
      </div>
    </div>
  )
}
