import { LandingApproach } from "@/components/organisms/landing-approach"
import { LandingArchitecture } from "@/components/organisms/landing-architecture"
import { LandingDemo } from "@/components/organisms/landing-demo"
import { LandingFooter } from "@/components/organisms/landing-footer"
import { LandingHero } from "@/components/organisms/landing-hero"
import { LandingStack } from "@/components/organisms/landing-stack"

// Public portfolio case study for SurfaceX. Scoped to its own fonts and
// colors (set in app/page.tsx) so the dashboard panel is untouched:
// bg #030303, muted #a3a3a3, accent #FF5F1F, sharp corners, 1px borders.
export function LandingTemplate() {
  return (
    <div className="min-h-svh bg-[#030303] text-[#fafafa] antialiased [font-family:var(--font-sarpanch)] selection:bg-[#FF5F1F]/30 selection:text-[#fafafa]">
      <LandingHero />
      <main>
        <LandingDemo />
        <LandingApproach />
        <LandingArchitecture />
        <LandingStack />
      </main>
      <LandingFooter />
    </div>
  )
}
