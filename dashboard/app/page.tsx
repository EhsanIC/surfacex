import type { Metadata } from "next"
import { Orbitron } from "next/font/google"

import { LandingTemplate } from "@/components/templates/landing-template"
import { cn } from "@/lib/utils"

// Landing-only font (see --font-display in globals.css): Orbitron for the
// hero headline and footer wordmark. Body text keeps the default Geist
// sans from the root layout, matching design/*.html.
const orbitron = Orbitron({
  subsets: ["latin"],
  variable: "--font-orbitron",
  weight: ["500", "600"],
})

export const metadata: Metadata = {
  title: {
    absolute: "SurfaceX — Passive recon and info gathering",
  },
  description:
    "SurfaceX finds subdomains, resolves DNS, probes live HTTP services and shows what changed since the last scan. Every result is checked against the program’s scope.",
}

export default function Home() {
  return (
    <div className={cn(orbitron.variable)}>
      <LandingTemplate />
    </div>
  )
}
