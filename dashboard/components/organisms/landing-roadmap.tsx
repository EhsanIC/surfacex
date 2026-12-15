import {
  LandingCard,
  LandingContainer,
  LandingSection,
} from "@/components/molecules/landing-section"
import { landingLinks } from "@/lib/landing-content"

const footerLinkClass =
  "inline-flex min-h-11 items-center text-[#a3a3a3] transition-colors hover:text-[#fafafa] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FF5F1F]"

export function LandingRoadmap() {
  return (
    <>
      <LandingSection id="roadmap" title="Roadmap">
        <div className="mt-7 grid grid-cols-1 gap-5 md:grid-cols-2">
          <LandingCard
            title="Shipped"
            titleClassName="text-[#FF5F1F]"
            text="Passive discovery, DNS, HTTP probing, TLS tracking, port scanning, change tracking, search and CSV export."
          />
          <LandingCard
            title="Next"
            text="Opt-in vulnerability checks, DNS brute force with wildcard filtering, Telegram alerts, scheduled scans."
          />
        </div>
      </LandingSection>

      <LandingContainer className="pt-20 pb-12">
        <footer className="flex flex-wrap items-center justify-between gap-x-5 gap-y-2 border-t border-[#232323] pt-7 text-sm text-[#a3a3a3]">
          <span className="flex flex-wrap items-center gap-x-2">
            <a
              href={landingLinks.github}
              target="_blank"
              rel="noreferrer"
              className={footerLinkClass}
            >
              GitHub
            </a>
            <span aria-hidden>·</span>
            {landingLinks.linkedin ? (
              <a
                href={landingLinks.linkedin}
                target="_blank"
                rel="noreferrer"
                className={footerLinkClass}
              >
                LinkedIn
              </a>
            ) : (
              <span className="inline-flex min-h-11 items-center">LinkedIn</span>
            )}
            <span aria-hidden>·</span>
            {landingLinks.email ? (
              <a href={`mailto:${landingLinks.email}`} className={footerLinkClass}>
                Email
              </a>
            ) : (
              <span className="inline-flex min-h-11 items-center">Email</span>
            )}
          </span>
          <span>For security testing you are authorized to perform.</span>
        </footer>
      </LandingContainer>
    </>
  )
}
