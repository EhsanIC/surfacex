// Content/config for the SurfaceX portfolio landing page (app/page.tsx).
// Copy matches design/SurfaceX Landing Page - Mobile.html (and the desktop
// portfolio page). Section copy lives in the landing organisms.

export const landingLinks = {
  github: "https://github.com/EhsanIC/surfacex",
} as const

// Landing navbar items mapped to the existing landing page sections
// (LandingAbout, LandingSafety, LandingHow).
export const landingNav = [
  { label: "Features", href: "#features" },
  { label: "Safety", href: "#safety" },
  { label: "How it works", href: "#how" },
] as const
