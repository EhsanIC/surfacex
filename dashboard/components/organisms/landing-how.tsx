import type { CSSProperties } from "react"

import { LandingContainer } from "@/components/molecules/landing-section"

const rowClass =
  "relative grid grid-cols-[44px_minmax(0,1fr)] gap-x-[18px] gap-y-3.5 lg:grid-cols-[1fr_64px_1fr] lg:items-center lg:gap-x-7 lg:gap-y-0"
const nodeClass =
  "tl-node col-start-1 row-start-1 flex h-11 w-11 items-center justify-center border border-[#2a2a2a] bg-[#050505] font-mono text-xs text-[#a3a3a3] lg:col-start-2 lg:justify-self-center"
const visClass =
  "relative col-start-2 row-start-2 min-w-0 overflow-hidden border border-[#232323] bg-[rgba(10,10,10,0.85)] p-[22px] lg:row-start-1"
const diffRows = [
  { host: "app.target.com", pill: "NEW HOST", orange: true },
  { host: "api.target.com:8443", pill: "NEW PORT", orange: true },
  { host: "staging.target.com", pill: "CERT CHANGED", orange: false },
] as const

function DiffRows() {
  return (
    <div className="flex min-w-0 flex-col gap-3">
      {diffRows.map((row) => (
        <div key={row.host} className="flex items-center gap-3">
          <span className="flex h-[26px] w-[26px] shrink-0 items-center justify-center border border-[#262626] bg-[#161616] font-mono text-[13px] text-[#FF5F1F]">
            +
          </span>
          <div className="flex min-w-0 flex-1 items-center justify-between gap-3 border border-[#262626] bg-[rgba(255,255,255,0.02)] px-3 py-[9px] font-mono text-[12.5px] text-[#cfcfcf]">
            <span className="min-w-0 overflow-hidden text-ellipsis whitespace-nowrap">
              {row.host}
            </span>
            <span
              className={`inline-block px-2.5 py-0.5 text-xs whitespace-nowrap ${
                row.orange
                  ? "border border-[rgba(255,95,31,0.6)] bg-[rgba(255,95,31,0.08)] text-[#FF5F1F]"
                  : "border border-[#333333] text-[#cfcfcf]"
              }`}
            >
              {row.pill}
            </span>
          </div>
        </div>
      ))}
    </div>
  )
}

