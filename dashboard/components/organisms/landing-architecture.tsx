import { ArrowDownIcon, ArrowRightIcon } from "lucide-react"

import { LandingSection } from "@/components/molecules/landing-section"
import { pipelineSteps } from "@/lib/landing-content"
import { cn } from "cn"

function DiagramBox({
  name,
  detail,
  accent = false,
  className,
}: {
  name: string
  detail: string
  accent?: boolean
  className?: string
}) {
  return (
    <div
      className={cn(
        "border bg-[#030303] px-5 py-4",
        accent ? "border-[#FF5F1F]" : "border-white/20",
        className
      )}
    >
      <p className="text-base font-medium text-[#fafafa]">{name}</p>
      <p className="mt-1 text-sm text-[#a3a3a3]">{detail}</p>
    </div>
  )
}

function HorizontalArrow() {
  return (
    <ArrowRightIcon
      aria-hidden
      className="hidden size-5 shrink-0 text-[#a3a3a3] md:block"
    />
  )
}

function VerticalArrow({ className }: { className?: string }) {
  return (
    <ArrowDownIcon
      aria-hidden
      className={cn("size-5 shrink-0 text-[#a3a3a3] md:hidden", className)}
    />
  )
}

// "Architecture" diagram and the "Pipeline" stages, in that order.
export function LandingArchitecture() {
  return (
    <>
      <LandingSection
        id="architecture"
        title="Architecture"
        description="Three parts that talk only through an HTTP API. Each can be hosted, replaced or rewritten on its own."
      >
        <div className="flex flex-col items-stretch gap-3 md:flex-row md:items-center md:gap-4">
          <DiagramBox
            name="Dashboard"
            detail="Next.js — programs, jobs and results"
            className="md:flex-1"
          />
          <HorizontalArrow />
          <span className="flex justify-center md:hidden">
            <VerticalArrow />
          </span>
          <DiagramBox
            name="API"
            detail="FastAPI + Postgres — auth, scope checks, storage"
            accent
            className="md:flex-1"
          />
          <span className="hidden rotate-180 md:block" aria-hidden>
            <HorizontalArrow />
          </span>
          <span className="flex justify-center md:hidden">
            <VerticalArrow />
          </span>
          <DiagramBox
            name="Worker"
            detail="Python on my machine — runs the scans"
            className="md:flex-1"
          />
        </div>
        {/* Postgres sits under the API column. The grid mirrors row 1
            (1fr boxes, arrow columns of 20px icon + 2×16px gaps). */}
        <div className="mt-4 hidden grid-cols-[1fr_3.25rem_1fr_3.25rem_1fr] md:grid">
          <span />
          <span />
          <span className="flex justify-center">
            <ArrowDownIcon aria-hidden className="size-5 text-[#a3a3a3]" />
          </span>
          <span />
          <span />
        </div>
        <div className="mt-4 hidden grid-cols-[1fr_3.25rem_1fr_3.25rem_1fr] md:grid">
          <span />
          <span />
          <DiagramBox name="Postgres" detail="Hosts, services, ports, change events" />
          <span />
          <span />
        </div>
        <div className="mt-3 flex flex-col gap-3 md:hidden">
          <span className="flex justify-center">
            <VerticalArrow />
          </span>
          <DiagramBox name="Postgres" detail="Hosts, services, ports, change events" />
        </div>
        <p className="mt-8 max-w-2xl text-sm leading-relaxed text-[#a3a3a3]">
          The worker only makes outbound HTTPS calls to the API: it polls for
          jobs and posts results back. It needs no open ports and never holds
          database credentials.
        </p>
      </LandingSection>

      <LandingSection
        id="pipeline"
        title="Pipeline"
        description="Five stages, each a separate queued job — never silently chained. Under each stage: what it touches."
      >
        <ol className="grid gap-px border border-white/10 bg-white/10 sm:grid-cols-2 lg:grid-cols-5">
          {pipelineSteps.map((step, index) => (
            <li key={step.name} className="flex flex-col bg-[#030303] p-6">
              <span className="font-mono text-xs text-[#FF5F1F]">
                {String(index + 1).padStart(2, "0")}
              </span>
              <h3 className="mt-3 text-base font-medium text-[#fafafa]">
                {step.name}
              </h3>
              <p className="mt-2 flex-1 text-sm leading-relaxed text-[#a3a3a3]">
                {step.detail}
              </p>
              <p className="mt-4 border-t border-white/10 pt-3 text-xs text-[#a3a3a3]">
                {step.touches}
              </p>
            </li>
          ))}
        </ol>
      </LandingSection>
    </>
  )
}
