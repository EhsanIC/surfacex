import type { Metadata } from "next"
import { Orbitron, Sarpanch } from "next/font/google"

import { LandingTemplate } from "@/components/templates/landing-template"
import { cn } from "@/lib/utils"

// Landing-only fonts, scoped to this route's wrapper (see LandingTemplate):
// Orbitron for the hero headline, Sarpanch for everything else. The
// dashboard keeps its Geist / Space Grotesk setup untouched.
const orbitron = Orbitron({
  subsets: ["latin"],
  variable: "--font-orbitron",
  weight: ["500", "600", "700"],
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
    "SurfaceX is a low-risk attack surface scanner for authorized security programs: subdomains, DNS, HTTP services, ports and change tracking, built to touch the target as little as possible.",
}

// Public landing page (portfolio case study). The dashboard panel under
// /programs, /data, /queue and /jobs is unaffected by this page.
export default function Home() {
  return (
    <div className={cn(orbitron.variable, sarpanch.variable)}>
      <LandingTemplate />
    </div>
  )
}
