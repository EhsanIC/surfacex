import { LandingSection } from "@/components/molecules/landing-section"
import {
  engineeringDecisions,
  safetyItems,
} from "@/lib/landing-content"

// "The idea", "Safety by design" and "Engineering decisions" — the
// thinking behind the tool, in that order.
export function LandingApproach() {
  return (
    <>
      <LandingSection id="idea" title="The idea">
        <p className="max-w-2xl text-base leading-relaxed text-[#a3a3a3] md:text-lg">
          Most recon tools are fast, noisy scripts that leave you with a pile
          of output and no history. I wanted a small, controlled system that
          keeps results organized over time: scans stay inside a defined
          scope, run slowly, and show you what changed since the last run.
        </p>
      </LandingSection>

      <LandingSection id="safety" title="Safety by design">
        <ul className="grid gap-px border border-white/10 bg-white/10 sm:grid-cols-2 lg:grid-cols-3">
          {safetyItems.map((item) => (
            <li key={item.title} className="bg-[#030303] p-6">
              <h3 className="text-base font-medium text-[#fafafa]">
                {item.title}
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-[#a3a3a3]">
                {item.detail}
              </p>
            </li>
          ))}
        </ul>
      </LandingSection>

      <LandingSection
        id="decisions"
        title="Engineering decisions"
        description="Small rules that keep the data trustworthy. Each one exists because the obvious shortcut produces wrong answers."
      >
        <dl className="divide-y divide-white/10 border-y border-white/10">
          {engineeringDecisions.map((decision) => (
            <div
              key={decision.title}
              className="grid gap-2 py-6 md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] md:gap-10"
            >
              <dt className="text-base font-medium text-[#fafafa]">
                {decision.title}
              </dt>
              <dd className="text-sm leading-relaxed text-[#a3a3a3] md:text-base">
                {decision.detail}
              </dd>
            </div>
          ))}
        </dl>
      </LandingSection>
    </>
  )
}
