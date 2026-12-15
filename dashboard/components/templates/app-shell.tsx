"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import {
  DatabaseIcon,
  Globe2Icon,
  ListChecksIcon,
  ListPlusIcon,
  ShieldCheckIcon,
} from "lucide-react"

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
import { cachedApiFetch } from "@/lib/query-cache"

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

// Warm the list endpoints when a nav item is hovered/focused so switching
// pages paints data immediately instead of waiting on a fresh round trip.
const NAV_PREFETCH: Record<string, string[]> = {
  "/programs": ["/programs"],
  "/data": ["/programs", "/data/counts?"],
  "/queue": ["/programs", "/jobs?limit=100"],
  "/jobs": ["/jobs?limit=100", "/programs"],
}

function prefetchNav(href: string) {
  for (const path of NAV_PREFETCH[href] ?? []) {
    void cachedApiFetch(path).catch(() => {})
  }
}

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
                          onMouseEnter={() => prefetchNav(item.href)}
                          onFocus={() => prefetchNav(item.href)}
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
              <div className="flex items-center gap-2 px-2 py-1 text-xs text-muted-foreground">
                <span className="truncate">
                  Public panel · sample data
                </span>
              </div>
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
        <div className="flex min-w-0 flex-1 flex-col gap-6 p-3 sm:p-4 md:p-6">
          {children}
        </div>
      </SidebarInset>
    </SidebarProvider>
  )
}
