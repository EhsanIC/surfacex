import { AppShell } from "@/components/templates/app-shell"

// The shell reads the current path (usePathname) at request time.
// Allow it to block instead of forcing every page into Suspense.
export const instant = false

export default function AppLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return <AppShell>{children}</AppShell>
}
