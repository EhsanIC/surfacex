import type { ReactNode } from "react"

const stats = [
  {
    label: "Scans run",
    num: "1,284+",
    delta: "↑ 38 this week",
    line: "M0,34 L25,30 L50,32 L75,22 L100,24 L125,15 L150,17 L175,8 L200,6",
  },
  {
    label: "Targets tracked",
    num: "96",
    delta: "↑ 4 this month",
    line: "M0,30 L25,30 L50,26 L75,26 L100,20 L125,20 L150,14 L175,12 L200,10",
  },
  {
    label: "Hosts discovered",
    num: "18.4k",
    delta: "↑ 612 this week",
    line: "M0,36 L25,32 L50,28 L75,26 L100,18 L125,19 L150,12 L175,9 L200,4",
  },
  {
    label: "Changes detected",
    num: "3,207",
    delta: "↑ 57 since last scan",
    line: "M0,28 L25,34 L50,22 L75,30 L100,16 L125,24 L150,10 L175,18 L200,6",
  },
] as const

const iconProps = {
  viewBox: "0 0 24 24",
  width: 20,
  height: 20,
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.5,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
} as const

const tools: Array<{ label: string; icon: ReactNode }> = [
  {
    label: "subfinder",
    icon: (
      <svg {...iconProps}>
        <circle cx="11" cy="11" r="6" />
        <path d="M16 16l4 4" />
      </svg>
    ),
  },
  {
    label: "crt.sh",
    icon: (
      <svg {...iconProps}>
        <rect x="5" y="11" width="14" height="9" rx="2" />
        <path d="M8 11V8a4 4 0 0 1 8 0v3" />
      </svg>
    ),
  },
  {
    label: "Cert Spotter",
    icon: (
      <svg {...iconProps}>
        <path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z" />
        <path d="M9 12l2 2 4-4" />
      </svg>
    ),
  },
  {
    label: "Wayback",
    icon: (
      <svg {...iconProps}>
        <circle cx="12" cy="12" r="8" />
        <path d="M12 8v4l3 2" />
      </svg>
    ),
  },
  {
    label: "HackerTarget",
    icon: (
      <svg {...iconProps}>
        <circle cx="12" cy="12" r="8" />
        <circle cx="12" cy="12" r="4" />
        <circle cx="12" cy="12" r=".6" />
      </svg>
    ),
  },
  {
    label: "dnsx",
    icon: (
      <svg {...iconProps}>
        <circle cx="12" cy="12" r="8" />
        <path d="M4 12h16M12 4c3 3 3 13 0 16M12 4c-3 3-3 13 0 16" />
      </svg>
    ),
  },
  {
    label: "httpx",
    icon: (
      <svg {...iconProps}>
        <path d="M8 8l-4 4 4 4M16 8l4 4-4 4" />
      </svg>
    ),
  },
  {
    label: "naabu",
    icon: (
      <svg {...iconProps}>
        <rect x="4" y="4" width="16" height="6" rx="1.5" />
        <rect x="4" y="14" width="16" height="6" rx="1.5" />
        <path d="M8 7h.01M8 17h.01" />
      </svg>
    ),
  },
  {
    label: "Nuclei",
    icon: (
      <svg {...iconProps}>
        <circle cx="12" cy="12" r="2.2" />
        <ellipse cx="12" cy="12" rx="9" ry="3.8" transform="rotate(45 12 12)" />
      </svg>
    ),
  },
]

export function LandingStats() {
  return (
    <section aria-label="Project stats" className="relative z-10 mt-16 overflow-hidden border-y border-[#1c1c1c] bg-[rgba(0,0,0,0.7)]">
      <div className="grid [grid-template-columns:repeat(auto-fit,minmax(min(100%,150px),1fr))] lg:[grid-template-columns:repeat(auto-fit,minmax(240px,1fr))]">
        {stats.map((stat, index) => (
          <div
            key={stat.label}
            className={`flex flex-col gap-1.5 px-5 pt-9 pb-0 md:px-10 ${index < stats.length - 1 ? "border-r border-[#1c1c1c]" : ""}`}
          >
            <div className="flex items-center gap-2 text-sm text-[#a3a3a3]">
              {stat.label}
            </div>
            <div className="text-[clamp(36px,7vw,52px)] leading-[1.05] font-medium tracking-[-0.02em] text-[#fafafa]">
              {stat.num}
            </div>
            <div className="mb-[18px] font-mono text-[13px] text-[#FF5F1F] lg:mb-[22px]">
              {stat.delta}
            </div>
            <svg
              viewBox="0 0 200 40"
              preserveAspectRatio="none"
              aria-hidden="true"
              className="-mx-5 block h-[52px] w-[calc(100%+40px)] max-w-none lg:-mx-10 lg:h-14 lg:w-[calc(100%+80px)]"
            >
              <path d={`${stat.line} L200,40 L0,40 Z`} fill="rgba(255,95,31,.12)" />
              <path
                d={stat.line}
                fill="none"
                stroke="#FF5F1F"
                strokeWidth="1.5"
                vectorEffect="non-scaling-stroke"
              />
            </svg>
          </div>
        ))}
      </div>
      <div className="border-b border-[#1c1c1c]">
        <div aria-hidden="true" className="mq-mask">
          <div className="mq-track">
            {[0, 1].map((group) => (
              <div key={group} className="mq-group flex shrink-0">
                {tools.map((tool) => (
                  <span key={tool.label} className="mq-item">
                    {tool.icon}
                    {tool.label}
                  </span>
                ))}
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}
