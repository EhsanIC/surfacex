import {
  LandingContainer,
  landingCardClass,
} from "@/components/molecules/landing-section"
import { cn } from "cn"

const architectureBoxes = [
  { name: "Dashboard", detail: "Next.js", accent: false },
  { name: "API", detail: "FastAPI, Postgres", accent: true },
  { name: "Worker", detail: "Python, my machine", accent: false },
] as const

export function LandingDesign() {
  return (
    <section id="design" className="scroll-mt-10 pt-20">
      <LandingContainer>
        <div className="grid grid-cols-1 items-center gap-14 md:grid-cols-2 md:gap-14">
          <div>
            <h2 className="m-0 mb-3.5 text-[32px] leading-[1.15] font-medium text-[#fafafa] md:text-[38px]">
              Why I built it
            </h2>
            <p className="m-0 max-w-[560px] text-[17px] leading-[1.6] text-[#a3a3a3]">
              Most recon tooling is a pile of fast, noisy scripts. I wanted a
              small, controlled system that keeps results organized over time
              and respects the limits of each program.
            </p>
          </div>
          <div>
            <div className="flex flex-col gap-3.5 md:flex-row md:items-stretch">
              {architectureBoxes.map((box) => (
                <div
                  key={box.name}
                  className={cn(
                    landingCardClass,
                    "flex-1 text-center md:min-w-[130px]",
                    box.accent && "border-[#FF5F1F]"
                  )}
                >
                  <h3 className="m-0 mb-2 text-lg font-medium text-[#fafafa]">
                    {box.name}
                  </h3>
                  <p className="m-0 text-[15px] leading-[1.55] text-[#a3a3a3]">
                    {box.detail}
                  </p>
                </div>
              ))}
            </div>
            <p className="mt-4 mb-0 text-[15px] leading-[1.55] text-[#a3a3a3]">
              The worker only makes outbound HTTPS calls and never holds
              database credentials.
            </p>
          </div>
        </div>
      </LandingContainer>
    </section>
  )
}
