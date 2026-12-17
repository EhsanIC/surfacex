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

const tools = [
  "subfinder",
  "crt.sh",
  "Cert Spotter",
  "Wayback",
  "HackerTarget",
  "dnsx",
  "httpx",
  "naabu",
  "Nuclei",
] as const

export function LandingStats() {
  return (
    <section aria-label="Project stats" className="relative z-10 mt-12 border-y border-[#1c1c1c] bg-[rgba(0,0,0,0.7)] md:mt-16">
      <div className="mx-auto grid w-full max-w-[1200px] grid-cols-2 gap-px border-b border-[#1c1c1c] bg-[#1c1c1c] lg:grid-cols-4">
        {stats.map((stat) => (
          <div
            key={stat.label}
            className="flex min-w-0 flex-col gap-1.5 bg-[rgba(3,3,3,0.94)] px-5 pt-8 pb-0 md:px-8 lg:px-10"
          >
            <span className="text-sm text-[#a3a3a3]">{stat.label}</span>
            <span className="text-[clamp(36px,7vw,52px)] leading-[1.05] font-medium tracking-[-0.02em] text-[#fafafa]">
              {stat.num}
            </span>
            <span className="mb-[18px] font-mono text-[13px] text-[#FF5F1F]">
              {stat.delta}
            </span>
            <svg
              viewBox="0 0 200 40"
              preserveAspectRatio="none"
              aria-hidden="true"
              className="block h-[52px] w-full"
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
      <div
        aria-hidden="true"
        className="overflow-hidden border-t border-[#1c1c1c] [-webkit-mask-image:linear-gradient(90deg,transparent,#000_12%,#000_88%,transparent)] [mask-image:linear-gradient(90deg,transparent,#000_12%,#000_88%,transparent)]"
      >
        <div className="mq-track">
          {[0, 1].map((group) => (
            <div key={group} className="flex shrink-0">
              {tools.map((tool) => (
                <span
                  key={tool}
                  className="inline-flex items-center gap-3 px-[30px] py-5 text-[15px] font-medium whitespace-nowrap text-[#8a8a8a]"
                >
                  <span className="h-1.5 w-1.5 shrink-0 rotate-45 bg-[#FF5F1F]" />
                  {tool}
                </span>
              ))}
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
