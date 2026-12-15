import {
  LandingCard,
  LandingSection,
} from "@/components/molecules/landing-section"
import { pipelineSteps, safetyCards } from "@/lib/landing-content"

export function LandingSafety() {
  return (
    <LandingSection title="Safe by design">
      <div className="mt-7 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {safetyCards.map((card) => (
          <LandingCard key={card.title} title={card.title} text={card.text} />
        ))}
      </div>

      <ol className="mt-12 grid list-none grid-cols-1 gap-px border border-[#232323] bg-[#232323] p-0 sm:grid-cols-2 lg:grid-cols-5">
        {pipelineSteps.map((step, index) => (
          <li
            key={step.name}
            className="bg-[rgba(10,10,10,0.8)] p-[22px]"
          >
            <span className="text-[#FF5F1F]">{index + 1}</span>
            <h3 className="m-0 my-1.5 text-lg font-medium text-[#fafafa]">
              {step.name}
            </h3>
            <p className="m-0 text-sm text-[#a3a3a3]">{step.touches}</p>
          </li>
        ))}
      </ol>
    </LandingSection>
  )
}
