import { ParticleField } from "@/components/organisms/particle-field"
import { LandingBuild } from "@/components/organisms/landing-build"
import { LandingDashboard } from "@/components/organisms/landing-dashboard"
import { LandingDesign } from "@/components/organisms/landing-design"
import { LandingHero } from "@/components/organisms/landing-hero"
import { LandingRoadmap } from "@/components/organisms/landing-roadmap"
import { LandingSafety } from "@/components/organisms/landing-safety"

// SurfaceX portfolio case study (design/SurfaceX Landing Page - SurfaceX
// portfolio page.html). Layering: fixed Three.js particle field (z-2)
// floats above the hero image layer and below all content (z-10).
export function LandingTemplate() {
  return (
    <div
      id="top"
      className="relative min-h-svh overflow-x-clip bg-[#030303] font-landing text-[#fafafa] antialiased selection:bg-[#FF5F1F]/30 selection:text-[#fafafa]"
    >
      <ParticleField />
      <LandingHero />
      <main className="relative z-10">
        <LandingDashboard />
        <LandingDesign />
        <LandingSafety />
        <LandingBuild />
        <LandingRoadmap />
      </main>
    </div>
  )
}
