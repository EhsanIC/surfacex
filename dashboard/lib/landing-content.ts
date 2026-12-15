// Content/config for the SurfaceX portfolio landing page (app/page.tsx).
// Copy matches design/SurfaceX Landing Page - SurfaceX portfolio page.html.
// Media slots: drop files at the paths below and set the matching src —
// the placeholder frames swap for next/image automatically.

export const landingLinks = {
  github: "https://github.com/EhsanIC/surfacex",
  linkedin: null as string | null,
  email: null as string | null,
} as const

export const landingMedia = {
  dashboard: null as string | null, // public/landing/dashboard.png (16:8)
  changes: null as string | null, // public/landing/changes.png (16:9)
  search: null as string | null, // public/landing/search.png (16:9)
} as const

export const safetyCards = [
  { title: "Scope checks", text: "Every result is checked against the program's scope." },
  { title: "Opt-in stages", text: "Active stages are off until a program enables them." },
  { title: "Low rates", text: "Slow requests, short timeouts, small port lists." },
  { title: "Double gate", text: "Port scans need program and worker authorization." },
  { title: "Audit log", text: "Who, what, which stages, and when." },
] as const

export const pipelineSteps = [
  { name: "Subdomains", touches: "Third-party sources only" },
  { name: "DNS", touches: "DNS servers only" },
  { name: "HTTP probing", touches: "Target, rate limited" },
  { name: "Ports", touches: "Target, opt-in" },
  { name: "Vulnerabilities", touches: "Target, opt-in, coming soon" },
] as const

export const engineeringCards = [
  {
    title: "Only NXDOMAIN means gone",
    text: "Timeouts never flip a host to unresolved, so a flaky resolver can't create false changes.",
  },
  {
    title: "Redirects stay on-host",
    text: "An off-host redirect is recorded but never requested, so a scan can't leave its scope.",
  },
  {
    title: "Three timestamps",
    text: "Seen, resolved and checked move independently, so each answer stays honest.",
  },
] as const

export const stackChips = [
  "Next.js",
  "TypeScript",
  "Tailwind",
  "shadcn/ui",
  "FastAPI",
  "PostgreSQL",
  "Python",
  "dnsx",
  "httpx",
  "naabu",
] as const
