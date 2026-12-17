import type { CSSProperties, ReactNode } from "react"

import { LandingContainer } from "@/components/molecules/landing-section"

const iconProps = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.4,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  className: "h-6 w-6 overflow-visible",
} as const

type HubCardData = { title: string; text: string; icon: ReactNode }

const leftCards: HubCardData[] = [
  {
    title: "Passive discovery",
    text: "Subdomains from nine third-party sources. Nothing sent to the target.",
    icon: (
      <svg {...iconProps} aria-hidden="true">
        <circle cx="10.5" cy="10.5" r="6.5" />
        <path d="M15.3 15.3 21 21" />
        <circle cx="10.5" cy="10.5" r="2" fill="#FF5F1F" stroke="none" />
      </svg>
    ),
  },
  {
    title: "Scope control",
    text: "Every result is checked against the program scope before it is stored.",
    icon: (
      <svg {...iconProps} aria-hidden="true">
        <path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z" />
        <path d="M9 12l2 2 4-4" stroke="#FF5F1F" />
      </svg>
    ),
  },
  {
    title: "Low-impact probing",
    text: "Slow rates and short timeouts. Redirects only on the same host.",
    icon: (
      <svg {...iconProps} aria-hidden="true">
        <path d="M3 12h4l3-8 4 16 3-8h4" />
        <circle cx="14" cy="6" r="1.8" fill="#FF5F1F" stroke="none" />
      </svg>
    ),
  },
]

const rightCards: HubCardData[] = [
  {
    title: "Change tracking",
    text: "Only what is new since the last scan. The first run stays quiet.",
    icon: (
      <svg {...iconProps} aria-hidden="true">
        <path d="M4 12a8 8 0 0 1 14-5l2 2M20 12a8 8 0 0 1-14 5l-2-2" />
        <path d="M20 4v5h-5M4 20v-5h5" stroke="#FF5F1F" />
      </svg>
    ),
  },
  {
    title: "Search & export",
    text: "Shodan-style queries across hosts and services, with CSV export.",
    icon: (
      <svg {...iconProps} aria-hidden="true">
        <rect x="3" y="4" width="18" height="16" rx="2" />
        <path d="m7 9.5 3 3-3 3" />
        <path d="M12.5 15.5H17" stroke="#FF5F1F" />
      </svg>
    ),
  },
  {
    title: "Audit log",
    text: "Who started each scan, on what, with which stages, and when.",
    icon: (
      <svg {...iconProps} aria-hidden="true">
        <path d="M6 3h8l4 4v14H6z" />
        <path d="M14 3v4h4" />
        <path d="M9 12h6M9 16h4" />
      </svg>
    ),
  },
]

const blips = [
  { left: "34%", top: "30%", animationDelay: ".6s" },
  { left: "62%", top: "42%", animationDelay: "1.8s" },
  { left: "44%", top: "63%", animationDelay: "2.7s" },
  { left: "70%", top: "68%", animationDelay: ".2s" },
  { left: "28%", top: "52%", animationDelay: "3.6s" },
] as const

function HubCard({ card }: { card: HubCardData }) {
  return (
    <div className="grid w-full grid-cols-[26px_minmax(0,1fr)] items-start gap-3 border border-[#232323] bg-[rgba(10,10,10,0.85)] p-5 text-left transition-colors duration-500 hover:border-[#363636]">
      <span className="block h-[26px] w-[26px] pt-px text-[#a3a3a3]">
        {card.icon}
      </span>
      <span>
        <span className="block text-[17px] leading-[1.3] font-medium text-[#fafafa]">
          {card.title}
        </span>
        <span className="mt-1 block text-sm leading-[1.55] text-[#a3a3a3]">
          {card.text}
        </span>
      </span>
    </div>
  )
}

export function LandingSafety() {
  return (
    <section id="safety" className="relative z-10 scroll-mt-10 pt-[clamp(72px,9vw,128px)]">
      <LandingContainer>
        <div data-reveal className="mx-auto mb-11 max-w-[680px] text-center">
          <h2 className="m-0 mb-3.5 text-[clamp(27px,4.5vw,38px)] leading-[1.15] font-medium text-[#fafafa]">
            Built-in safety and search
          </h2>
          <p className="mx-auto m-0 max-w-[560px] text-[clamp(15px,2.2vw,17px)] leading-[1.6] text-[#a3a3a3]">
            The controls that keep a scan inside the rules, and the tools
            to find what matters afterwards.
          </p>
        </div>

        <div className="mt-8 grid grid-cols-1 items-center gap-5 lg:grid-cols-[minmax(0,330px)_minmax(180px,1fr)_minmax(0,330px)] lg:gap-x-7">
          <ul className="order-2 flex list-none flex-col gap-[18px] p-0 lg:order-1">
            {leftCards.map((card) => (
              <li key={card.title} data-reveal>
                <HubCard card={card} />
              </li>
            ))}
          </ul>

          <div className="order-1 flex flex-col items-center lg:order-2">
            <div
              aria-hidden="true"
              className="relative h-[118px] w-[118px] shrink-0 overflow-hidden rounded-full border border-[#2a2a2a] bg-[#050505] md:h-[148px] md:w-[148px]"
            >
              <span className="core-sweep" />
              <span className="core-ring" />
              <span className="absolute top-1/2 left-1/2 h-[9px] w-[9px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-[#FF5F1F]" />
              {blips.map((blip) => (
                <span key={`${blip.left}-${blip.top}`} className="blip" style={blip} />
              ))}
            </div>
            <p className="mt-[18px] max-w-[280px] text-center font-mono text-xs leading-[1.7] text-[#8a8a8a]">
              scope first · low impact · change tracking · auditable
            </p>
          </div>

          <ul className="order-3 flex list-none flex-col gap-[18px] p-0">
            {rightCards.map((card, index) => (
              <li
                key={card.title}
                data-reveal
                style={{ "--d": `${index * 0.12}s` } as CSSProperties}
              >
                <HubCard card={card} />
              </li>
            ))}
          </ul>
        </div>
      </LandingContainer>
    </section>
  )
}
