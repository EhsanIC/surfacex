import { MediaSlot } from "@/components/molecules/media-slot"
import { LandingSection } from "@/components/molecules/landing-section"
import { landingMedia } from "@/lib/landing-content"

export function LandingDashboard() {
  return (
    <LandingSection
      id="demo"
      title="The dashboard"
      lead="Programs, queued jobs and results in one place, with new changes surfaced first."
    >
      <div className="mt-9">
        <MediaSlot
          label="Dashboard screenshot or demo video"
          src={landingMedia.dashboard}
          aspectClassName="aspect-[16/8]"
        />
      </div>
      <div className="mt-5 grid grid-cols-1 gap-5 md:grid-cols-2">
        <MediaSlot
          label="Change tracking"
          src={landingMedia.changes}
          aspectClassName="aspect-[16/9]"
        />
        <MediaSlot
          label="Search"
          src={landingMedia.search}
          aspectClassName="aspect-[16/9]"
        />
      </div>
    </LandingSection>
  )
}