export function LandingHow() {
  return (
    <section id="how" className="relative z-10 scroll-mt-10 pt-[clamp(72px,9vw,128px)]">
      <LandingContainer>
        <div data-reveal className="mx-auto mb-11 max-w-[680px] text-center">
          <h2 className="m-0 mb-3.5 text-[clamp(27px,4.5vw,38px)] leading-[1.15] font-medium text-[#fafafa]">
            How a scan works
          </h2>
          <p className="mx-auto m-0 max-w-[560px] text-[clamp(15px,2.2vw,17px)] leading-[1.6] text-[#a3a3a3]">
            Three steps from a new program to a list of what changed.
          </p>
        </div>

        <div data-landing-tl className="relative mt-9 flex flex-col gap-[clamp(36px,6vw,56px)] lg:mt-14">
          <span
            data-landing-tl-line
            aria-hidden="true"
            className="absolute top-[60px] bottom-[60px] left-[21px] border-l border-dashed border-[#2a2a2a] lg:left-1/2"
          />

          <div data-reveal className={rowClass}>
            <div data-landing-tl-node className={nodeClass} style={{ animationDelay: "0s" }}>
              01
            </div>
            <div className="col-start-2 row-start-1 lg:col-start-1">
              <h3 className="m-0 text-[17px] font-semibold text-[#fafafa]">
                01. Add a program
              </h3>
              <p className="m-0 mt-2 text-[14.5px] leading-[1.6] text-[#a3a3a3]">
                Set the domain, the scope and which stages are allowed.
                Nothing runs until you queue it yourself.
              </p>
            </div>
            <div className={`${visClass} lg:col-start-3`}>
              <span
                aria-hidden="true"
                className="absolute top-3.5 bottom-3.5 left-0 w-[3px] bg-[#FF5F1F]"
              />
              <div className="flex flex-col gap-3.5 font-mono text-[13px]">
                <div className="flex items-center justify-between gap-3">
                  <span className="text-[#8a8a8a]">domain</span>
                  <span className="text-[#cfcfcf]">target.com</span>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span className="text-[#8a8a8a]">scope</span>
                  <span className="text-[#cfcfcf]">*.target.com</span>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span className="text-[#8a8a8a]">stages</span>
                  <span className="flex flex-wrap gap-1.5">
                    <span className="inline-block border border-[rgba(255,95,31,0.6)] bg-[rgba(255,95,31,0.08)] px-2.5 py-0.5 text-xs whitespace-nowrap text-[#FF5F1F]">
                      passive
                    </span>
                    <span className="inline-block border border-[rgba(255,95,31,0.6)] bg-[rgba(255,95,31,0.08)] px-2.5 py-0.5 text-xs whitespace-nowrap text-[#FF5F1F]">
                      dns
                    </span>
                    <span className="inline-block border border-[#333333] px-2.5 py-0.5 text-xs whitespace-nowrap text-[#cfcfcf]">
                      http
                    </span>
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div
            data-reveal
            style={{ "--d": ".12s" } as CSSProperties}
            className={rowClass}
          >
            <div data-landing-tl-node className={nodeClass} style={{ animationDelay: "1.8s" }}>
              02
            </div>
            <div className="col-start-2 row-start-1 lg:col-start-3">
              <h3 className="m-0 text-[17px] font-semibold text-[#fafafa]">
                02. Run the stages
              </h3>
              <p className="m-0 mt-2 text-[14.5px] leading-[1.6] text-[#a3a3a3]">
                Passive discovery, DNS resolution and HTTP probing run as
                separate jobs, at a low request rate.
              </p>
            </div>
            <div className={`${visClass} lg:col-start-1`}>
              <div className="flex items-center gap-3.5 px-0.5 pt-1.5 pb-[18px]">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center border border-[#2a2a2a] bg-[#050505] text-[#a3a3a3]">
                  <svg
                    viewBox="0 0 24 24"
                    width="18"
                    height="18"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <path d="m5 7 5 5-5 5M12 19h7" />
                  </svg>
                </span>
                <span className="relative h-px min-w-6 flex-1 border-t border-dashed border-[#333333]">
                  <span className="syncdot absolute top-1/2 left-0 -translate-y-1/2 h-1.5 w-1.5 rounded-full bg-[#FF5F1F] shadow-[0_0_8px_rgba(255,95,31,0.85)]" />
                </span>
                <span className="shrink-0 font-mono text-[11px] tracking-[0.14em] text-[#FF5F1F]">
                  EXECUTE
                </span>
                <span className="relative h-px min-w-6 flex-1 border-t border-dashed border-[#333333]">
                  <span
                    className="syncdot absolute top-1/2 left-0 -translate-y-1/2 h-1.5 w-1.5 rounded-full bg-[#FF5F1F] shadow-[0_0_8px_rgba(255,95,31,0.85)]"
                    style={{ animationDelay: "1.1s" }}
                  />
                </span>
                <span className="flex h-10 w-10 shrink-0 items-center justify-center border border-[#2a2a2a] bg-[#050505] text-[#a3a3a3]">
                  <svg
                    viewBox="0 0 24 24"
                    width="18"
                    height="18"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <circle cx="12" cy="12" r="8" />
                    <circle cx="12" cy="12" r="1.6" fill="#FF5F1F" stroke="none" />
                    <path d="M12 12 16 8" />
                  </svg>
                </span>
              </div>
              <div className="flex items-center justify-between gap-3 font-mono text-xs text-[#8a8a8a]">
                <span className="stagewordwrap w-[158px] md:w-[170px]">
                  <span className="stageword">http probing</span>
                  <span className="stageword" style={{ animationDelay: "2s" }}>
                    dns scanning
                  </span>
                  <span className="stageword" style={{ animationDelay: "4s" }}>
                    subdomain discovery
                  </span>
                </span>
                <span className="text-[#FF5F1F]">running</span>
              </div>
              <div className="mt-2.5 h-[3px] overflow-hidden bg-[#1c1c1c]">
                <span className="stageprog-fill" />
              </div>
            </div>
          </div>

          <div
            data-reveal
            style={{ "--d": ".24s" } as CSSProperties}
            className={rowClass}
          >
            <div data-landing-tl-node className={nodeClass} style={{ animationDelay: "3.96s" }}>
              03
            </div>
            <div className="col-start-2 row-start-1 lg:col-start-1">
              <h3 className="m-0 text-[17px] font-semibold text-[#fafafa]">
                03. Review what changed
              </h3>
              <p className="m-0 mt-2 text-[14.5px] leading-[1.6] text-[#a3a3a3]">
                SurfaceX diffs against the last scan, so you only review
                new hosts, ports and certificates.
              </p>
            </div>
            <div className={`${visClass} lg:col-start-3`}>
              <DiffRows />
            </div>
          </div>
        </div>
      </LandingContainer>
    </section>
  )
}
