import {
  LandingCard,
  LandingSection,
} from "@/components/molecules/landing-section"
import { engineeringCards, stackChips } from "@/lib/landing-content"

export function LandingBuild() {
  return (
    <LandingSection id="build" title="Engineering decisions">
      <div className="mt-7 grid grid-cols-1 gap-5 md:grid-cols-3">
        {engineeringCards.map((card) => (
          <LandingCard key={card.title} title={card.title} text={card.text} />
        ))}
      </div>

      <div className="mt-12 grid grid-cols-1 items-start gap-10 md:grid-cols-2">
        <div>
          <h3 className="m-0 mb-4 text-[22px] font-medium text-[#fafafa]">
            Stack
          </h3>
          <ul className="m-0 flex list-none flex-wrap gap-2.5 p-0">
            {stackChips.map((chip) => (
              <li
                key={chip}
                className="border border-[#2a2a2a] px-3.5 py-2 text-sm text-[#d0d0d0]"
              >
                {chip}
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="m-0 mb-4 text-[22px] font-medium text-[#fafafa]">
            Search syntax
          </h3>
          <div className="overflow-x-auto border border-[#232323] bg-[rgba(10,10,10,0.8)] p-5 font-mono text-sm leading-[1.8] whitespace-nowrap text-[#d4d4d4]">
            tech:wordpress port:443
            <br />
            status:200 title:&quot;login page&quot;
            <br />
            <span className="text-[#FF5F1F]">new:7d</span> cdn:false
          </div>
        </div>
      </div>
    </LandingSection>
  )
}
