import { ParticleField } from "@/components/organisms/particle-field"
import { LandingAbout } from "@/components/organisms/landing-about"
import { LandingFooter } from "@/components/organisms/landing-footer"
import { LandingHero } from "@/components/organisms/landing-hero"
import { LandingHow } from "@/components/organisms/landing-how"
import { LandingReveal } from "@/components/organisms/landing-reveal"
import { LandingSafety } from "@/components/organisms/landing-safety"
import { LandingStats } from "@/components/organisms/landing-stats"

// SurfaceX portfolio landing, rebuilt from design/*.html. Layering: fixed
// Three.js particle field (z-2) floats above the hero image layer and
// below all content (z-10). The particle field is unchanged.
export function LandingTemplate() {
  return (
    <div
      id="top"
      className="relative min-h-svh scroll-smooth overflow-x-clip bg-[#030303] text-[#fafafa] antialiased selection:bg-[#FF5F1F]/30 selection:text-[#fafafa] motion-reduce:scroll-auto"
    >
      <ParticleField />
      <LandingReveal />
      <LandingHero />
      <main className="relative z-10">
        <LandingStats />
        <LandingAbout />
        <LandingSafety />
        <LandingHow />
      </main>
      <LandingFooter />
    </div>
  )
}
