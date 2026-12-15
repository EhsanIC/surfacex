// Single source of truth for the public landing page (app/page.tsx).
// Fill in the null links / media paths here — the page updates itself.

export const landingLinks = {
  github: "https://github.com/EhsanIC/surfacex",
  // TODO: add your LinkedIn URL, e.g. "https://www.linkedin.com/in/…"
  linkedin: null as string | null,
  // TODO: add your email, e.g. "you@example.com"
  email: null as string | null,
  demoAnchor: "#demo",
} as const

// Drop files at these paths in dashboard/public/landing/ and set the
// matching value — MediaSlot swaps the placeholder for the real asset.
export const landingMedia = {
  hero: "/landing/hero.jpg",
  dashboard: null as string | null, // e.g. "/landing/dashboard.png"
  changes: null as string | null, // e.g. "/landing/changes.png"
  search: null as string | null, // e.g. "/landing/search.png"
  demoVideo: null as string | null, // e.g. "/landing/demo.mp4" (30–60s)
} as const

export type PipelineStep = {
  name: string
  detail: string
  touches: string
}

export const pipelineSteps: PipelineStep[] = [
  {
    name: "Subdomains",
    detail:
      "Passive discovery from public sources — subdomain.center, Anubis, crt.sh, Cert Spotter, Wayback and more.",
    touches: "Third-party sources only",
  },
  {
    name: "DNS",
    detail: "Resolves A, AAAA and CNAME records with dnsx as a separate queued job.",
    touches: "DNS servers only",
  },
  {
    name: "HTTP probing",
    detail: "Status, title, technology and TLS certificate (-tls-grab) on ports 80 and 443 with httpx.",
    touches: "Target · rate limited",
  },
  {
    name: "Ports",
    detail: "naabu connect scan of unique resolved IPs, at a per-program profile: top-100, top-1000, or full.",
    touches: "Target · opt-in",
  },
  {
    name: "Vulnerabilities",
    detail: "Nuclei with safe templates, flagged for manual review. Not built yet.",
    touches: "Target · opt-in · coming soon",
  },
]

export const safetyItems = [
  {
    title: "Scope checks on every result",
    detail: "Nothing outside a program's defined scope is stored or scanned.",
  },
  {
    title: "Opt-in active stages",
    detail: "Passive stages run by default. HTTP, ports and vulnerability checks are turned on deliberately, per program.",
  },
  {
    title: "Low rate limits",
    detail: "Low request rates, short timeouts, and a minimal port list by default.",
  },
  {
    title: "Ports need double authorization",
    detail: "A program must authorize ports, and the worker must run with PORTS_ENABLED — either gate off blocks the scan.",
  },
  {
    title: "Full audit log",
    detail: "Every scan records who started it, on what target, with which stages, and when.",
  },
] as const

export const engineeringDecisions = [
  {
    title: "Only an explicit NXDOMAIN marks a host unresolved",
    detail:
      "Timeouts and inconclusive lookups keep the stored state. A failed DNS run never wipes known answers.",
  },
  {
    title: "Redirects stay on the same host",
    detail:
      "httpx follows redirects only within the host being probed, capped by a max-redirects setting. A scan cannot leave its scope through a redirect.",
  },
  {
    title: "Three timestamps, three meanings",
    detail:
      "last_seen moves only on rediscovery, last_resolved_at only on a DNS answer, and dns_checked_at whenever DNS was asked — including a negative answer.",
  },
  {
    title: "CDN IPs are limited to web ports",
    detail:
      "IPs behind a CDN or WAF only ever record 80 and 443, enforced by the scanner and checked again by the API.",
  },
] as const

export const techStack = [
  {
    group: "Dashboard",
    items: ["Next.js", "TypeScript", "Tailwind CSS", "shadcn/ui"],
  },
  {
    group: "API",
    items: ["FastAPI", "PostgreSQL"],
  },
  {
    group: "Worker",
    items: ["Python"],
  },
  {
    group: "Recon tools",
    items: ["dnsx", "httpx", "naabu", "Nuclei"],
  },
] as const

export const searchExamples = [
  "tech:wordpress port:443",
  "new:7d title:\"login page\"",
  "domain:example.com status:200",
  "cdn:false",
] as const

export const roadmap = {
  shipped: [
    "Chained scan: discovery → DNS → HTTP in one click",
    "Data page with domain → host → service layers",
    "Change tracking for hosts, ports, titles and tech",
    "Ports stage (naabu connect scan, top-100/1000/full profiles)",
    "TLS certificate info via httpx -tls-grab",
    "Search and filters across all data, with CSV export",
  ],
  planned: [
    "Vulnerability checks (Nuclei, opt-in)",
    "Screenshots and optional banner grabbing",
    "Telegram alerts on new hosts, ports and findings",
    "Scheduled scans",
    "Stage dependency graph and parallel stages",
  ],
} as const
