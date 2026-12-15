import { LandingSection } from "@/components/molecules/landing-section"
import {
  roadmap,
  searchExamples,
  techStack,
} from "@/lib/landing-content"

// "Tech stack", "Search syntax" and "Roadmap", in that order.
export function LandingStack() {
  return (
    <>
      <LandingSection id="stack" title="Tech stack">
        <dl className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          {techStack.map((group) => (
            <div key={group.group}>
              <dt className="text-sm font-medium text-[#fafafa]">
                {group.group}
              </dt>
              <dd>
                <ul className="mt-3 space-y-1.5">
                  {group.items.map((item) => (
                    <li key={item} className="text-sm text-[#a3a3a3]">
                      {item}
                    </li>
                  ))}
                </ul>
              </dd>
            </div>
          ))}
        </dl>
      </LandingSection>

      <LandingSection
        id="search"
        title="Search syntax"
        description="The data page accepts Shodan-style terms, all combined. Bare words search hostnames and titles; quotes keep phrases together."
      >
        <div className="max-w-2xl border border-white/15 bg-black">
          <div className="flex items-center justify-between border-b border-white/10 px-4 py-2.5">
            <span className="font-mono text-xs text-[#a3a3a3]">GET /data?q=…</span>
            <span className="font-mono text-xs text-[#a3a3a3]">terms are ANDed</span>
          </div>
          <pre className="overflow-x-auto px-4 py-4 font-mono text-sm leading-loose text-[#fafafa]">
            {searchExamples.map((example) => (
              <div key={example}>
                <span className="text-[#FF5F1F]">$ </span>
                {example}
              </div>
            ))}
          </pre>
        </div>
        <p className="mt-4 max-w-2xl text-sm leading-relaxed text-[#a3a3a3]">
          Keys: <span className="font-mono text-[#fafafa]">tech:</span>,{" "}
          <span className="font-mono text-[#fafafa]">port:</span>,{" "}
          <span className="font-mono text-[#fafafa]">status:</span>,{" "}
          <span className="font-mono text-[#fafafa]">title:</span>,{" "}
          <span className="font-mono text-[#fafafa]">domain:</span>,{" "}
          <span className="font-mono text-[#fafafa]">new:</span>,{" "}
          <span className="font-mono text-[#fafafa]">cdn:</span>. The same
          syntax drives the counts, the services view and the CSV export.
        </p>
      </LandingSection>

      <LandingSection id="roadmap" title="Roadmap">
        <div className="grid gap-px border border-white/10 bg-white/10 md:grid-cols-2">
          <div className="bg-[#030303] p-6 md:p-8">
            <h3 className="text-base font-medium text-[#fafafa]">Shipped</h3>
            <ul className="mt-4 space-y-2.5">
              {roadmap.shipped.map((item) => (
                <li
                  key={item}
                  className="flex gap-3 text-sm leading-relaxed text-[#a3a3a3]"
                >
                  <span aria-hidden className="mt-2 size-1.5 shrink-0 bg-[#FF5F1F]" />
                  {item}
                </li>
              ))}
            </ul>
          </div>
          <div className="bg-[#030303] p-6 md:p-8">
            <h3 className="text-base font-medium text-[#fafafa]">Planned</h3>
            <ul className="mt-4 space-y-2.5">
              {roadmap.planned.map((item) => (
                <li
                  key={item}
                  className="flex gap-3 text-sm leading-relaxed text-[#a3a3a3]"
                >
                  <span
                    aria-hidden
                    className="mt-2 size-1.5 shrink-0 border border-white/30"
                  />
                  {item}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </LandingSection>
    </>
  )
}
