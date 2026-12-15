import type { Metadata } from "next"
import { Orbitron, Sarpanch } from "next/font/google"

import { LandingTemplate } from "@/components/templates/landing-template"
import { cn } from "@/lib/utils"

// Landing-only fonts (see --font-display / --font-landing in globals.css):
// Orbitron for the hero headline, Sarpanch for everything else. Scoped to
// this route's wrapper so the dashboard keeps Geist / Space Grotesk.
const orbitron = Orbitron({
  subsets: ["latin"],
  variable: "--font-orbitron",
  weight: ["500", "600"],
})

const sarpanch = Sarpanch({
  subsets: ["latin"],
  variable: "--font-sarpanch",
  weight: ["400", "500", "600"],
})

export const metadata: Metadata = {
  title: {
    absolute: "SurfaceX — See your whole surface",
  },
  description:
    "An attack surface scanner I built for authorized security programs. It maps subdomains, DNS, web services and ports, then shows what changed since the last scan.",
}

export default function Home() {
  return (
    <div className={cn(orbitron.variable, sarpanch.variable)}>
      <LandingTemplate />
    </div>
  )
}
