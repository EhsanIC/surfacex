import { AppShell } from "@/components/templates/app-shell"

// The shell reads the current path (usePathname) and session at request time.
// Allow it to block instead of forcing every authenticated page into Suspense.
export const instant = false

export default function AuthenticatedLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return <AppShell>{children}</AppShell>
}
