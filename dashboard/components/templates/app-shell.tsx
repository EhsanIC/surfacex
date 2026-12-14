"use client"

import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import { useCallback, useEffect, useState } from "react"
import {
  DatabaseIcon,
  Globe2Icon,
  ListChecksIcon,
  ListPlusIcon,
  LogOutIcon,
  ShieldCheckIcon,
} from "lucide-react"

import { Button } from "@/components/atoms/button"
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/atoms/breadcrumb"
import { Separator } from "@/components/atoms/separator"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
} from "@/components/atoms/sidebar"
import { Spinner } from "@/components/atoms/spinner"
import { ApiError, apiFetch, errorMessage } from "@/lib/api"
import { clearQueryCache } from "@/lib/query-cache"
import type { Me } from "@/lib/types"

// Build-time portfolio-demo flag (see proxy.ts). Paired with
// PUBLIC_DEMO_MODE=true on the API, there is no account to sign out of.
const PUBLIC_DEMO = process.env.NEXT_PUBLIC_PUBLIC_DEMO_MODE === "true"

const navigationGroups = [
  {
    label: "Programs",
    items: [
      { href: "/programs", label: "Programs", icon: Globe2Icon },
      { href: "/data", label: "Data", icon: DatabaseIcon },
    ],
  },
  {
    label: "Scans",
    items: [
      { href: "/queue", label: "Queue", icon: ListPlusIcon },
      { href: "/jobs", label: "Jobs", icon: ListChecksIcon },
    ],
  },
]

type SessionState =
  | { status: "loading" }
  | { status: "authenticated"; username: string }
  | { status: "redirecting" }
  | { status: "error"; message: string }

function pageTitle(pathname: string): string {
  if (pathname.startsWith("/programs/")) {
    return "Program results"
  }
  if (pathname.startsWith("/programs")) {
    return "Programs"
  }
  if (pathname.startsWith("/data")) {
    return "Data"
  }
  if (pathname.startsWith("/queue")) {
    return "Queue a scan"
  }
  if (pathname.startsWith("/jobs")) {
    return "Jobs"
  }
  return "SurfaceX"
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const router = useRouter()
  const [session, setSession] = useState<SessionState>({ status: "loading" })
  const [loggingOut, setLoggingOut] = useState(false)

  const checkSession = useCallback(async () => {
    setSession({ status: "loading" })

    try {
      const me = await apiFetch<Me>("/auth/me")
      setSession({ status: "authenticated", username: me.username })
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) {
        setSession({ status: "redirecting" })
        router.replace("/login")
        return
      }
      setSession({ status: "error", message: errorMessage(cause) })
    }
  }, [router])

  useEffect(() => {
    void checkSession()
  }, [checkSession])

  useEffect(() => {
    const handleUnauthorized = () => {
      router.replace("/login")
    }

    window.addEventListener("surfacex:unauthorized", handleUnauthorized)
    return () =>
      window.removeEventListener("surfacex:unauthorized", handleUnauthorized)
  }, [router])

  async function handleLogout() {
    setLoggingOut(true)
    try {
      await apiFetch<{ ok: boolean }>("/auth/logout", { method: "POST" })
    } catch {
      // Clearing the local view is still the right move if the API is down.
    } finally {
      clearQueryCache()
      router.replace("/login")
      router.refresh()
    }
  }

  if (session.status === "loading" || session.status === "redirecting") {
    return (
      <div className="flex min-h-svh items-center justify-center">
        <Spinner className="size-5 text-muted-foreground" />
      </div>
    )
  }

  if (session.status === "error") {
    return (
      <div className="flex min-h-svh flex-col items-center justify-center gap-4 p-6 text-center">
        <p className="text-sm font-medium">Cannot load the dashboard</p>
        <p className="max-w-sm text-xs text-muted-foreground">
          {session.message}
        </p>
        <Button onClick={() => void checkSession()}>Try again</Button>
      </div>
    )
  }

  return (
    <SidebarProvider>
      <Sidebar>
        <SidebarHeader>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton size="lg" render={<Link href="/programs" />}>
                <div className="flex aspect-square size-8 items-center justify-center bg-primary text-primary-foreground">
                  <ShieldCheckIcon className="size-4" />
                </div>
                <div className="flex flex-col gap-0.5 leading-none">
                  <span className="font-heading font-medium">SurfaceX</span>
                  <span className="text-xs text-muted-foreground">
                    Attack surface
                  </span>
                </div>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarHeader>
        <SidebarContent>
          {navigationGroups.map((group) => (
            <SidebarGroup key={group.label}>
              <SidebarGroupLabel>{group.label}</SidebarGroupLabel>
              <SidebarGroupContent>
                <SidebarMenu>
                  {group.items.map((item) => {
                    const Icon = item.icon
                    const active =
                      pathname === item.href ||
                      pathname.startsWith(`${item.href}/`)

                    return (
                      <SidebarMenuItem key={item.href}>
                        <SidebarMenuButton
                          isActive={active}
                          render={<Link href={item.href} />}
                        >
                          <Icon />
                          <span>{item.label}</span>
                        </SidebarMenuButton>
                      </SidebarMenuItem>
                    )
                  })}
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>
          ))}
        </SidebarContent>
        <SidebarFooter>
          <SidebarMenu>
            <SidebarMenuItem>
              {PUBLIC_DEMO ? (
                <div className="flex items-center gap-2 px-2 py-1 text-xs text-muted-foreground">
                  <span className="truncate">
                    Demo mode · sample data, no sign-in
                  </span>
                </div>
              ) : (
                <>
                  <div className="flex items-center gap-2 px-2 py-1 text-xs text-muted-foreground">
                    <span className="truncate">Signed in as {session.username}</span>
                  </div>
                  <SidebarMenuButton
                    onClick={() => void handleLogout()}
                    disabled={loggingOut}
                  >
                    <LogOutIcon />
                    <span>{loggingOut ? "Signing out…" : "Sign out"}</span>
                  </SidebarMenuButton>
                </>
              )}
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarFooter>
        <SidebarRail />
      </Sidebar>
      <SidebarInset>
        <header className="flex h-14 shrink-0 items-center gap-2 border-b">
          <div className="flex items-center gap-2 px-3">
            <SidebarTrigger />
            <Separator
              orientation="vertical"
              className="mr-2 data-vertical:h-4 data-vertical:self-auto"
            />
            <Breadcrumb>
              <BreadcrumbList>
                <BreadcrumbItem className="hidden md:block">
                  <BreadcrumbLink render={<Link href="/programs" />}>
                    SurfaceX
                  </BreadcrumbLink>
                </BreadcrumbItem>
                <BreadcrumbSeparator className="hidden md:block" />
                <BreadcrumbItem>
                  <BreadcrumbPage>{pageTitle(pathname)}</BreadcrumbPage>
                </BreadcrumbItem>
              </BreadcrumbList>
            </Breadcrumb>
          </div>
        </header>
        <div className="flex flex-1 flex-col gap-6 p-4 md:p-6">{children}</div>
      </SidebarInset>
    </SidebarProvider>
  )
}
