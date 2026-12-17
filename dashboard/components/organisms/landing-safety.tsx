import type { CSSProperties, ReactNode } from "react"

import { LandingContainer } from "@/components/molecules/landing-section"

const iconProps = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.4,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
} as const

type HubCardData = { title: string; text: string; icon: ReactNode; delay: string }

const leftCards: HubCardData[] = [
  {
    title: "Passive discovery",
    text: "Subdomains from nine third-party sources. Nothing sent to the target.",
    delay: ".15s",
    icon: (
      <svg {...iconProps}>
        <circle cx="10.5" cy="10.5" r="6.5" />
        <path d="M15.3 15.3 21 21" />
        <circle className="ac" cx="10.5" cy="10.5" r="2" fill="currentColor" stroke="none" />
      </svg>
    ),
  },
  {
    title: "Scope control",
    text: "Every result is checked against the program scope before it is stored.",
    delay: ".35s",
    icon: (
      <svg {...iconProps}>
        <path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z" />
        <path className="ac" d="M9 12l2 2 4-4" />
      </svg>
    ),
  },
  {
    title: "Low-impact probing",
    text: "Slow rates and short timeouts. Redirects only on the same host.",
    delay: ".55s",
    icon: (
      <svg {...iconProps}>
        <path d="M3 12h4l3-8 4 16 3-8h4" />
        <circle className="ac" cx="14" cy="6" r="1.8" fill="currentColor" stroke="none" />
      </svg>
    ),
  },
]

const rightCards: HubCardData[] = [
  {
    title: "Change tracking",
    text: "Only what is new since the last scan. The first run stays quiet.",
    delay: ".15s",
    icon: (
      <svg {...iconProps}>
        <path d="M4 12a8 8 0 0 1 14-5l2 2M20 12a8 8 0 0 1-14 5l-2-2" />
        <path className="ac" d="M20 4v5h-5M4 20v-5h5" />
      </svg>
    ),
  },
  {
    title: "Search & export",
    text: "Shodan-style queries across hosts and services, with CSV export.",
    delay: ".35s",
    icon: (
      <svg {...iconProps}>
        <rect x="3" y="4" width="18" height="16" rx="2" />
        <path d="m7 9.5 3 3-3 3" />
        <path className="ac" d="M12.5 15.5H17" />
      </svg>
    ),
  },
  {
    title: "Audit log",
    text: "Who started each scan, on what, with which stages, and when.",
    delay: ".55s",
    icon: (
      <svg {...iconProps}>
        <path d="M6 3h8l4 4v14H6z" />
        <path d="M14 3v4h4" />
        <path d="M9 12h6M9 16h4" />
      </svg>
    ),
  },
]

// Desktop radar blips (SVG circles inside .sx-core-icon).
const coreBlips = [
  { cx: 54, cy: 38, delay: "4.27s" },
  { cx: 36, cy: 44, delay: "0.84s" },
  { cx: 62, cy: 60, delay: "2.88s" },
  { cx: 44, cy: 64, delay: "1.96s" },
  { cx: 74, cy: 44, delay: "3.55s" },
  { cx: 26, cy: 58, delay: "1.36s" },
  { cx: 68, cy: 80, delay: "2.64s" },
  { cx: 24, cy: 28, delay: "0.62s" },
  { cx: 56, cy: 14, delay: "4.38s" },
] as const

// Mobile radar blips (span dots, mobile design file).
const mobileBlips = [
  { left: "34%", top: "30%", animationDelay: ".6s" },
  { left: "62%", top: "42%", animationDelay: "1.8s" },
  { left: "44%", top: "63%", animationDelay: "2.7s" },
  { left: "70%", top: "68%", animationDelay: ".2s" },
  { left: "28%", top: "52%", animationDelay: "3.6s" },
] as const

function HubCard({ card }: { card: HubCardData }) {
  return (
    <div
      className="sx-hub__card"
      style={{ "--sx-d": card.delay } as CSSProperties}
    >
      <span className="sx-hub__ico" aria-hidden="true">
        {card.icon}
      </span>
      <span>
        <span className="sx-hub__t">{card.title}</span>
        <span className="sx-hub__d">{card.text}</span>
      </span>
      <i className="sx-hub__port" aria-hidden="true" />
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

        <div className="sx-hub" data-reveal data-sx-hub>
          <svg className="sx-hub__wires" id="sxHubWires" aria-hidden="true" />
          <ul className="sx-hub__col sx-hub__col--l">
            {leftCards.map((card) => (
              <li key={card.title}>
                <HubCard card={card} />
              </li>
            ))}
          </ul>

          <div className="sx-hub__core">
            <div className="sx-corebadge" aria-hidden="true">
              <span className="sx-core-sweep" />
              <span className="sx-core-ring" />
              <svg className="sx-core-icon" viewBox="0 0 100 100" fill="none" aria-hidden="true">
                {coreBlips.map((blip) => (
                  <circle
                    key={`${blip.cx}-${blip.cy}`}
                    cx={blip.cx}
                    cy={blip.cy}
                    r="2.6"
                    fill="#ffffff"
                    className="sx-blip"
                    style={{ animationDelay: blip.delay }}
                  />
                ))}
                <circle cx="50" cy="50" r="2.2" fill="#FF5F1F" />
              </svg>
              <span className="sx-blipm absolute top-1/2 left-1/2 z-[2] h-[9px] w-[9px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-[#FF5F1F]" />
              {mobileBlips.map((blip) => (
                <span
                  key={`${blip.left}-${blip.top}`}
                  className="blip sx-blipm z-[2]"
                  style={blip}
                />
              ))}
            </div>
            <p className="sx-hub__cap">
              scope first · low impact · change tracking · auditable
            </p>
          </div>

          <ul className="sx-hub__col sx-hub__col--r">
            {rightCards.map((card) => (
              <li key={card.title}>
                <HubCard card={card} />
              </li>
            ))}
          </ul>
        </div>
      </LandingContainer>
    </section>
  )
}
