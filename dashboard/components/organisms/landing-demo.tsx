import { LandingSection } from "@/components/molecules/landing-section"
import { MediaSlot } from "@/components/molecules/media-slot"
import { landingMedia } from "@/lib/landing-content"

export function LandingDemo() {
  return (
    <LandingSection id="demo" title="Demo">
      <div className="grid gap-6 lg:grid-cols-2">
        <MediaSlot
          caption="Dashboard — programs, jobs and results in one place."
          src={landingMedia.dashboard}
          aspectClassName="aspect-[16/10]"
        />
        <MediaSlot
          kind="video"
          caption="30–60 second walkthrough: queue a scan, watch it run in stages, see what changed."
          src={landingMedia.demoVideo}
          aspectClassName="aspect-[16/10]"
        />
      </div>
      <div className="mt-6 grid gap-6 md:grid-cols-2">
        <MediaSlot
          caption="Change tracking — what is new since the last scan, not just a list of everything."
          src={landingMedia.changes}
          aspectClassName="aspect-[16/9]"
        />
        <MediaSlot
          caption="Search — Shodan-style terms across hosts and services, e.g. tech:wordpress port:443."
          src={landingMedia.search}
          aspectClassName="aspect-[16/9]"
        />
      </div>
    </LandingSection>
  )
}
